from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.entities import Business, Membership, Product, User
from app.services.analytics_service import compute_working_capital
from app.services.business_service import create_business_with_defaults
from app.services.inventory_service import create_product
from app.services.ledger_service import compute_account_balances
from app.services.transaction_service import record_business_transaction
from tests.conftest import create_shop, register_and_login


def _utc_today():
    return datetime.now(timezone.utc).date()


def _assert_trial_balance_zero(client, headers, bid: str):
    tb = client.get(f"/api/v1/businesses/{bid}/reports/live/trial_balance", headers=headers)
    assert tb.status_code == 200
    summary = tb.json()["summary"]
    assert summary["is_balanced"] is True
    assert summary["total_debits_minor"] == summary["total_credits_minor"]


def test_two_cashiers_concurrent_sales_prevent_oversell_and_stay_balanced(tmp_path):
    """Simulates two cashiers selling the same low-stock item simultaneously across separate DB sessions."""
    db_file = tmp_path / "concurrent_cashiers.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    # Seed shop, 2 cashiers, and 1 product with exact stock = 5
    with SessionMaker() as seed_db:
        owner = User(email="owner@conc.test", full_name="Shop Owner", password_hash="x")
        c1 = User(email="cashier1@conc.test", full_name="Cashier One", password_hash="x")
        c2 = User(email="cashier2@conc.test", full_name="Cashier Two", password_hash="x")
        seed_db.add_all([owner, c1, c2])
        seed_db.flush()

        biz = create_business_with_defaults(
            seed_db,
            owner=owner,
            name="Concurrent Duka",
            business_type="Minimart",
            location="Nairobi",
            currency="KES",
        )
        seed_db.add_all(
            [
                Membership(business_id=biz.id, user_id=c1.id, role="cashier"),
                Membership(business_id=biz.id, user_id=c2.id, role="cashier"),
            ]
        )
        seed_db.commit()

        prod = create_product(
            seed_db,
            business=biz,
            user_id=owner.id,
            payload=SimpleNamespace(
                name="Sugar 2kg",
                sku="SUG-2",
                barcode="",
                category="Staples",
                unit="pkt",
                purchase_cost_minor=20000,
                selling_price_minor=25000,
                quantity_on_hand=5,
                low_stock_threshold=2,
            ),
        )
        bid, prod_id, c1_id, c2_id = biz.id, prod["id"], c1.id, c2.id

    def cashier_sell(uid: str, qty: int):
        with SessionMaker() as s:
            b = s.get(Business, bid)
            try:
                tx = record_business_transaction(
                    s,
                    business=b,
                    user_id=uid,
                    user_role="cashier",
                    payload=SimpleNamespace(
                        tx_type="cash_sale",
                        amount_minor=qty * 25000,
                        tx_date=_utc_today(),
                        payment_method="cash",
                        account_id=None,
                        counter_account_id=None,
                        expense_category_id=None,
                        customer_id=None,
                        credit_sale_id=None,
                        supplier_id=None,
                        supplier_invoice_id=None,
                        product_id=prod_id,
                        quantity=qty,
                        unit_cost_minor=None,
                        due_date=None,
                        invoice_number=None,
                        mpesa_reference=None,
                        verification_status="confirmed",
                        description=f"Sale by {uid}",
                        reference=None,
                        source="web",
                        client_operation_id=None,
                    ),
                    commit=True,
                )
                return ("ok", tx.id)
            except Exception as exc:
                s.rollback()
                return ("err", str(exc))

    # Cashier 1 and Cashier 2 simultaneously try to sell 3 units each out of 5 available!
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(cashier_sell, c1_id, 3)
        f2 = pool.submit(cashier_sell, c2_id, 3)
        results = [f1.result(), f2.result()]

    ok_count = sum(1 for r in results if r[0] == "ok")
    err_count = sum(1 for r in results if r[0] == "err")
    # Strictly ONE sale of 3 units succeeds, the other MUST be rejected to prevent negative oversell!
    assert ok_count == 1
    assert err_count == 1

    with SessionMaker() as verify_db:
        p = verify_db.get(Product, prod_id)
        assert p.quantity_on_hand == 2
        balances = compute_account_balances(verify_db, bid)
        tot_dr = sum(b["debit_minor"] for b in balances)
        tot_cr = sum(b["credit_minor"] for b in balances)
        assert tot_dr == tot_cr
        inv_acc = next(b for b in balances if b["code"] == "1200")
        assert inv_acc["balance_minor"] == p.quantity_on_hand * p.purchase_cost_minor

    engine.dispose()


