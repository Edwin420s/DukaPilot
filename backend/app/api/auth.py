from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db, set_tenant_context
from app.core.security import current_user
from app.models.entities import Business, ContactInquiry, User, UserSession
from app.schemas.contracts import (
    ContactInquiryIn,
    ForgotPasswordIn,
    LoginIn,
    MfaVerifyIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserProfilePatch,
    VerifyEmailIn,
)
from app.services.analytics_service import get_dashboard_overview
from app.services.auth_service import (
    begin_mfa_setup,
    confirm_mfa_setup,
    disable_mfa,
    login_user,
    logout_user,
    register_user,
    request_password_reset,
    reset_password,
    serialize_user,
    verify_email_token,
)
from app.services.billing_service import PLANS
from app.services.demo_seed import (
    DEMO_ADMIN_EMAIL,
    DEMO_ADMIN_PASSWORD,
    DEMO_OWNER_EMAIL,
    DEMO_OWNER_PASSWORD,
    ensure_demo_data,
    reset_demo_data,
)
from app.services.intelligence_service import refresh_and_list_recommendations
from app.services.ml_forecasting_service import compute_shop_intelligence_story

router = APIRouter()


@router.get("/plans")
def list_public_plans():
    return {"plans": list(PLANS.values())}


@router.get("/public/demo-snapshot")
def get_public_demo_snapshot(db: Session = Depends(get_db)):
    """Returns live, database-computed metrics from the public demo shop (zero static/hardcoded numbers)."""
    info = ensure_demo_data(db)
    biz = db.get(Business, info["business_id"])
    set_tenant_context(db, biz.id)
    ov = get_dashboard_overview(db, biz)
    recs = refresh_and_list_recommendations(db, biz)
    fin = ov["financial_overview"]
    perf = ov["performance_overview"]
    wc = ov["working_capital"]
    return {
        "business_name": biz.name,
        "location": biz.location,
        "currency": biz.currency,
        "safe_to_spend_on_stock_minor": wc["safe_to_spend_on_stock_minor"],
        "available_cash_minor": wc["available_cash_minor"],
        "immediate_obligations_minor": wc["immediate_obligations_minor"],
        "protected_reserves_minor": wc["protected_reserves_minor"],
        "today_received_minor": ov["today"]["money_received_minor"],
        "outstanding_receivables_minor": fin["outstanding_receivables_minor"],
        "overdue_receivables_minor": fin["overdue_receivables_minor"],
        "net_operating_result_minor": perf["net_operating_result_minor"],
        "personal_withdrawals_minor": perf["personal_withdrawals_minor"],
        "completeness_level": ov["data_completeness"]["level"],
        "top_action": recs[0]["title"] if recs else "All balances and stock levels are healthy.",
    }


@router.get("/public/demo-story")
def get_public_demo_story(db: Session = Depends(get_db)):
    """Returns Mama Amina's live ledger-backed Shop Story, Health Score, 14-day Forecast & Insights for the landing page."""
    info = ensure_demo_data(db)
    biz = db.get(Business, info["business_id"])
    set_tenant_context(db, biz.id)
    ov = get_dashboard_overview(db, biz)
    recs = refresh_and_list_recommendations(db, biz)
    story = compute_shop_intelligence_story(db, biz, language="en", horizon_days=14)
    fin = ov["financial_overview"]
    perf = ov["performance_overview"]
    wc = ov["working_capital"]
    return {
        "business_name": biz.name,
        "location": biz.location,
        "currency": biz.currency,
        "safe_to_spend_on_stock_minor": wc["safe_to_spend_on_stock_minor"],
        "available_cash_minor": wc["available_cash_minor"],
        "immediate_obligations_minor": wc["immediate_obligations_minor"],
        "protected_reserves_minor": wc["protected_reserves_minor"],
        "eligible_receivables_minor": wc["eligible_receivables_minor"],
        "today_received_minor": ov["today"]["money_received_minor"],
        "outstanding_receivables_minor": fin["outstanding_receivables_minor"],
        "overdue_receivables_minor": fin["overdue_receivables_minor"],
        "net_operating_result_minor": perf["net_operating_result_minor"],
        "personal_withdrawals_minor": perf["personal_withdrawals_minor"],
        "completeness_level": ov["data_completeness"]["level"],
        "top_action": recs[0]["title"] if recs else "All balances and stock levels are healthy.",
        "health": story["health"],
        "story": story["story"],
        "money_composition": story["money_composition"],
        "cash_forecast": {
            "headline": story["cash_forecast"]["headline"],
            "verdict": story["cash_forecast"]["verdict"],
            "projected_end_cash_minor": story["cash_forecast"]["projected_end_cash_minor"],
            "lowest_projected_cash_minor": story["cash_forecast"]["lowest_projected_cash_minor"],
            "reserve_floor_minor": story["cash_forecast"]["reserve_floor_minor"],
            "history": story["cash_forecast"]["history"][-7:],
            "forecast": story["cash_forecast"]["forecast"][:7],
        },
        "urgent_stockouts": story["product_intelligence"]["urgent_stockouts"][:3],
        "anomalies": story["anomalies"][:2],
        "top_customer_scores": story["customer_scores"][:3],
    }


