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


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    mfa_code: str | None,
    device_label: str,
    request: Request,
    response: Response,
) -> dict:
    clean_email = email.lower().strip()
    ip_addr = request.client.host if request.client else "unknown"
    user = db.query(User).filter_by(email=clean_email).first()

    if not user:
        db.add(SecurityEvent(event_type="login_failed", ip_address=ip_addr, detail=f"unknown email={clean_email}"))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if user.locked_until and ensure_utc(user.locked_until) > utcnow():
        mins = max(1, int((ensure_utc(user.locked_until) - utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Account temporarily locked after repeated failed attempts. Try again in {mins} minute(s).",
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_logins:
            user.locked_until = utcnow() + timedelta(minutes=settings.lockout_minutes)
            db.add(SecurityEvent(user_id=user.id, event_type="account_locked", ip_address=ip_addr, detail="Max failed logins exceeded"))
        else:
            db.add(SecurityEvent(user_id=user.id, event_type="login_failed", ip_address=ip_addr, detail="Bad password"))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated.")

    if user.mfa_enabled:
        if not mfa_code:
            return {
                "access_token": "",
                "token_type": "bearer",
                "mfa_required": True,
                "user": None,
            }
        if not verify_totp_code(user.mfa_secret or "", mfa_code):
            raise HTTPException(status_code=401, detail="Invalid 6-digit authenticator code.")

    user.failed_login_attempts = 0
    user.locked_until = None

    sess, raw_session_token, csrf_token = create_user_session(db, user, request=request, device_label=device_label)
    db.add(SecurityEvent(user_id=user.id, event_type="login_success", ip_address=ip_addr, detail=f"device={device_label}"))
    db.commit()

    set_session_cookies(response, raw_session_token, csrf_token)
    jwt_token = create_access_token(user.id, session_id=sess.id)
    return {
        "access_token": jwt_token,
        "token_type": "bearer",
        "mfa_required": False,
        "user": serialize_user(user),
    }


def logout_user(db: Session, request: Request, response: Response) -> dict:
    import hmac

    import jwt

    from app.core.security import ALGORITHM

    raw_cookie = request.cookies.get(settings.cookie_name)
    if raw_cookie:
        sess = db.query(UserSession).filter_by(token_hash=hash_token(raw_cookie), is_revoked=False).first()
        if sess:
            csrf_header = request.headers.get("X-CSRF-Token", "").strip()
            csrf_cookie = request.cookies.get(settings.csrf_cookie_name, "").strip()
            if (
                not csrf_header
                or not csrf_cookie
                or not hmac.compare_digest(csrf_header, csrf_cookie)
                or not hmac.compare_digest(csrf_header, sess.csrf_token)
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Invalid or missing CSRF token.",
                )
            sess.is_revoked = True
            db.commit()

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            payload = jwt.decode(auth_header[7:].strip(), settings.secret_key, algorithms=[ALGORITHM])
            sid = payload.get("sid")
            if sid:
                sess = db.get(UserSession, sid)
                if sess:
                    sess.is_revoked = True
                    db.commit()
        except jwt.PyJWTError:
            pass

    clear_session_cookies(response)
    return {"status": "signed_out"}


def request_password_reset(db: Session, email: str) -> dict:
    user = db.query(User).filter_by(email=email.lower().strip()).first()
    token_out = None
    if user:
        raw_token = generate_secure_token(24)
        db.add(
            AuthToken(
                user_id=user.id,
                token_type="password_reset",
                token_hash=hash_token(raw_token),
                expires_at=utcnow() + timedelta(hours=1),
            )
        )
        db.add(SecurityEvent(user_id=user.id, event_type="password_reset_requested", detail="Reset token issued"))
        db.commit()
        if settings.environment != "production":
            token_out = raw_token
    return {
        "message": "If an account exists for that email, recovery instructions have been issued.",
        "reset_token": token_out,
    }


def reset_password(db: Session, token: str, new_password: str) -> dict:
    rec = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_hash == hash_token(token),
            AuthToken.token_type == "password_reset",
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not rec or ensure_utc(rec.expires_at) < utcnow():
        raise HTTPException(status_code=400, detail="This password reset link is invalid or has expired.")

    user = db.get(User, rec.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    rec.used_at = utcnow()
    # Revoke all existing sessions on password reset
    db.query(UserSession).filter_by(user_id=user.id).update({"is_revoked": True})
    db.add(SecurityEvent(user_id=user.id, event_type="password_reset", detail="Password changed and sessions revoked"))
    db.commit()
    return {"message": "Your password has been updated. Please sign in with your new password."}


def verify_email_token(db: Session, token: str) -> dict:
    rec = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_hash == hash_token(token),
            AuthToken.token_type == "email_verify",
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not rec or ensure_utc(rec.expires_at) < utcnow():
        raise HTTPException(status_code=400, detail="This verification link is invalid or has expired.")

    user = db.get(User, rec.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")
    user.is_email_verified = True
    rec.used_at = utcnow()
    db.commit()
    return {"message": "Email verified successfully.", "email": user.email}


def begin_mfa_setup(db: Session, user: User) -> dict:
    secret = generate_totp_secret()
    user.mfa_secret = secret
    db.commit()
    return {
        "secret": secret,
        "otpauth_uri": get_totp_uri(user.email, secret),
    }


def confirm_mfa_setup(db: Session, user: User, code: str) -> dict:
    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="Start authenticator setup first.")
    if not verify_totp_code(user.mfa_secret, code):
        raise HTTPException(status_code=400, detail="Code did not match. Check your authenticator app and try again.")
    user.mfa_enabled = True
    db.add(SecurityEvent(user_id=user.id, event_type="mfa_enabled", detail="TOTP MFA enabled"))
    db.commit()
    return {"mfa_enabled": True, "message": "Two-factor authentication is now active."}


def disable_mfa(db: Session, user: User, code: str) -> dict:
    if not user.mfa_enabled:
        return {"mfa_enabled": False}
    if not verify_totp_code(user.mfa_secret or "", code):
        raise HTTPException(status_code=400, detail="Invalid authenticator code.")
    user.mfa_enabled = False
    user.mfa_secret = None
    db.add(SecurityEvent(user_id=user.id, event_type="mfa_disabled", detail="TOTP MFA disabled"))
    db.commit()
    return {"mfa_enabled": False, "message": "Two-factor authentication has been turned off."}