def test_concurrent_stock_purchases_and_sales_weighted_average_valuation(client, db_session):
    """Interleaves stock purchases at different costs with sales and reconciles Inventory GL 1200 & COGS 5000."""
    _, headers = register_and_login(client, "stock.avg@dukapilot.co.ke", "Stock Owner")
    bid = create_shop(client, headers, "Weighted Avg Shop")["id"]

    # Opening cash KES 50,000
    accts = client.get(f"/api/v1/businesses/{bid}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")
    assert client.post(
        f"/api/v1/businesses/{bid}/opening-balances",
        headers=headers,
        json={"balances": [{"account_id": cash_id, "amount_minor": 5000000}]},
    ).status_code == 201

    # Create product with 10 units @ KES 100 (cost = 10,000 minor each -> KES 1,000 total)
    prod = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={
            "name": "Cooking Oil 1L",
            "unit": "btl",
            "purchase_cost_minor": 10000,
            "selling_price_minor": 18000,
            "quantity_on_hand": 10,
            "low_stock_threshold": 3,
        },
    ).json()
    pid = prod["id"]

    # Purchase 10 more units @ KES 140 -> weighted avg = (10*100 + 10*140)/20 = KES 120 (12,000 minor)
    buy1 = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "stock_purchase",
            "amount_minor": 140000,
            "payment_method": "cash",
            "product_id": pid,
            "quantity": 10,
            "unit_cost_minor": 14000,
            "description": "Restock at higher cost",
        },
    )
    assert buy1.status_code == 201

    # Sell 5 units @ KES 180 -> COGS = 5 * KES 120 = KES 600; remaining 15 units @ KES 120 = KES 1,800
    sale1 = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 90000,
            "payment_method": "cash",
            "product_id": pid,
            "quantity": 5,
            "description": "Midday sale",
        },
    )
    assert sale1.status_code == 201

    # Purchase 5 more units @ KES 160 -> weighted avg = (15*120 + 5*160)/20 = (1800+800)/20 = KES 130 (13,000 minor)
    buy2 = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "stock_purchase",
            "amount_minor": 80000,
            "payment_method": "cash",
            "product_id": pid,
            "quantity": 5,
            "unit_cost_minor": 16000,
            "description": "Second restock",
        },
    )
    assert buy2.status_code == 201

    # Sell 4 units @ KES 180 -> COGS += 4 * KES 130 = KES 520; remaining 16 units @ KES 130 = KES 2,080
    sale2 = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 72000,
            "payment_method": "cash",
            "product_id": pid,
            "quantity": 4,
            "description": "Evening sale",
        },
    )
    assert sale2.status_code == 201

    prods = client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()
    p_now = next(p for p in prods if p["id"] == pid)
    assert p_now["quantity_on_hand"] == 16
    assert p_now["purchase_cost_minor"] == 13000
    assert p_now["stock_value_minor"] == 208000

    # Reconcile against Trial Balance & raw GL balances
    _assert_trial_balance_zero(client, headers, bid)
    balances = compute_account_balances(db_session, bid)
    inv_row = next(r for r in balances if r["code"] == "1200")
    cogs_row = next(r for r in balances if r["code"] == "5000")
    assert inv_row["balance_minor"] == 208000
    assert cogs_row["balance_minor"] == 60000 + 52000


