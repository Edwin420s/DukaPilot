import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import User, UserSession

ALGORITHM = "HS256"
_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, Exception):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_access_token(user_id: str, session_id: str | None = None) -> str:
    expires = utcnow() + timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": user_id, "exp": expires}
    if session_id:
        payload["sid"] = session_id
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def create_signed_download_token(resource_id: str, business_id: str, ttl_seconds: int = 300) -> str:
    expires = utcnow() + timedelta(seconds=ttl_seconds)
    return jwt.encode(
        {"rid": resource_id, "bid": business_id, "exp": expires, "purpose": "download"},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


