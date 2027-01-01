from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.core.database import set_tenant_context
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
from app.services.billing_service import activate_demo_subscription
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
    return _ensure_demo_data_inner(db)


def _ensure_demo_data_inner(db: Session) -> dict:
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
    biz.weekly_sales_goal_minor = 6500000  # KES 65,000 weekly sales target
    biz.weekly_profit_goal_minor = 1500000  # KES 15,000 weekly profit target
    biz.kra_pin = "A009182736Z"
    biz.onboarding_completed = True
    db.commit()

    # Activate Growth plan strictly for the clearly labelled demo shop (is_demo=True)
    activate_demo_subscription(db, business=biz, user_id=owner.id, plan_code="growth")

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

    nwd = suppliers["Nairobi Wholesale Distributors"]
    rvd = suppliers["Rift Valley Dairy Co-op"]
    kgw = suppliers["Kilimani General Wholesalers"]

    # 5. Stock purchases (from multiple suppliers for price comparison + supplier invoices due soon!)
    _tx(
        tx_type="stock_purchase",
        amount_minor=14000 * 15,
        tx_date=today - timedelta(days=12),
        payment_method="mpesa",
        account_id=mpesa_acc.id,
        supplier_id=nwd.id,
        product_id=products["Jogoo Maize Flour 2kg"].id,
        quantity=15,
        unit_cost_minor=14000,
        mpesa_reference="SJL41A9K2P",
        description="Restocked 15 pkts Jogoo Maize Flour (Nairobi Wholesale)",
    )
    _tx(
        tx_type="stock_purchase",
        amount_minor=14800 * 10,
        tx_date=today - timedelta(days=9),
        payment_method="credit",
        supplier_id=kgw.id,
        product_id=products["Jogoo Maize Flour 2kg"].id,
        quantity=10,
        unit_cost_minor=14800,
        due_date=today + timedelta(days=3),
        invoice_number="KGW-2026-881",
        description="Credit restock: 10 pkts Jogoo Maize Flour",
    )
    _tx(
        tx_type="stock_purchase",
        amount_minor=28000 * 12,
        tx_date=today - timedelta(days=8),
        payment_method="credit",
        supplier_id=nwd.id,
        product_id=products["Fresh Fry Cooking Oil 1L"].id,
        quantity=12,
        unit_cost_minor=28000,
        due_date=today + timedelta(days=4),
        invoice_number="NWD-2026-442",
        description="Credit restock: 12 btls Cooking Oil 1L",
    )
    _tx(
        tx_type="stock_purchase",
        amount_minor=5400 * 30,
        tx_date=today - timedelta(days=5),
        payment_method="credit",
        supplier_id=rvd.id,
        product_id=products["Brookside Fresh Milk 500ml"].id,
        quantity=30,
        unit_cost_minor=5400,
        due_date=today - timedelta(days=1),  # Overdue supplier bill!
        invoice_number="RVD-2026-190",
        description="Milk crate delivery — 30 pkts",
    )
    # Partial payment to NWD
    _tx(
        tx_type="supplier_payment",
        amount_minor=150000,
        tx_date=today - timedelta(days=3),
        payment_method="mpesa",
        account_id=mpesa_acc.id,
        supplier_id=nwd.id,
        mpesa_reference="SJM77X2Q1R",
        description="Partial payment on NWD-2026-442",
    )

    # 6. Realistic 12-day sales activity (cash & M-Pesa)
    sales_plan = [
        (11, "Jogoo Maize Flour 2kg", 20, "cash", None),
        (11, "Brookside Fresh Milk 500ml", 24, "mpesa", "SJK10M9A11"),
        (10, "Fresh Fry Cooking Oil 1L", 12, "mpesa", "SJK22B8C12"),
        (10, "Pishori Basmati Rice 2kg", 11, "cash", None),
        (9, "Kabras Sugar 1kg", 24, "cash", None),
        (8, "Supa Loaf Bread 400g", 19, "cash", None),
        (8, "Menengai Bar Soap 1kg", 14, "mpesa", "SJL33C2D18"),
        (7, "Pishori Basmati Rice 2kg", 12, "mpesa", "SJL55D4E13"),
        (6, "Coca-Cola 500ml Soda", 32, "cash", None),
        (6, "Fresh Fry Cooking Oil 1L", 9, "cash", None),
        (5, "Brookside Fresh Milk 500ml", 25, "cash", None),
        (4, "Fresh Fry Cooking Oil 1L", 8, "mpesa", "SJM19F6G14"),
        (4, "Kabras Sugar 1kg", 20, "mpesa", "SJM44E1H19"),
        (3, "Jogoo Maize Flour 2kg", 22, "cash", None),
        (3, "Supa Loaf Bread 400g", 18, "cash", None),
        (2, "Menengai Bar Soap 1kg", 18, "mpesa", "SJM82H3J15"),
        (2, "Pishori Basmati Rice 2kg", 10, "cash", None),
        (1, "Kabras Sugar 1kg", 16, "cash", None),
        (1, "Brookside Fresh Milk 500ml", 18, "mpesa", "SJN14K7L16"),
        (0, "Jogoo Maize Flour 2kg", 16, "cash", None),
        (0, "Fresh Fry Cooking Oil 1L", 6, "mpesa", "SJN98P2M17"),
        (0, "Coca-Cola 500ml Soda", 28, "cash", None),
    ]
    for days_ago, pname, qty, pm, mref in sales_plan:
        p = products[pname]
        _tx(
            tx_type="cash_sale",
            amount_minor=p.selling_price_minor * qty,
            tx_date=today - timedelta(days=days_ago),
            payment_method=pm,
            account_id=mpesa_acc.id if pm == "mpesa" else cash_acc.id,
            product_id=p.id,
            quantity=qty,
            mpesa_reference=mref,
            verification_status="provider_verified" if (mref and days_ago >= 3) else ("customer_confirmed" if mref else "confirmed"),
            description=f"Sold {qty} {p.unit} {p.name}",
        )

    # Upgrade older M-Pesa records to provider_verified to illustrate verification distinction cleanly
    for mp in db.query(MpesaTransaction).filter_by(business_id=biz.id).all():
        if mp.mpesa_receipt in ("SJK10M9A11", "SJK22B8C12", "SJL55D4E13", "SJM19F6G14"):
            mp.verification_status = "provider_verified"
            mp.payer_name = "M-Pesa Customer"
        elif mp.mpesa_receipt == "SJN98P2M17":
            mp.verification_status = "manually_recorded"
    db.commit()

    # 7. Customer Credit Sales & Partial Repayments (overdue + current)
    _tx(
        tx_type="credit_sale",
        amount_minor=540000,  # KES 5,400
        tx_date=today - timedelta(days=11),
        payment_method="credit",
        customer_id=customers["David Ochieng"].id,
        due_date=today - timedelta(days=4),  # 4 days overdue!
        description="Bulk salon supplies — milk, sugar & soap",
    )
    _tx(
        tx_type="customer_payment",
        amount_minor=200000,  # Partial repayment KES 2,000 -> owes KES 3,400 overdue
        tx_date=today - timedelta(days=5),
        payment_method="mpesa",
        account_id=mpesa_acc.id,
        customer_id=customers["David Ochieng"].id,
        mpesa_reference="SJM31R8N21",
        description="Partial M-Pesa repayment from David Ochieng",
    )
    _tx(
        tx_type="credit_sale",
        amount_minor=285000,  # KES 2,850
        tx_date=today - timedelta(days=6),
        payment_method="credit",
        customer_id=customers["Grace Wanjiku"].id,
        due_date=today - timedelta(days=1),  # 1 day overdue
        description="Weekly household groceries on credit",
    )
    _tx(
        tx_type="credit_sale",
        amount_minor=420000,  # KES 4,200
        tx_date=today - timedelta(days=2),
        payment_method="credit",
        customer_id=customers["Samuel Kiprop"].id,
        due_date=today + timedelta(days=5),  # Current, not yet overdue
        description="Cooking oil & maize flour for restaurant",
    )

    # 8. Shop Operating Expenses (distinct from Personal Withdrawals!)
    expenses = [
        (10, "Rent", 1200000, "bank", bank_acc.id, "Monthly Kilimani shop rent"),
        (7, "Electricity", 240000, "mpesa", mpesa_acc.id, "Kenya Power prepaid tokens"),
        (5, "Employee wages", 450000, "mpesa", mpesa_acc.id, "Weekly assistant wages — Brian"),
        (3, "Transport", 110000, "cash", cash_acc.id, "Tuk-tuk delivery from wholesale market"),
        (1, "Packaging", 65000, "cash", cash_acc.id, "Eco carrier bags & paper wraps"),
        (0, "Internet", 50000, "mpesa", mpesa_acc.id, "Shop Wi-Fi & M-Pesa phone bundles"),
    ]
    for d_ago, cat_name, amt, pm, aid, desc in expenses:
        _tx(
            tx_type="expense",
            amount_minor=amt,
            tx_date=today - timedelta(days=d_ago),
            payment_method=pm,
            account_id=aid,
            expense_category_id=exp_cats[cat_name].id,
            description=desc,
        )

    # 9. Personal Withdrawals (Owner Drawings — clearly separated from shop expenses!)
    _tx(
        tx_type="owner_withdrawal",
        amount_minor=350000,  # KES 3,500
        tx_date=today - timedelta(days=6),
        payment_method="cash",
        account_id=cash_acc.id,
        description="School transport & home groceries",
    )
    _tx(
        tx_type="owner_withdrawal",
        amount_minor=250000,  # KES 2,500
        tx_date=today - timedelta(days=2),
        payment_method="mpesa",
        account_id=mpesa_acc.id,
        description="Household utility bill & family upkeep",
    )

    # 10. Account Transfer (M-Pesa Till -> Cash Box)
    _tx(
        tx_type="account_transfer",
        amount_minor=500000,
        tx_date=today - timedelta(days=4),
        payment_method="mpesa",
        account_id=mpesa_acc.id,
        counter_account_id=cash_acc.id,
        description="Withdrew M-Pesa float to cash box for change",
    )

    # 11. Completed Reconciliation for Cash Box (yesterday — exact match!)
    rec = start_reconciliation(
        db,
        business=biz,
        user_id=owner.id,
        account_id=cash_acc.id,
        counted_balance_minor=0,  # will set to exact expected below
        reconciliation_date=today - timedelta(days=1),
        notes="End-of-day cash drawer count matched",
    )
    from app.models.entities import Reconciliation
    rec_row = db.get(Reconciliation, rec["id"])
    rec_row.counted_balance_minor = rec_row.expected_balance_minor
    rec_row.variance_minor = 0
    db.commit()
    complete_reconciliation(
        db,
        business=biz,
        user_id=owner.id,
        reconciliation_id=rec["id"],
        notes="Drawer verified — exact match with ledger",
        post_adjustment=False,
    )

    # 12. Generate grounded rule-based recommendations & notifications
    refresh_and_list_recommendations(db, biz)

    return {"owner_email": DEMO_OWNER_EMAIL, "business_id": biz.id, "seeded": True}