def test_partial_customer_repayments_and_split_supplier_payments_across_days(client):
    """Verifies multi-day FIFO customer repayments and multi-day split supplier invoice settlements."""
    _, headers = register_and_login(client, "fifo.split@dukapilot.co.ke", "Split Owner")
    bid = create_shop(client, headers, "Split Settlement Shop")["id"]
    today = _utc_today()

    accts = client.get(f"/api/v1/businesses/{bid}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")
    mpesa_id = next(a["id"] for a in accts if a["code"] == "1010")
    bank_id = next(a["id"] for a in accts if a["code"] == "1020")

    # Seed cash so supplier payments are funded cleanly
    client.post(
        f"/api/v1/businesses/{bid}/opening-balances",
        headers=headers,
        json={
            "balances": [
                {"account_id": cash_id, "amount_minor": 1000000},
                {"account_id": mpesa_id, "amount_minor": 1000000},
                {"account_id": bank_id, "amount_minor": 1000000},
            ]
        },
    )

    # --- PART A: Customer credit + 3 partial repayments across different days ---
    cust = client.post(
        f"/api/v1/businesses/{bid}/customers",
        headers=headers,
        json={"name": "Juma Hardware", "phone": "+254711223344", "credit_limit_minor": 500000},
    ).json()
    cid = cust["id"]

    # Credit Sale #1 (KES 1,000) on Day -5; Credit Sale #2 (KES 1,500) on Day -4
    assert client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 100000, "tx_date": (today - timedelta(days=5)).isoformat(), "due_date": (today + timedelta(days=5)).isoformat(), "description": "Order 1"},
    ).status_code == 201
    assert client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 150000, "tx_date": (today - timedelta(days=4)).isoformat(), "due_date": (today + timedelta(days=10)).isoformat(), "description": "Order 2"},
    ).status_code == 201

    # Partial Repayment 1 (Day -3): KES 600 Cash -> Sale #1 becomes partial (600/1000)
    assert client.post(
        f"/api/v1/businesses/{bid}/customer-payments",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 60000, "payment_method": "cash", "account_id": cash_id, "payment_date": (today - timedelta(days=3)).isoformat()},
    ).status_code == 201

    stmt_mid = client.get(f"/api/v1/businesses/{bid}/customers/{cid}/statement", headers=headers).json()
    assert stmt_mid["customer"]["outstanding_balance_minor"] == 190000

    # Partial Repayment 2 (Day -2): KES 700 M-Pesa -> settles remaining KES 400 on Sale #1 + KES 300 on Sale #2!
    assert client.post(
        f"/api/v1/businesses/{bid}/customer-payments",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 70000, "payment_method": "mpesa", "account_id": mpesa_id, "payment_date": (today - timedelta(days=2)).isoformat()},
    ).status_code == 201

    stmt_mid2 = client.get(f"/api/v1/businesses/{bid}/customers/{cid}/statement", headers=headers).json()
    assert stmt_mid2["customer"]["outstanding_balance_minor"] == 120000
    statuses = [s["status"] for s in stmt_mid2["open_credit_sales"]]
    assert "paid" in statuses and "partial" in statuses

    # Final Repayment 3 (Today): KES 1,200 -> clears balance to exactly 0!
    assert client.post(
        f"/api/v1/businesses/{bid}/customer-payments",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 120000, "payment_method": "cash", "account_id": cash_id, "payment_date": today.isoformat()},
    ).status_code == 201

    stmt_final = client.get(f"/api/v1/businesses/{bid}/customers/{cid}/statement", headers=headers).json()
    assert stmt_final["customer"]["outstanding_balance_minor"] == 0
    assert all(s["status"] == "paid" for s in stmt_final["open_credit_sales"])

    # --- PART B: Supplier invoices + 3 split payments across multiple days ---
    sup = client.post(
        f"/api/v1/businesses/{bid}/suppliers",
        headers=headers,
        json={"name": "Unga Millers Ltd", "phone": "+254722000111"},
    ).json()
    sid = sup["id"]

    assert client.post(
        f"/api/v1/businesses/{bid}/supplier-invoices",
        headers=headers,
        json={"supplier_id": sid, "invoice_number": "INV-UM-01", "amount_minor": 200000, "tx_date": (today - timedelta(days=6)).isoformat(), "due_date": (today + timedelta(days=2)).isoformat()},
    ).status_code == 201
    assert client.post(
        f"/api/v1/businesses/{bid}/supplier-invoices",
        headers=headers,
        json={"supplier_id": sid, "invoice_number": "INV-UM-02", "amount_minor": 300000, "tx_date": (today - timedelta(days=4)).isoformat(), "due_date": (today + timedelta(days=12)).isoformat()},
    ).status_code == 201

    # Split Payment 1 (Day -3): KES 1,200 Cash
    assert client.post(
        f"/api/v1/businesses/{bid}/supplier-payments",
        headers=headers,
        json={"supplier_id": sid, "amount_minor": 120000, "payment_method": "cash", "account_id": cash_id, "payment_date": (today - timedelta(days=3)).isoformat()},
    ).status_code == 201
    # Split Payment 2 (Day -1): KES 1,800 M-Pesa -> clears INV-UM-01 (800) + KES 1,000 onto INV-UM-02
    assert client.post(
        f"/api/v1/businesses/{bid}/supplier-payments",
        headers=headers,
        json={"supplier_id": sid, "amount_minor": 180000, "payment_method": "mpesa", "account_id": mpesa_id, "payment_date": (today - timedelta(days=1)).isoformat()},
    ).status_code == 201

    sup_mid = client.get(f"/api/v1/businesses/{bid}/suppliers/{sid}/statement", headers=headers).json()
    assert sup_mid["supplier"]["outstanding_payable_minor"] == 200000

    # Split Payment 3 (Today): KES 2,000 Bank -> settles INV-UM-02 completely!
    assert client.post(
        f"/api/v1/businesses/{bid}/supplier-payments",
        headers=headers,
        json={"supplier_id": sid, "amount_minor": 200000, "payment_method": "bank", "account_id": bank_id, "payment_date": today.isoformat()},
    ).status_code == 201

    sup_final = client.get(f"/api/v1/businesses/{bid}/suppliers/{sid}/statement", headers=headers).json()
    assert sup_final["supplier"]["outstanding_payable_minor"] == 0
    assert all(i["status"] == "paid" for i in sup_final["invoices"])

    _assert_trial_balance_zero(client, headers, bid)


