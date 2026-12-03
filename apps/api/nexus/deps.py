"""Request context: authentication, workspace isolation, RBAC."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeVar

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus.db import get_db
from nexus.models import Membership, User, Workspace
from nexus.security import decode_token, role_at_least

COOKIE_NAME = "nexus_session"
T = TypeVar("T")


@dataclass
class Ctx:
    db: Session
    user: User
    workspace: Workspace
    role: str

    @property
    def ws_id(self) -> str:
        return self.workspace.id

    @property
    def actor(self) -> str:
        return f"user:{self.user.id}"

    def require(self, minimum: str) -> None:
        if not role_at_least(self.role, minimum):
            from nexus import audit

            # Section 25: access denials are a security signal. Recorded in a separate session so a
            # failing request never commits its own partial changes.
            from nexus.db import SessionLocal

            try:
                with SessionLocal() as s:
                    audit.record(s, workspace_id=self.ws_id, actor=self.actor, action="access.denied", object_type="workspace", object_id=self.ws_id, meta={"required": minimum, "role": self.role})
                    s.commit()
            except Exception:  # noqa: BLE001 - logging a denial must never mask the 403
                pass
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"role '{minimum}' or higher required")

    def scoped(self, model: type[T]) -> Any:
        """SELECT restricted to the current workspace. Use for every tenant-owned read."""
        return select(model).where(model.workspace_id == self.ws_id)  # type: ignore[attr-defined]

    def get(self, model: type[T], obj_id: str) -> T:
        """Fetch one tenant-owned row; rows from other workspaces are indistinguishable from missing."""
        obj = self.db.get(model, obj_id)
        if obj is None or getattr(obj, "workspace_id", None) != self.ws_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
        return obj


def _token_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _token_from_request(request)
    user_id = decode_token(token) if token else None
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")
    return user


def ctx(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Ctx:
    ws_id = request.headers.get("x-workspace-id")
    q = select(Membership).where(Membership.user_id == user.id, Membership.status == "active")
    if ws_id:
        q = q.where(Membership.workspace_id == ws_id)
    membership = db.scalars(q.order_by(Membership.created_at)).first()
    if membership is None:
        # Not a member: respond as if the workspace does not exist.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "workspace not found")
    ws = db.get(Workspace, membership.workspace_id)
    assert ws is not None
    if (ws.settings or {}).get("require_mfa") and not request.url.path.startswith("/api/v1/auth/"):
        from nexus import mfa

        if not mfa.enabled(user):
            # Workspace policy: members must turn on two-factor before using anything else.
            raise HTTPException(status.HTTP_403_FORBIDDEN, "mfa_setup_required: this workspace requires two-factor authentication")
    return Ctx(db=db, user=user, workspace=ws, role=membership.role)
