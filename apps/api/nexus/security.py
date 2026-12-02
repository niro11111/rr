from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any

import bcrypt
import jwt

from nexus.config import get_settings

ROLE_RANK = {"viewer": 0, "operator": 1, "admin": 2, "owner": 3}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(minutes=s.jwt_ttl_minutes), "typ": "access"}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> str | None:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("typ") != "access":
        return None
    return data.get("sub")


def role_at_least(role: str, minimum: str) -> bool:
    return ROLE_RANK.get(role, -1) >= ROLE_RANK[minimum]


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def payload_hash(kind: str, scope_id: str | None, payload: dict) -> str:
    """Exact-payload binding for approvals (section 19): any change to the payload changes the hash."""
    return hashlib.sha256(f"{kind}|{scope_id or ''}|{canonical_json(payload)}".encode()).hexdigest()


SECRET_HINTS = ("api_key", "apikey", "secret", "password", "token", "authorization", "private_key")


def redact(obj: Any) -> Any:
    """Recursively mask values whose keys look like secrets. Used for audit metadata and logs."""
    if isinstance(obj, dict):
        return {k: ("***" if any(h in k.lower() for h in SECRET_HINTS) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


class RateLimiter:
    """Simple in-memory sliding-window limiter (per process). Replace with Redis for multi-instance."""

    def __init__(self, limit: int, window_s: float):
        self.limit, self.window = limit, window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_limiter = RateLimiter(limit=20, window_s=60)
action_limiter = RateLimiter(limit=120, window_s=60)