def test_reversal_after_reporting_period_closed_preserves_closed_statement(client):
    """Proves reversing an entry from a closed historical period preserves closed statements and posts mirror in current open period."""
    _, headers = register_and_login(client, "period.rev@dukapilot.co.ke", "Period Owner")
    bid = create_shop(client, headers, "Closed Period Shop")["id"]

    today = _utc_today()
    first_of_this_month = today.replace(day=1)
    prev_month_end = first_of_this_month - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    prev_sale_date = prev_month_end - timedelta(days=2) if prev_month_end.day > 3 else prev_month_start

    # 1. Record a KES 5,000 cash sale in the PREVIOUS UTC month
    sale = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 500000,
            "tx_date": prev_sale_date.isoformat(),
            "payment_method": "cash",
            "description": "Prior month sale",
        },
    )
    assert sale.status_code == 201
    tx_id = sale.json()["id"]

    # 2. Close the previous month's accounting period
    close_prev = client.post(
        f"/api/v1/businesses/{bid}/periods",
        headers=headers,
        json={
            "name": f"Closed {prev_month_start.strftime('%b %Y')}",
            "start_date": prev_month_start.isoformat(),
            "end_date": prev_month_end.isoformat(),
        },
    )
    assert close_prev.status_code == 201
    prev_period_id = close_prev.json()["id"]
    assert client.post(f"/api/v1/businesses/{bid}/periods/{prev_period_id}/close", headers=headers).status_code == 200

    # Verify posting a NEW backdated sale into the closed period is blocked (422)
    blocked_backdate = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 100000,
            "tx_date": prev_sale_date.isoformat(),
            "payment_method": "cash",
            "description": "Blocked backdated sale",
        },
    )
    assert blocked_backdate.status_code == 422

    # 3. Reverse the prior-month sale while today's period is open -> mirror posts on TODAY (open period)
    rev = client.post(
        f"/api/v1/businesses/{bid}/transactions/{tx_id}/reverse",
        headers=headers,
        json={"reason": "Customer returned goods after month-end close"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "reversed"

    # Closed-period Income Statement MUST remain untouched (still KES 5,000)!
    closed_is = client.get(
        f"/api/v1/businesses/{bid}/reports/live/income_statement?period_start={prev_month_start.isoformat()}&period_end={prev_month_end.isoformat()}",
        headers=headers,
    ).json()
    assert closed_is["summary"]["revenue_minor"] == 500000

    # Cumulative Income Statement spanning both periods nets to exactly KES 0!
    cum_is = client.get(
        f"/api/v1/businesses/{bid}/reports/live/income_statement?period_start={prev_month_start.isoformat()}&period_end={today.isoformat()}",
        headers=headers,
    ).json()
    assert cum_is["summary"]["revenue_minor"] == 0
    _assert_trial_balance_zero(client, headers, bid)

    # 4. Now record a sale today, close TODAY's period too, and verify reversing fails with 422!
    sale_today = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={"tx_type": "cash_sale", "amount_minor": 200000, "tx_date": today.isoformat(), "payment_method": "cash", "description": "Today sale"},
    ).json()
    cur_period = client.post(
        f"/api/v1/businesses/{bid}/periods",
        headers=headers,
        json={"name": "Current Month", "start_date": first_of_this_month.isoformat(), "end_date": today.isoformat()},
    ).json()
    assert client.post(f"/api/v1/businesses/{bid}/periods/{cur_period['id']}/close", headers=headers).status_code == 200

    blocked_rev = client.post(
        f"/api/v1/businesses/{bid}/transactions/{sale_today['id']}/reverse",
        headers=headers,
        json={"reason": "Attempted reversal in closed current period"},
    )
    assert blocked_rev.status_code == 422


def test_offline_transactions_replayed_multiple_times_never_duplicate(client):
    """Replays identical offline client_operation_id both inside one batch and across multiple sequential retries."""
    _, headers = register_and_login(client, "offline.replay@dukapilot.co.ke", "Offline Owner")
    bid = create_shop(client, headers, "Offline Replay Shop")["id"]

    prod = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Bread 400g", "unit": "loaf", "purchase_cost_minor": 5000, "selling_price_minor": 6500, "quantity_on_hand": 20, "low_stock_threshold": 5},
    ).json()

    op = {
        "client_operation_id": "offline-op-bread-001",
        "operation_type": "transaction",
        "payload": {
            "tx_type": "cash_sale",
            "amount_minor": 13000,
            "payment_method": "cash",
            "product_id": prod["id"],
            "quantity": 2,
            "description": "Offline counter sale",
        },
    }

    # First sync batch contains the SAME operation twice!
    res1 = client.post(f"/api/v1/businesses/{bid}/sync", headers=headers, json={"operations": [op, op]})
    assert res1.status_code == 200
    assert res1.json()["confirmed_count"] == 1
    assert res1.json()["duplicate_count"] == 1

    # Replay two more times sequentially (simulating flaky mobile retries)
    for _ in range(2):
        res_retry = client.post(f"/api/v1/businesses/{bid}/sync", headers=headers, json={"operations": [op]})
        assert res_retry.status_code == 200
        assert res_retry.json()["confirmed_count"] == 0
        assert res_retry.json()["duplicate_count"] == 1

    # Stock MUST be deducted strictly ONCE (20 - 2 = 18) and Cash strictly KES 130!
    p_after = client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()[0]
    assert p_after["quantity_on_hand"] == 18
    txs = client.get(f"/api/v1/businesses/{bid}/transactions", headers=headers).json()["items"]
    assert len(txs) == 1
    _assert_trial_balance_zero(client, headers, bid)


