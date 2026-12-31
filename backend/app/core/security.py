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
UNSAFE_HTTP_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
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


def verify_signed_download_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        if payload.get("purpose") != "download":
            raise HTTPException(status_code=403, detail="Invalid download token")
        return payload
    except jwt.PyJWTError:
        raise HTTPException(status_code=403, detail="Download link has expired or is invalid.")


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_uri(email: str, secret: str) -> str:
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name="DukaPilot")


def verify_totp_code(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    cleaned = code.strip().replace(" ", "")
    return pyotp.TOTP(secret).verify(cleaned, valid_window=1)


def create_user_session(
    db: Session,
    user: User,
    request: Request | None = None,
    device_label: str = "Web Browser",
) -> tuple[UserSession, str, str]:
    raw_session_token = generate_secure_token(32)
    csrf_token = generate_secure_token(24)
    ip_addr = request.client.host if (request and request.client) else "unknown"
    ua = (request.headers.get("user-agent", "")[:240]) if request else ""
    sess = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        csrf_token=csrf_token,
        device_label=device_label[:120],
        ip_address=ip_addr[:64],
        user_agent=ua,
        expires_at=utcnow() + timedelta(hours=settings.session_hours),
        last_seen_at=utcnow(),
    )
    db.add(sess)
    db.flush()
    return sess, raw_session_token, csrf_token


def set_session_cookies(response: Response, raw_session_token: str, csrf_token: str) -> None:
    max_age = settings.session_hours * 3600
    response.set_cookie(
        key=settings.cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(settings.cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


def verify_webhook_signature(body: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. Check Authorization: Bearer <token>
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
            user_id = payload.get("sub")
            sid = payload.get("sid")
        except jwt.PyJWTError:
            raise credentials_error
        if sid:
            sess = db.get(UserSession, sid)
            if not sess or sess.is_revoked or ensure_utc(sess.expires_at) < utcnow():
                raise credentials_error
        user = db.get(User, user_id) if user_id else None
        if not user or not user.is_active:
            raise credentials_error
        return user

    # 2. Check secure HTTP-only server-managed session cookie
    raw_cookie = request.cookies.get(settings.cookie_name)
    if raw_cookie:
        sess = (
            db.query(UserSession)
            .filter(
                UserSession.token_hash == hash_token(raw_cookie),
                UserSession.is_revoked.is_(False),
            )
            .first()
        )
        if not sess or ensure_utc(sess.expires_at) < utcnow():
            raise credentials_error

        # Enforce server-bound double-submit CSRF verification on all cookie-authenticated mutations
        if request.method.upper() in UNSAFE_HTTP_METHODS:
            csrf_header = request.headers.get("X-CSRF-Token", "").strip()
            csrf_cookie = request.cookies.get(settings.csrf_cookie_name, "").strip()
            if (
                not csrf_header
                or not csrf_cookie
                or not hmac.compare_digest(csrf_header, csrf_cookie)
                or not hmac.compare_digest(csrf_header, sess.csrf_token)
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid or missing CSRF token. Refresh the page and try again.",
                )

        user = db.get(User, sess.user_id)
        if not user or not user.is_active:
            raise credentials_error
        request.state.session = sess
        return user

    raise credentials_error
