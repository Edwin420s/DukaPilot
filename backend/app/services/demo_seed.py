from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import (
    AuditEvent,
    Business,
    Customer,
    ExpenseCategory,
    FinancialAccount,
    MpesaTransaction,
    Product,
    Supplier,
    User,
)
from app.services.billing_service import change_subscription_plan
from app.services.business_service import create_business_with_defaults, invite_team_member
from app.services.intelligence_service import refresh_and_list_recommendations
from app.services.inventory_service import create_product
from app.services.ledger_service import post_opening_balances
from app.services.reconciliation_service import complete_reconciliation, start_reconciliation
from app.services.transaction_service import record_business_transaction

DEMO_OWNER_EMAIL = "amina@dukapilot.co.ke"
DEMO_OWNER_PASSWORD = "DukaPilotDemo2027!"
DEMO_ADMIN_EMAIL = "admin@dukapilot.co.ke"
DEMO_ADMIN_PASSWORD = "DukaPilotAdmin2027!"


def ensure_demo_data(db: Session) -> dict:
    """Idempotently seeds a realistic, clearly labelled Kenyan minimart demo shop & platform admin."""
    admin = db.query(User).filter_by(email=DEMO_ADMIN_EMAIL).first()
    if not admin:
        admin = User(
            email=DEMO_ADMIN_EMAIL,
            full_name="DukaPilot Operations Admin",
            phone="+254700000001",
            password_hash=hash_password(DEMO_ADMIN_PASSWORD),
            is_email_verified=True,
            is_platform_admin=True,
        )
        db.add(admin)
        db.commit()

    owner = db.query(User).filter_by(email=DEMO_OWNER_EMAIL).first()
    if owner:
        biz = db.query(Business).filter_by(is_demo=True).first()
        if biz:
            return {"owner_email": DEMO_OWNER_EMAIL, "business_id": biz.id, "seeded": False}

    if not owner:
        owner = User(
            email=DEMO_OWNER_EMAIL,
            full_name="Amina Hassan",
            phone="+254712340011",
            password_hash=hash_password(DEMO_OWNER_PASSWORD),
            is_email_verified=True,
            is_platform_admin=False,
        )
        db.add(owner)
        db.commit()
        db.refresh(owner)

    biz = create_business_with_defaults(
        db,
        owner=owner,
        name="Mama Amina's Minimart (Demo)",
        business_type="Neighbourhood Minimart",
        location="Kilimani, Nairobi",
        phone="+254712340011",
        email=DEMO_OWNER_EMAIL,
        country_code="KE",
        currency="KES",
        timezone_str="Africa/Nairobi",
        is_demo=True,
    )
    biz.awc_receivable_eligibility_pct = 50
    biz.awc_payable_window_days = 7
    biz.awc_protected_reserve_minor = 500000  # KES 5,000 protected rent reserve
    biz.awc_protected_reserve_pct = 10
    biz.onboarding_completed = True
    db.commit()

    # Upgrade demo shop to Growth plan so all features can be explored
    change_subscription_plan(db, business=biz, user_id=owner.id, plan_code="growth", payment_method="mpesa")

    # Add a realistic shop assistant (cashier)
    invite_team_member(
        db,
        business=biz,
        actor=owner,
        email="brian.cashier@dukapilot.co.ke",
        full_name="Brian Otieno",
        role="cashier",
        temporary_password="DukaCashier2027!",
    )

    today = datetime.now(timezone.utc).date()
    start_day = today - timedelta(days=14)