def test_inventory_valuation_after_returns_and_damaged_stock(client, db_session):
    """Verifies exact quantity, valuation, and Inventory Asset GL 1200 after sale, return_in, damaged, and return_out."""
    _, headers = register_and_login(client, "returns.dmg@dukapilot.co.ke", "Returns Owner")
    bid = create_shop(client, headers, "Returns & Damage Shop")["id"]

    prod = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Milk 500ml", "unit": "pkt", "purchase_cost_minor": 20000, "selling_price_minor": 26000, "quantity_on_hand": 10, "low_stock_threshold": 2},
    ).json()
    pid = prod["id"]

    # Sell 3 -> qty 7
    assert client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={"tx_type": "cash_sale", "amount_minor": 78000, "payment_method": "cash", "product_id": pid, "quantity": 3, "description": "Sold 3"},
    ).status_code == 201
    # Customer return_in (+1) -> qty 8
    assert client.post(
        f"/api/v1/businesses/{bid}/stock-movements",
        headers=headers,
        json={"product_id": pid, "movement_type": "return_in", "quantity": 1, "notes": "Unopened customer return"},
    ).status_code == 201
    # Damaged (-2) -> qty 6
    assert client.post(
        f"/api/v1/businesses/{bid}/stock-movements",
        headers=headers,
        json={"product_id": pid, "movement_type": "damaged", "quantity": 2, "notes": "Expired packets"},
    ).status_code == 201
    # Return to supplier return_out (-1) -> qty 5
    assert client.post(
        f"/api/v1/businesses/{bid}/stock-movements",
        headers=headers,
        json={"product_id": pid, "movement_type": "return_out", "quantity": 1, "notes": "Returned faulty carton to supplier"},
    ).status_code == 201

    p_now = client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()[0]
    assert p_now["quantity_on_hand"] == 5
    assert p_now["stock_value_minor"] == 100000  # 5 * KES 200

    # Inventory Asset GL 1200 MUST match subledger stock valuation exactly!
    _assert_trial_balance_zero(client, headers, bid)
    balances = compute_account_balances(db_session, bid)
    inv_row = next(r for r in balances if r["code"] == "1200")
    assert inv_row["balance_minor"] == 100000