def reset_demo_data(db: Session) -> dict:
    """Safely resets ONLY the clearly labelled demo business (is_demo=True) under strict tenant context."""
    return _reset_demo_data_inner(db)


def _reset_demo_data_inner(db: Session) -> dict:
    from app.models.entities import (
        AccountingPeriod,
        Attachment,
        BillingInvoice,
        BusinessTransaction,
        CreditSale,
        CustomerPayment,
        IdempotencyRecord,
        JournalEntry,
        JournalLine,
        Membership,
        ModelRun,
        Notification,
        NotificationPreference,
        OutboxEvent,
        Recommendation,
        Reconciliation,
        ReportExport,
        StockMovement,
        Subscription,
        SupplierInvoice,
        SupplierPayment,
        SyncOperation,
    )

    demo_businesses = db.query(Business).filter_by(is_demo=True).all()
    for biz in demo_businesses:
        bid = biz.id
        set_tenant_context(db, bid)
        # Delete child rows in FK-safe dependency order
        db.query(Attachment).filter_by(business_id=bid).delete()
        db.query(MpesaTransaction).filter_by(business_id=bid).delete()
        db.query(CustomerPayment).filter_by(business_id=bid).delete()
        db.query(CreditSale).filter_by(business_id=bid).delete()
        db.query(SupplierPayment).filter_by(business_id=bid).delete()
        db.query(SupplierInvoice).filter_by(business_id=bid).delete()
        db.query(StockMovement).filter_by(business_id=bid).delete()
        db.query(Reconciliation).filter_by(business_id=bid).delete()
        db.query(BusinessTransaction).filter_by(business_id=bid).delete()

        entry_ids = [row[0] for row in db.query(JournalEntry.id).filter_by(business_id=bid).all()]
        if entry_ids:
            db.query(JournalLine).filter(JournalLine.entry_id.in_(entry_ids)).delete(synchronize_session=False)
            db.query(JournalEntry).filter_by(business_id=bid).update({"reverses_entry_id": None, "reversed_by_entry_id": None})
            db.query(JournalEntry).filter_by(business_id=bid).delete()

        db.query(ExpenseCategory).filter_by(business_id=bid).delete()
        db.query(Product).filter_by(business_id=bid).delete()
        db.query(Customer).filter_by(business_id=bid).delete()
        db.query(Supplier).filter_by(business_id=bid).delete()
        db.query(FinancialAccount).filter_by(business_id=bid).delete()
        db.query(AccountingPeriod).filter_by(business_id=bid).delete()
        db.query(Recommendation).filter_by(business_id=bid).delete()
        db.query(ModelRun).filter_by(business_id=bid).delete()
        db.query(Notification).filter_by(business_id=bid).delete()
        db.query(NotificationPreference).filter_by(business_id=bid).delete()
        db.query(SyncOperation).filter_by(business_id=bid).delete()
        db.query(IdempotencyRecord).filter_by(business_id=bid).delete()
        db.query(ReportExport).filter_by(business_id=bid).delete()
        db.query(BillingInvoice).filter_by(business_id=bid).delete()
        db.query(Subscription).filter_by(business_id=bid).delete()
        db.query(OutboxEvent).filter_by(business_id=bid).delete()
        db.query(AuditEvent).filter_by(business_id=bid).delete()
        db.query(Membership).filter_by(business_id=bid).delete()
        db.delete(biz)
    db.commit()
    return ensure_demo_data(db)