@router.post("/auth/demo-reset")
def reset_demo_shop(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Resets only the sample demo shop (is_demo=True) cleanly for fresh testing or live investor demos."""
    if user.email not in (DEMO_OWNER_EMAIL, DEMO_ADMIN_EMAIL) and not user.is_platform_admin:
        raise HTTPException(status_code=403, detail="Only the demo account or platform admin can reset demo data.")
    res = reset_demo_data(db)
    return {"status": "reset", **res}


@router.post("/contact", status_code=201)
def submit_contact_inquiry(payload: ContactInquiryIn, db: Session = Depends(get_db)):
    inq = ContactInquiry(
        name=payload.name.strip(),
        email=payload.email.lower().strip(),
        phone=payload.phone.strip(),
        shop_name=payload.shop_name.strip(),
        message=payload.message.strip(),
    )
    db.add(inq)
    db.commit()
    db.refresh(inq)
    return {
        "id": inq.id,
        "message": "Thank you for reaching out. Our Nairobi support team will reply within 1 business day.",
    }


@router.post("/auth/register", status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    return register_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        phone=payload.phone,
        preferred_language=payload.preferred_language,
    )


@router.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    return login_user(
        db,
        email=payload.email,
        password=payload.password,
        mfa_code=payload.mfa_code,
        device_label=payload.device_label,
        request=request,
        response=response,
    )


@router.post("/auth/demo-login", response_model=TokenOut)
def demo_login(
    request: Request,
    response: Response,
    role: str = "owner",
    db: Session = Depends(get_db),
):
    """One-click sign-in into the clearly labelled interactive demo shop (Mama Amina's Minimart)."""
    ensure_demo_data(db)
    email = DEMO_ADMIN_EMAIL if role == "admin" else DEMO_OWNER_EMAIL
    pwd = DEMO_ADMIN_PASSWORD if role == "admin" else DEMO_OWNER_PASSWORD
    return login_user(
        db,
        email=email,
        password=pwd,
        mfa_code=None,
        device_label="Interactive Demo Session",
        request=request,
        response=response,
    )


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    return logout_user(db, request, response)


@router.get("/auth/session")
def session_status(request: Request, db: Session = Depends(get_db)):
    try:
        user = current_user(request, db)
    except HTTPException:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": serialize_user(user)}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return serialize_user(user)


@router.patch("/auth/me")
def update_me(payload: UserProfilePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip()
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(user)
    return serialize_user(user)


@router.get("/auth/sessions")
def list_sessions(db: Session = Depends(get_db), user: User = Depends(current_user)):
    sessions = (
        db.query(UserSession)
        .filter_by(user_id=user.id)
        .order_by(UserSession.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": s.id,
            "device_label": s.device_label,
            "ip_address": s.ip_address,
            "is_revoked": s.is_revoked,
            "expires_at": s.expires_at.isoformat(),
            "last_seen_at": s.last_seen_at.isoformat(),
            "created_at": s.created_at.isoformat(),
        }
        for s in sessions
    ]


@router.delete("/auth/sessions/{session_id}")
def revoke_session(session_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    sess = db.query(UserSession).filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess.is_revoked = True
    db.commit()
    return {"status": "revoked", "session_id": session_id}


@router.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    return request_password_reset(db, payload.email)


@router.post("/auth/reset-password")
def do_reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    return reset_password(db, payload.token, payload.new_password)


@router.post("/auth/verify-email")
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    return verify_email_token(db, payload.token)


@router.post("/auth/mfa/setup")
def mfa_setup(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return begin_mfa_setup(db, user)


@router.post("/auth/mfa/enable")
def mfa_enable(payload: MfaVerifyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return confirm_mfa_setup(db, user, payload.code)


@router.post("/auth/mfa/disable")
def mfa_disable(payload: MfaVerifyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return disable_mfa(db, user, payload.code)