def test_cash_reconciliation_while_offline_transactions_pending_sync(client):
    """Confirms expected cash strictly reflects confirmed ledger until offline transactions sync, then reconciles to 0 variance."""
    _, headers = register_and_login(client, "recon.offline@dukapilot.co.ke", "Recon Owner")
    bid = create_shop(client, headers, "Recon Offline Shop")["id"]

    accts = client.get(f"/api/v1/businesses/{bid}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")

    # Opening cash KES 10,000 + confirmed cash sale KES 2,000 = KES 12,000 confirmed in ledger
    client.post(f"/api/v1/businesses/{bid}/opening-balances", headers=headers, json={"balances": [{"account_id": cash_id, "amount_minor": 1000000}]})
    client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={"tx_type": "cash_sale", "amount_minor": 200000, "payment_method": "cash", "description": "Online sale"},
    )

    # Physical till holds KES 13,500 because a KES 1,500 offline sale is STILL pending sync on a cashier's phone!
    rec1 = client.post(
        f"/api/v1/businesses/{bid}/reconciliations",
        headers=headers,
        json={"account_id": cash_id, "counted_balance_minor": 1350000, "notes": "1 offline sale awaiting sync"},
    ).json()
    assert rec1["expected_balance_minor"] == 1200000
    assert rec1["variance_minor"] == 150000
    assert rec1["is_matched"] is False
    # Complete without adjustment while waiting for offline sync
    assert client.post(
        f"/api/v1/businesses/{bid}/reconciliations/{rec1['id']}/complete",
        headers=headers,
        json={"post_adjustment": False, "notes": "Pending cashier offline sync"},
    ).status_code == 200

    # Cashier reconnects & syncs the KES 1,500 offline cash sale!
    sync_res = client.post(
        f"/api/v1/businesses/{bid}/sync",
        headers=headers,
        json={
            "operations": [
                {
                    "client_operation_id": "offline-till-1500",
                    "operation_type": "transaction",
                    "payload": {"tx_type": "cash_sale", "amount_minor": 150000, "payment_method": "cash", "description": "Delayed offline sale"},
                }
            ]
        },
    )
    assert sync_res.status_code == 200
    assert sync_res.json()["confirmed_count"] == 1

    # Re-reconcile cash count of KES 13,500 -> exact KES 0 variance!
    rec2 = client.post(
        f"/api/v1/businesses/{bid}/reconciliations",
        headers=headers,
        json={"account_id": cash_id, "counted_balance_minor": 1350000, "notes": "Post-sync check"},
    ).json()
    assert rec2["expected_balance_minor"] == 1350000
    assert rec2["variance_minor"] == 0
    assert rec2["is_matched"] is True
    _assert_trial_balance_zero(client, headers, bid)


