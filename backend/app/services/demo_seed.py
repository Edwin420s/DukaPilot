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

    cash_acc = db.query(FinancialAccount).filter_by(business_id=biz.id, code="1000").first()
    mpesa_acc = db.query(FinancialAccount).filter_by(business_id=biz.id, code="1010").first()
    bank_acc = db.query(FinancialAccount).filter_by(business_id=biz.id, code="1020").first()
    mpesa_acc.account_ref = "Till 542891"
    bank_acc.provider_name = "Equity Bank Kenya"
    db.commit()

    # 1. Opening cash & M-Pesa balances (14 days ago)
    post_opening_balances(
        db,
        business=biz,
        user_id=owner.id,
        as_of_date=start_day,
        balances=[
            {"account_id": cash_acc.id, "amount_minor": 1850000},   # KES 18,500
            {"account_id": mpesa_acc.id, "amount_minor": 3400000},  # KES 34,000
            {"account_id": bank_acc.id, "amount_minor": 6500000},   # KES 65,000
        ],
    )

    # 2. Seed Suppliers
    sup_data = [
        ("Nairobi Wholesale Distributors", "+254700441122", "orders@nwd.co.ke", "Staples & Groceries"),
        ("Rift Valley Dairy Co-op", "+254722889900", "sales@rvdairy.co.ke", "Dairy & Beverages"),
        ("Kilimani General Wholesalers", "+254733556677", "supply@kilimaniwh.co.ke", "Household & Personal Care"),
    ]
    suppliers = {}
    for name, phone, email, cat in sup_data:
        s = Supplier(business_id=biz.id, name=name, phone=phone, email=email, category=cat)
        db.add(s)
        db.flush()
        suppliers[name] = s
    db.commit()

    # 3. Seed Customers
    cust_data = [
        ("Grace Wanjiku", "+254711223344", 1000000, "Apartment 4B, pays end of week"),
        ("David Ochieng", "+254722334455", 1500000, "Local salon owner — buys milk & sugar in bulk"),
        ("Faith Muthoni", "+254733445566", 800000, "Regular neighbour"),
        ("Samuel Kiprop", "+254701556677", 1200000, "Restaurant next door"),
    ]
    customers = {}
    for name, phone, limit, notes in cust_data:
        c = Customer(business_id=biz.id, name=name, phone=phone, credit_limit_minor=limit, notes=notes)
        db.add(c)
        db.flush()
        customers[name] = c
    db.commit()

    # 4. Seed Kenyan Retail Products (real prices in cents!)
    prod_specs = [
        ("Jogoo Maize Flour 2kg", "UNG-2KG", "Staples", "pkt", 14200, 18500, 52, 8),
        ("Fresh Fry Cooking Oil 1L", "OIL-1L", "Cooking", "btl", 28500, 36000, 29, 8),  # Ends at 6 -> Low stock!
        ("Kabras Sugar 1kg", "SUG-1KG", "Staples", "pkt", 15500, 20000, 72, 8),
        ("Brookside Fresh Milk 500ml", "MLK-500", "Dairy", "pkt", 5500, 7500, 42, 10), # Ends at 5 -> Low stock!
        ("Supa Loaf Bread 400g", "BRD-400", "Bakery", "loaf", 5200, 6800, 42, 6),      # Ends at 5 -> Low stock!
        ("Menengai Bar Soap 1kg", "SOP-1KG", "Household", "bar", 17000, 22500, 48, 6),
        ("Pishori Basmati Rice 2kg", "RIC-2KG", "Staples", "pkt", 34000, 44000, 46, 5),
        ("Coca-Cola 500ml Soda", "SDA-500", "Beverages", "btl", 5000, 7500, 88, 10),
        ("Premium Olive Oil 500ml", "OLV-500", "Specialty", "btl", 78000, 95000, 9, 3),  # Slow mover!
        ("Imported Coffee Beans 500g", "COF-500", "Specialty", "tin", 92000, 115000, 6, 2),  # Slow mover!
    ]
    products = {}
    for name, sku, cat, unit, cost, price, qty, thresh in prod_specs:
        p_dict = create_product(
            db,
            business=biz,
            user_id=owner.id,
            payload=SimpleNamespace(
                name=name,
                sku=sku,
                barcode=f"616{sku.replace('-', '')}",
                category=cat,
                unit=unit,
                purchase_cost_minor=cost,
                selling_price_minor=price,
                quantity_on_hand=qty,
                low_stock_threshold=thresh,
            ),
        )
        products[name] = db.get(Product, p_dict["id"])

    exp_cats = {c.name: c for c in db.query(ExpenseCategory).filter_by(business_id=biz.id).all()}

    def _tx(**kwargs):
        defaults = dict(
            tx_type="cash_sale",
            amount_minor=10000,
            tx_date=today,
            payment_method="cash",
            account_id=cash_acc.id,
            counter_account_id=None,
            expense_category_id=None,
            customer_id=None,
            credit_sale_id=None,
            supplier_id=None,
            supplier_invoice_id=None,
            product_id=None,
            quantity=None,
            unit_cost_minor=None,
            due_date=None,
            invoice_number=None,
            mpesa_reference=None,
            verification_status=None,
            description="",
            reference=None,
            source="web",
            client_operation_id=None,
        )
        defaults.update(kwargs)
        return record_business_transaction(
            db,
            business=biz,
            user_id=owner.id,
            user_role="owner",
            payload=SimpleNamespace(**defaults),
            commit=True,
        )

