from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit, mailer, mfa
from nexus.config import get_settings
from nexus.db import get_db
from nexus.deps import COOKIE_NAME, Ctx, ctx, current_user
from nexus.llm.provider import provider_status
from nexus.models import Base, Membership, User, Workspace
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
    sent = send_verification(user)
    token = create_token(user.id)
    _set_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user.id, "email": user.email, "name": user.name, "email_verified": False},
        "workspace_id": ws.id,
        "verification_sent": sent,
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"login:{_client_key(request)}:{body.email.lower()}"
    if not auth_limiter.allow(key):
        raise HTTPException(429, "too many attempts — try again in a minute")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        audit.record(
            db, workspace_id=None, actor="anonymous", action="auth.login_failed", object_type="user", meta={"email": body.email.lower()}
        )
        db.commit()
        raise HTTPException(401, "invalid email or password")
    if mfa.enabled(user):
        # Password is right; a second factor is still required. No session cookie yet.
        audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.mfa_challenge", object_type="user", object_id=user.id)
        db.commit()
        return {"mfa_required": True, "mfa_token": mfa.challenge_token(user.id)}
    return _finish_login(db, user, response, method="password")


def _finish_login(db: Session, user: User, response: Response, *, method: str) -> dict:
    token = create_token(user.id)
    _set_cookie(response, token)
    audit.record(
        db, workspace_id=None, actor=f"user:{user.id}", action="auth.login", object_type="user", object_id=user.id, meta={"method": method}
    )
    db.commit()
    return {"token": token, "user": {"id": user.id, "email": user.email, "name": user.name}}


class MfaLoginIn(BaseModel):
    mfa_token: str = Field(max_length=2000)
    code: str = Field(min_length=6, max_length=20)


@router.post("/mfa/verify")
def mfa_verify(body: MfaLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user_id = mfa.read_challenge(body.mfa_token)
    if not user_id or not auth_limiter.allow(f"mfa:{user_id}:{_client_key(request)}"):
        raise HTTPException(401, "challenge expired — sign in again")
    user = db.get(User, user_id)
    if user is None or not user.is_active or not mfa.enabled(user):
        raise HTTPException(401, "challenge expired — sign in again")
    used = mfa.verify_user_code(user, body.code)
    if used is None:
        audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.mfa_failed", object_type="user", object_id=user.id)
        db.commit()
        raise HTTPException(401, "invalid code")
    return _finish_login(db, user, response, method=f"password+{used}")


@router.get("/mfa")
def mfa_status(user: User = Depends(current_user)):
    st = mfa.state(user)
    return {"enabled": bool(st.get("enabled")), "recovery_left": len(st.get("recovery") or []), "pending": bool(st.get("pending_secret"))}


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if mfa.enabled(user):
        raise HTTPException(409, "two-factor is already on — disable it first to re-enroll")
    secret = mfa.new_secret()
    st = mfa.state(user)
    st["pending_secret"] = mfa.encrypt(secret)
    mfa.save_state(user, st)
    db.commit()
    # Shown once so the user can add it to an authenticator app; never returned again.
    return {"secret": secret, "otpauth_uri": mfa.otpauth_uri(secret, user.email)}


class MfaCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)