def test_working_capital_itemized_obligations_and_disputed_overdue_exclusion(client, db_session):
    """Proves AWC separates non-overdue, overdue (0%), and disputed (0%) receivables and itemizes exact due supplier bills."""
    _, headers = register_and_login(client, "awc.detail@dukapilot.co.ke", "AWC Owner")
    bid = create_shop(client, headers, "Transparent AWC Shop")["id"]
    today = _utc_today()

    accts = client.get(f"/api/v1/businesses/{bid}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")
    client.post(f"/api/v1/businesses/{bid}/opening-balances", headers=headers, json={"balances": [{"account_id": cash_id, "amount_minor": 2000000}]})

    cust = client.post(f"/api/v1/businesses/{bid}/customers", headers=headers, json={"name": "Wanjiku Store", "phone": "+254700111222"}).json()
    cid = cust["id"]

    # 1. Current (non-overdue) credit: KES 10,000 -> 70% eligible = KES 7,000
    client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 1000000, "due_date": (today + timedelta(days=10)).isoformat(), "description": "Current credit"},
    )
    # 2. Overdue credit: KES 4,000 -> 0% eligible
    client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 400000, "due_date": (today - timedelta(days=5)).isoformat(), "description": "Overdue credit"},
    )
    # 3. Disputed credit (even if due in future!): KES 3,000 -> 0% eligible
    client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={"customer_id": cid, "amount_minor": 300000, "due_date": (today + timedelta(days=8)).isoformat(), "description": "Disputed credit"},
    )
    stmt = client.get(f"/api/v1/businesses/{bid}/customers/{cid}/statement", headers=headers).json()
    disp_sale_id = next(s["id"] for s in stmt["open_credit_sales"] if s["total_minor"] == 300000)
    assert client.patch(
        f"/api/v1/businesses/{bid}/credit-sales/{disp_sale_id}/dispute",
        headers=headers,
        json={"dispute_note": "Customer disputes damaged carton", "status": "disputed"},
    ).status_code == 200

    # Supplier bills: 1 overdue (KES 2,000), 1 due in 4 days (KES 3,000), 1 due in 30 days (KES 6,000 - outside 14d window)
    sup = client.post(f"/api/v1/businesses/{bid}/suppliers", headers=headers, json={"name": "Kapa Distributors", "phone": "+254733000999"}).json()
    sid = sup["id"]
    client.post(f"/api/v1/businesses/{bid}/supplier-invoices", headers=headers, json={"supplier_id": sid, "invoice_number": "KAPA-OVERDUE", "amount_minor": 200000, "due_date": (today - timedelta(days=2)).isoformat()})
    client.post(f"/api/v1/businesses/{bid}/supplier-invoices", headers=headers, json={"supplier_id": sid, "invoice_number": "KAPA-SOON", "amount_minor": 300000, "due_date": (today + timedelta(days=4)).isoformat()})
    client.post(f"/api/v1/businesses/{bid}/supplier-invoices", headers=headers, json={"supplier_id": sid, "invoice_number": "KAPA-LATER", "amount_minor": 600000, "due_date": (today + timedelta(days=30)).isoformat()})

    wc = compute_working_capital(db_session, db_session.get(Business, bid))
    assert wc["available_cash_minor"] == 2000000
    assert wc["current_receivables_minor"] == 1000000
    assert wc["overdue_only_receivables_minor"] == 400000
    assert wc["disputed_receivables_minor"] == 300000
    assert wc["eligible_receivables_minor"] == (1000000 * wc["policy"]["receivable_eligibility_pct"]) // 100
    assert wc["eligible_receivables_minor"] == 500000  # Conservative default 50% of non-overdue 10,000 ONLY!
    assert wc["immediate_obligations_minor"] == 500000  # 2,000 + 3,000
    assert wc["later_obligations_minor"] == 600000
    assert wc["later_obligations_count"] == 1
    assert len(wc["included_obligations"]) == 2
    assert wc["included_obligations"][0]["invoice_number"] == "KAPA-OVERDUE"
    assert wc["included_obligations"][0]["is_overdue"] is True
    assert wc["included_obligations"][0]["supplier_name"] == "Kapa Distributors"
    assert wc["included_obligations"][1]["invoice_number"] == "KAPA-SOON"
    assert wc["included_obligations"][1]["is_overdue"] is False
    assert "not extra cash" in wc["not_physical_cash_notice"].lower()
