from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit, mfa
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
    if mfa.enabled(user):
        # Password is right; a second factor is still required. No session cookie yet.
        audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.mfa_challenge", object_type="user", object_id=user.id)
        db.commit()
        return {"mfa_required": True, "mfa_token": mfa.challenge_token(user.id)}
    return _finish_login(db, user, response, method="password")


def _finish_login(db: Session, user: User, response: Response, *, method: str) -> dict:
    token = create_token(user.id)
    _set_cookie(response, token)
    audit.record(db, workspace_id=None, actor=f"user:{user.id}", action="auth.login", object_type="user", object_id=user.id, meta={"method": method})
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
        select(Workspace.id, Workspace.name, Membership.role).join(Membership, Membership.workspace_id == Workspace.id).where(Membership.user_id == user.id, Membership.status == "active")
    ).all()
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name, "mfa": mfa.enabled(user)},
        "workspace": {"id": c.workspace.id, "name": c.workspace.name, "role": c.role, "monthly_budget_usd": c.workspace.monthly_budget_usd, "locale": c.workspace.locale},
        "workspaces": [{"id": r[0], "name": r[1], "role": r[2]} for r in rows],
        "ai": provider_status(),
    }
