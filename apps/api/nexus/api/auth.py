from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.config import get_settings
from nexus.db import get_db
from nexus.deps import COOKIE_NAME, Ctx, ctx, current_user
from nexus.llm.provider import provider_status
from nexus.models import Membership, User, Workspace
from nexus.security import auth_limiter, create_token, hash_password, verify_password
from nexus.services.seed import create_workspace

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(default="", max_length=200)
    workspace_name: str = Field(default="Instinct", max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=s.cookie_secure, samesite="lax", max_age=s.jwt_ttl_minutes * 60, path="/")


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if not auth_limiter.allow(f"reg:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "email already registered")
    user = User(email=email, name=body.name or email.split("@")[0], password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    ws = create_workspace(db, user, body.workspace_name)
    audit.record(db, workspace_id=ws.id, actor=f"user:{user.id}", action="user.registered", object_type="user", object_id=user.id)
    db.commit()
    token = create_token(user.id)
    _set_cookie(response, token)
    return {"token": token, "user": {"id": user.id, "email": user.email, "name": user.name}, "workspace_id": ws.id}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"login:{_client_key(request)}:{body.email.lower()}"
    if not auth_limiter.allow(key):
        raise HTTPException(429, "too many attempts — try again in a minute")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        audit.record(db, workspace_id=None, actor="anonymous", action="auth.login_failed", object_type="user", meta={"email": body.email.lower()})
        db.commit()
        raise HTTPException(401, "invalid email or password")
    token = create_token(user.id)
    _set_cookie(response, token)
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.login", object_type="user", object_id=user.id)
    db.commit()
    return {"token": token, "user": {"id": user.id, "email": user.email, "name": user.name}}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(c: Ctx = Depends(ctx), user: User = Depends(current_user)):
    rows = c.db.execute(
        select(Workspace.id, Workspace.name, Membership.role).join(Membership, Membership.workspace_id == Workspace.id).where(Membership.user_id == user.id, Membership.status == "active")
    ).all()
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name},
        "workspace": {"id": c.workspace.id, "name": c.workspace.name, "role": c.role, "monthly_budget_usd": c.workspace.monthly_budget_usd, "locale": c.workspace.locale},
        "workspaces": [{"id": r[0], "name": r[1], "role": r[2]} for r in rows],
        "ai": provider_status(),
    }
