"""Two-factor authentication with TOTP (RFC 6238), compatible with Google Authenticator, 1Password, Authy etc.

The shared secret is encrypted at rest (Fernet, key derived from NEXUS_JWT_SECRET). Recovery codes are stored
only as SHA-256 hashes and are single-use. A code can be used once (replay protection on the time step).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import jwt
from cryptography.fernet import Fernet, InvalidToken

from nexus.config import get_settings
from nexus.models import User

STEP = 30
DIGITS = 6
ISSUER = "INSTINCT NEXUS"


def _fernet() -> Fernet:
    key = hashlib.sha256(("nexus-mfa|" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    n = (struct.unpack(">I", digest[off : off + 4])[0] & 0x7FFFFFFF) % (10**DIGITS)
    return str(n).zfill(DIGITS)


def totp(secret: str, at: float | None = None) -> str:
    return _code(secret, int((at if at is not None else time.time()) // STEP))


def match_step(secret: str, code: str, at: float | None = None, window: int = 1) -> int | None:
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != DIGITS:
        return None
    now = int((at if at is not None else time.time()) // STEP)
    for step in range(now - window, now + window + 1):
        if hmac.compare_digest(_code(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, email: str) -> str:
    return f"otpauth://totp/{quote(ISSUER)}:{quote(email)}?secret={secret}&issuer={quote(ISSUER)}&digits={DIGITS}&period={STEP}"


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(blob: str) -> str | None:
    try:
        return _fernet().decrypt(blob.encode()).decode()
    except InvalidToken:
        return None


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace("-", "").encode()).hexdigest()


def new_recovery_codes(n: int = 8) -> tuple[list[str], list[str]]:
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(n)]
    return codes, [_hash_code(c) for c in codes]


def state(user: User) -> dict:
    return dict((user.profile or {}).get("mfa") or {})


def enabled(user: User) -> bool:
    return bool(state(user).get("enabled"))


def save_state(user: User, st: dict) -> None:
    user.profile = {**(user.profile or {}), "mfa": st}


def verify_user_code(user: User, code: str, *, pending: bool = False) -> str | None:
    """Return 'totp' or 'recovery' when the code is valid (and consume it), else None."""
    st = state(user)
    blob = st.get("pending_secret" if pending else "secret")
    secret = decrypt(blob) if blob else None
    if secret:
        step = match_step(secret, code)
        if step is not None and step > int(st.get("last_step", -1)):
            st["last_step"] = step
            save_state(user, st)
            return "totp"
    if not pending:
        h = _hash_code(code)
        codes = list(st.get("recovery") or [])
        if h in codes:
            codes.remove(h)
            st["recovery"] = codes
            save_state(user, st)
            return "recovery"
    return None


def challenge_token(user_id: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + timedelta(minutes=5), "typ": "mfa"}, get_settings().jwt_secret, algorithm="HS256"
    )


def read_challenge(token: str) -> str | None:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data.get("sub") if data.get("typ") == "mfa" else None
