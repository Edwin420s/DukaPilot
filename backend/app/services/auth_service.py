from datetime import timedelta

from fastapi import HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    clear_session_cookies,
    create_access_token,
    create_user_session,
    ensure_utc,
    generate_secure_token,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    hash_token,
    set_session_cookies,
    utcnow,
    verify_password,
    verify_totp_code,
)
from app.models.entities import AuthToken, SecurityEvent, User, UserSession


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "is_email_verified": user.is_email_verified,
        "is_platform_admin": user.is_platform_admin,
        "preferred_language": user.preferred_language,
        "mfa_enabled": user.mfa_enabled,
        "created_at": user.created_at.isoformat(),
    }


def register_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    phone: str = "",
    preferred_language: str = "en",
) -> dict:
    clean_email = email.lower().strip()
    if db.query(User).filter_by(email=clean_email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=clean_email,
        full_name=full_name.strip(),
        phone=phone.strip(),
        password_hash=hash_password(password),
        preferred_language=preferred_language,
        is_email_verified=False,
    )
    db.add(user)
    db.flush()

    raw_verify_token = generate_secure_token(24)
    db.add(
        AuthToken(
            user_id=user.id,
            token_type="email_verify",
            token_hash=hash_token(raw_verify_token),
            expires_at=utcnow() + timedelta(hours=24),
        )
    )
    db.commit()
    db.refresh(user)
    return {
        **serialize_user(user),
        "verification_token": raw_verify_token if settings.environment != "production" else None,
    }


