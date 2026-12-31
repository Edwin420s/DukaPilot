from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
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

router = APIRouter()


@router.get("/plans")
def list_public_plans():
    return {"plans": list(PLANS.values())}


@router.get("/public/demo-snapshot")
def get_public_demo_snapshot(db: Session = Depends(get_db)):
    """Returns live, database-computed metrics from the public demo shop (zero static/hardcoded numbers)."""
    info = ensure_demo_data(db)
    biz = db.get(Business, info["business_id"])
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