@router.post("/mfa/enable")
def mfa_enable(body: MfaCodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = mfa.state(user)
    if not st.get("pending_secret"):
        raise HTTPException(409, "start setup first")
    if mfa.verify_user_code(user, body.code, pending=True) is None:
        raise HTTPException(422, "the code does not match — check the device clock and try again")
    st = mfa.state(user)
    codes, hashes = mfa.new_recovery_codes()
    st.update({"enabled": True, "secret": st.pop("pending_secret"), "recovery": hashes})
    mfa.save_state(user, st)
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.mfa_enabled", object_type="user", object_id=user.id)
    db.commit()
    return {"enabled": True, "recovery_codes": codes}


class MfaDisableIn(BaseModel):
    password: str = Field(max_length=200)
    code: str = Field(min_length=6, max_length=20)


@router.post("/mfa/disable")
def mfa_disable(body: MfaDisableIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not auth_limiter.allow(f"mfa-off:{user.id}:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    if not mfa.enabled(user):
        return {"enabled": False}
    if not verify_password(body.password, user.password_hash) or mfa.verify_user_code(user, body.code) is None:
        raise HTTPException(401, "password or code is wrong")
    mfa.save_state(user, {})
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.mfa_disabled", object_type="user", object_id=user.id)
    db.commit()
    return {"enabled": False}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(c: Ctx = Depends(ctx), user: User = Depends(current_user)):
    rows = c.db.execute(
        select(Workspace.id, Workspace.name, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id, Membership.status == "active")
    ).all()
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name, "mfa": mfa.enabled(user), "email_verified": email_verified(user)},
        "workspace": {
            "id": c.workspace.id,
            "name": c.workspace.name,
            "role": c.role,
            "monthly_budget_usd": c.workspace.monthly_budget_usd,
            "locale": c.workspace.locale,
            "require_mfa": bool((c.workspace.settings or {}).get("require_mfa")),
        },
        "workspaces": [{"id": r[0], "name": r[1], "role": r[2]} for r in rows],
        "ai": provider_status(),
    }


# ------------------------------------------------------------------ password reset / change
class ForgotIn(BaseModel):
    email: EmailStr


def _pw_fingerprint(user: User) -> str:
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def _purpose_token(user: User, typ: str, minutes: int, **claims) -> str:
    now = datetime.now(UTC)
    payload = {"sub": user.id, "iat": now, "exp": now + timedelta(minutes=minutes), "typ": typ, **claims}
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def _read_purpose_token(token: str, typ: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == typ else None


def reset_token(user: User) -> str:
    """30-minute token bound to the current password hash: it stops working once the password changes."""
    return _purpose_token(user, "reset", 30, ph=_pw_fingerprint(user))


@router.post("/password/forgot")
def password_forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always answers the same, so it cannot be used to discover which emails are registered."""
    if not auth_limiter.allow(f"forgot:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active:
        sent = mailer.send(
            user.email,
            "INSTINCT NEXUS — איפוס סיסמה",
            f"התבקש איפוס סיסמה לחשבון שלך.\n\nלאיפוס (תקף 30 דקות):\n{mailer.public_url('/login?reset=' + reset_token(user))}\n\nאם לא ביקשת — התעלם מהודעה זו.",
        )
        audit.record(
            db,
            workspace_id=None,
            actor=f"user:{user.id}",
            action="auth.password_reset_requested",
            object_type="user",
            object_id=user.id,
            meta={"email_sent": sent},
        )
        db.commit()
    return {"ok": True}


class ResetIn(BaseModel):
    token: str = Field(max_length=2000)
    password: str = Field(min_length=10, max_length=200)


@router.post("/password/reset")
def password_reset(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    if not auth_limiter.allow(f"reset:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    data = _read_purpose_token(body.token, "reset") or {}
    user = db.get(User, data.get("sub", "")) if data else None
    if user is None or not user.is_active or data.get("ph") != _pw_fingerprint(user):
        raise HTTPException(400, "the reset link is invalid or expired")
    user.password_hash = hash_password(body.password)
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.password_reset", object_type="user", object_id=user.id)
    db.commit()
    return {"ok": True, "mfa_required": mfa.enabled(user)}


class ChangeIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


@router.post("/password/change")
def password_change(body: ChangeIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not auth_limiter.allow(f"pwchange:{user.id}:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "current password is wrong")
    user.password_hash = hash_password(body.new_password)
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.password_changed", object_type="user", object_id=user.id)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ email verification
def email_verified(user: User) -> bool:
    return bool((user.profile or {}).get("email_verified_at"))


def verify_token(user: User) -> str:
    """7-day link bound to the address it was sent to, so changing the email invalidates it."""
    return _purpose_token(user, "verify", 7 * 24 * 60, em=hashlib.sha256(user.email.encode()).hexdigest()[:16])


def send_verification(user: User) -> bool:
    return mailer.send(
        user.email,
        "INSTINCT NEXUS — אימות כתובת מייל",
        f"שלום {user.name},\n\nלאימות כתובת המייל שלך (תקף 7 ימים):\n{mailer.public_url('/login?verify=' + verify_token(user))}\n\nאם לא נרשמת — התעלם מהודעה זו.",
    )


@router.post("/email/resend")
def email_resend(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if email_verified(user):
        return {"verified": True, "sent": False}
    if not auth_limiter.allow(f"verify-resend:{user.id}"):
        raise HTTPException(429, "too many attempts — try again in a minute")
    return {"verified": False, "sent": send_verification(user)}


class VerifyIn(BaseModel):
    token: str = Field(max_length=2000)


@router.post("/email/verify")
def email_verify(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    if not auth_limiter.allow(f"verify:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    data = _read_purpose_token(body.token, "verify") or {}
    user = db.get(User, data.get("sub", "")) if data else None
    if user is None or not user.is_active or data.get("em") != hashlib.sha256(user.email.encode()).hexdigest()[:16]:
        raise HTTPException(400, "the verification link is invalid or expired")
    if not email_verified(user):
        user.profile = {**(user.profile or {}), "email_verified_at": datetime.now(UTC).isoformat()}
        audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.email_verified", object_type="user", object_id=user.id)
        db.commit()
    return {"verified": True}


# ------------------------------------------------------------------ account deletion (right to erasure)
def purge_workspace(db: Session, ws_id: str) -> int:
    """Delete every tenant-owned row of a workspace, children before parents. Returns rows removed.
    The audit log is append-only and is kept, as with data retention (docs/decisions.md #8)."""
    removed = 0
    for table in reversed(Base.metadata.sorted_tables):
        if "workspace_id" in table.c and table.name not in ("workspaces", "audit_events", "memberships"):
            removed += db.execute(table.delete().where(table.c.workspace_id == ws_id)).rowcount or 0
    db.execute(Membership.__table__.delete().where(Membership.workspace_id == ws_id))
    db.execute(Workspace.__table__.delete().where(Workspace.id == ws_id))
    return removed


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=200)
    code: str | None = Field(default=None, max_length=20)
    confirm: str = Field(max_length=50)


@router.post("/account/delete")
def delete_account(
    body: DeleteAccountIn, request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Erase the account. Workspaces the user owns alone are deleted with all their data;
    a workspace that still has other members must get a new owner first."""
    if not auth_limiter.allow(f"delete:{user.id}:{_client_key(request)}"):
        raise HTTPException(429, "too many attempts")
    if body.confirm != "DELETE":
        raise HTTPException(422, "type DELETE to confirm")
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "password is wrong")
    if mfa.enabled(user) and (not body.code or mfa.verify_user_code(user, body.code) is None):
        raise HTTPException(401, "a valid two-factor code is required")
    owned = db.scalars(select(Workspace).where(Workspace.owner_id == user.id)).all()
    blocked = []
    for ws in owned:
        others = db.scalar(
            select(Membership).where(Membership.workspace_id == ws.id, Membership.user_id != user.id, Membership.status == "active")
        )
        if others is not None:
            blocked.append(ws.name)
    if blocked:
        raise HTTPException(409, f"transfer ownership first: {', '.join(blocked)}")
    for ws in owned:
        purge_workspace(db, ws.id)
    db.execute(Membership.__table__.delete().where(Membership.user_id == user.id))
    user_id = user.id
    user.email = f"deleted-{user_id}@deleted.invalid"
    user.name = ""
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.profile = {"deleted_at": datetime.now(UTC).isoformat()}
    user.is_active = False
    audit.record(
        db,
        workspace_id=None,
        actor=f"user:{user_id}",
        action="auth.account_deleted",
        object_type="user",
        object_id=user_id,
        meta={"workspaces_deleted": len(owned)},
    )
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"deleted": True, "workspaces_deleted": len(owned)}
