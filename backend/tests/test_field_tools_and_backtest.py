from datetime import datetime, timedelta, timezone

from app.models.entities import Business, OutboxEvent
from app.services.ml_forecasting_service import trigger_cash_gap_warning_if_needed
from tests.conftest import create_shop, register_and_login


def test_quick_sell_pos_basket_atomic_checkout_and_rollback(client):
    """Verifies multi-item POS checkout, proportional discount, idempotency, and atomic rollback on stock shortfall."""
    _, headers = register_and_login(client, "pos.owner@dukapilot.co.ke", "POS Owner")
    bid = create_shop(client, headers, "POS Fast Mart")["id"]

    p1 = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Bread 400g", "barcode": "616110001", "unit": "loaf", "purchase_cost_minor": 5000, "selling_price_minor": 6500, "quantity_on_hand": 10, "low_stock_threshold": 3},
    ).json()
    p2 = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Milk 500ml", "barcode": "616110002", "unit": "pkt", "purchase_cost_minor": 5500, "selling_price_minor": 7000, "quantity_on_hand": 2, "low_stock_threshold": 3},
    ).json()

    # 1. Basket where item #2 exceeds stock -> MUST fail 422 AND roll back item #1 stock completely!
    bad = client.post(
        f"/api/v1/businesses/{bid}/pos/checkout",
        headers=headers,
        json={
            "items": [
                {"product_id": p1["id"], "quantity": 2, "unit_price_minor": 6500},
                {"product_id": p2["id"], "quantity": 5, "unit_price_minor": 7000},
            ],
            "payment_method": "cash",
        },
    )
    assert bad.status_code == 422
    prods_after_fail = {p["id"]: p for p in client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()}
    assert prods_after_fail[p1["id"]]["quantity_on_hand"] == 10
    assert prods_after_fail[p2["id"]]["quantity_on_hand"] == 2

    # 2. Valid multi-item M-Pesa basket with KES 5 discount + Idempotency-Key
    payload = {
        "items": [
            {"product_id": p1["id"], "quantity": 2, "unit_price_minor": 6500},  # 13,000
            {"product_id": p2["id"], "quantity": 1, "unit_price_minor": 7000},  # 7,000
        ],
        "payment_method": "mpesa",
        "mpesa_reference": "SJRPOS0001",
        "discount_minor": 500,
    }
    ok1 = client.post(
        f"/api/v1/businesses/{bid}/pos/checkout",
        headers={**headers, "Idempotency-Key": "pos-key-01"},
        json=payload,
    )
    assert ok1.status_code == 201
    data = ok1.json()
    assert data["subtotal_minor"] == 20000
    assert data["discount_minor"] == 500
    assert data["total_minor"] == 19500
    assert "Receipt" in data["receipt_text"]
    assert data["whatsapp_receipt_url"].startswith("https://wa.me/")

    # Duplicate retry with same Idempotency-Key does NOT double-deduct stock!
    ok2 = client.post(
        f"/api/v1/businesses/{bid}/pos/checkout",
        headers={**headers, "Idempotency-Key": "pos-key-01"},
        json=payload,
    )
    assert ok2.status_code == 201
    assert ok2.json()["basket_reference"] == data["basket_reference"]

    prods_ok = {p["id"]: p for p in client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()}
    assert prods_ok[p1["id"]]["quantity_on_hand"] == 8
    assert prods_ok[p2["id"]]["quantity_on_hand"] == 1
    tb = client.get(f"/api/v1/businesses/{bid}/reports/live/trial_balance", headers=headers).json()["summary"]
    assert tb["is_balanced"] is True


def test_mpesa_sms_parser_and_statement_csv_onboarding_import(client):
    """Tests Kenyan M-Pesa SMS parsing with customer/supplier auto-matching and M-Pesa statement CSV import."""
    _, headers = register_and_login(client, "sms.owner@dukapilot.co.ke", "SMS Owner")
    bid = create_shop(client, headers, "SMS Parse Shop")["id"]
    today = datetime.now(timezone.utc).date()

    cust = client.post(f"/api/v1/businesses/{bid}/customers", headers=headers, json={"name": "John Kamau", "phone": "+254712345678"}).json()
    client.post(f"/api/v1/businesses/{bid}/credit-sales", headers=headers, json={"customer_id": cust["id"], "amount_minor": 300000, "due_date": (today + timedelta(days=5)).isoformat()})
    sup = client.post(f"/api/v1/businesses/{bid}/suppliers", headers=headers, json={"name": "Unga Millers", "phone": "+254722111222"}).json()

    # 1. Customer inflow SMS auto-matches customer with open balance -> customer_payment!
    p_in = client.post(
        f"/api/v1/businesses/{bid}/mpesa/parse-sms",
        headers=headers,
        json={"sms_text": "SJR8K9M2LP Confirmed. You have received Ksh2,450.00 from JOHN KAMAU 0712345678 on 14/12/26 at 2:15 PM New M-PESA balance is Ksh18,200.00."},
    )
    assert p_in.status_code == 200
    d_in = p_in.json()
    assert d_in["mpesa_receipt"] == "SJR8K9M2LP"
    assert d_in["amount_minor"] == 245000
    assert d_in["matched_customer_id"] == cust["id"]
    assert d_in["suggested_tx_type"] == "customer_payment"

    # 2. Outflow paid to known supplier -> supplier_payment!
    p_out = client.post(
        f"/api/v1/businesses/{bid}/mpesa/parse-sms",
        headers=headers,
        json={"sms_text": "SJR9X2B4KQ Confirmed. Ksh12,000.00 paid to UNGA MILLERS on 15/12/26 at 9:10 AM. New M-PESA balance is Ksh6,200.00."},
    )
    assert p_out.status_code == 200
    assert p_out.json()["matched_supplier_id"] == sup["id"]
    assert p_out.json()["suggested_tx_type"] == "supplier_payment"
    assert p_out.json()["amount_minor"] == 1200000

    # 3. M-Pesa statement CSV preview & commit + duplicate skip on re-import
    csv_body = (
        "Receipt No.,Completion Time,Details,Paid In,Withdrawn,Balance\n"
        f"SJRCSV0001,{today.isoformat()} 10:15:00,Customer Till Payment,1500.00,,1500.00\n"
        f"SJRCSV0002,{today.isoformat()} 11:30:00,PayBill Electricity Bill,,450.00,1050.00\n"
    )
    prev = client.post(f"/api/v1/businesses/{bid}/mpesa/statement/preview", headers=headers, json={"csv_content": csv_body})
    assert prev.status_code == 200
    assert prev.json()["new_rows"] == 2
    assert prev.json()["new_inflow_minor"] == 150000
    assert prev.json()["new_outflow_minor"] == 45000

    c1 = client.post(f"/api/v1/businesses/{bid}/mpesa/statement/commit", headers=headers, json={"csv_content": csv_body})
    assert c1.status_code == 201
    assert c1.json()["imported_count"] == 2

    # Second import of same CSV skips both receipts cleanly
    c2 = client.post(f"/api/v1/businesses/{bid}/mpesa/statement/commit", headers=headers, json={"csv_content": csv_body})
    assert c2.status_code == 201
    assert c2.json()["imported_count"] == 0
    assert c2.json()["skipped_duplicates"] == 2


def test_whatsapp_reminders_supplier_orders_price_alerts_daily_close_tax_rollup_backtest_and_benchmarks(client, db_session):
    """End-to-end verification of WhatsApp reminders, ML supplier orders, price-hike alerts, daily close, goals, accountability, multi-branch rollup, Kenya TOT/eTIMS, back-test, cash-gap warning & opt-in benchmarks."""
    _, headers = register_and_login(client, "full.suite@dukapilot.co.ke", "Multi Branch Owner")
    bid1 = create_shop(client, headers, "Branch One Kilimani")["id"]
    bid2 = create_shop(client, headers, "Branch Two Westlands")["id"]
    today = datetime.now(timezone.utc).date()

    # Configure goals & KRA PIN on Branch 1
    assert client.patch(
        f"/api/v1/businesses/{bid1}",
        headers=headers,
        json={"weekly_sales_goal_minor": 1000000, "weekly_profit_goal_minor": 300000, "kra_pin": "A001234567Z", "phone": "+254712000111"},
    ).status_code == 200

    accts = client.get(f"/api/v1/businesses/{bid1}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")
    client.post(f"/api/v1/businesses/{bid1}/opening-balances", headers=headers, json={"balances": [{"account_id": cash_id, "amount_minor": 2000000}]})

    # Seed suppliers & price hike (>10% jump between Supplier A and Supplier B!)
    sup_cheap = client.post(f"/api/v1/businesses/{bid1}/suppliers", headers=headers, json={"name": "Cheap Wholesalers", "phone": "+254720000001"}).json()
    sup_pricy = client.post(f"/api/v1/businesses/{bid1}/suppliers", headers=headers, json={"name": "Pricy Distributors", "phone": "+254720000002"}).json()
    prod = client.post(
        f"/api/v1/businesses/{bid1}/products",
        headers=headers,
        json={"name": "Cooking Oil 1L", "unit": "btl", "purchase_cost_minor": 20000, "selling_price_minor": 28000, "quantity_on_hand": 10, "low_stock_threshold": 5},
    ).json()

    # Buy at KES 200 from Cheap Wholesalers, then later at KES 240 (+20%) from Pricy Distributors!
    client.post(
        f"/api/v1/businesses/{bid1}/stock-movements",
        headers=headers,
        json={"product_id": prod["id"], "movement_type": "purchase", "quantity": 5, "unit_cost_minor": 20000, "supplier_id": sup_cheap["id"], "movement_date": (today - timedelta(days=10)).isoformat()},
    )
    client.post(
        f"/api/v1/businesses/{bid1}/stock-movements",
        headers=headers,
        json={"product_id": prod["id"], "movement_type": "purchase", "quantity": 5, "unit_cost_minor": 24000, "supplier_id": sup_pricy["id"], "movement_date": (today - timedelta(days=2)).isoformat()},
    )

    # Seed 8 days of sales & expenses so walk-forward backtest has enough days AND fast sales push stock low
    for offset in range(7, -1, -1):
        d = (today - timedelta(days=offset)).isoformat()
        client.post(
            f"/api/v1/businesses/{bid1}/transactions",
            headers=headers,
            json={"tx_type": "cash_sale", "amount_minor": 56000, "tx_date": d, "payment_method": "cash", "product_id": prod["id"], "quantity": 2, "description": "Oil sales"},
        )
        client.post(
            f"/api/v1/businesses/{bid1}/transactions",
            headers=headers,
            json={"tx_type": "expense", "amount_minor": 15000, "tx_date": d, "payment_method": "cash", "description": "Daily opex"},
        )

    # Customer credit + WhatsApp reminder (EN & SW)
    cust = client.post(f"/api/v1/businesses/{bid1}/customers", headers=headers, json={"name": "Faith Mutua", "phone": "0711999888"}).json()
    client.post(f"/api/v1/businesses/{bid1}/credit-sales", headers=headers, json={"customer_id": cust["id"], "amount_minor": 250000, "due_date": (today - timedelta(days=3)).isoformat()})
    wa_en = client.get(f"/api/v1/businesses/{bid1}/customers/{cust['id']}/whatsapp-reminder?language=en", headers=headers)
    wa_sw = client.get(f"/api/v1/businesses/{bid1}/customers/{cust['id']}/whatsapp-reminder?language=sw", headers=headers)
    assert wa_en.status_code == 200 and wa_en.json()["whatsapp_url"].startswith("https://wa.me/254711999888")
    assert wa_sw.status_code == 200 and "Habari Faith Mutua" in wa_sw.json()["message"]

    # Smart Supplier Suggested Orders + Price-Hike Alert (picks Cheap Wholesalers!)
    sug = client.get(f"/api/v1/businesses/{bid1}/suppliers/suggested-orders", headers=headers).json()
    assert len(sug["orders"]) >= 1
    assert sug["orders"][0]["supplier_name"] == "Cheap Wholesalers"
    assert sug["orders"][0]["whatsapp_url"].startswith("https://wa.me/254720000001")
    assert len(sug["price_alerts"]) == 1
    assert sug["price_alerts"][0]["pct_increase"] >= 15.0

    # Guided Daily Close + Send Summary to SMS outbox
    dc = client.get(f"/api/v1/businesses/{bid1}/daily-close?language=en", headers=headers).json()
    assert dc["whatsapp_summary_url"].startswith("https://wa.me/254712000111")
    assert len(dc["tomorrow_priorities"]) >= 1
    send_dc = client.post(
        f"/api/v1/businesses/{bid1}/daily-close/send-summary",
        headers=headers,
        json={"channel": "sms", "recipient_phone": "+254712000111", "language": "sw"},
    )
    assert send_dc.status_code == 200 and send_dc.json()["status"] == "queued"

    # Weekly Goals & Streak
    goals = client.get(f"/api/v1/businesses/{bid1}/goals", headers=headers).json()
    assert goals["recorded_today"] is True
    assert goals["current_streak_days"] >= 8
    assert goals["weekly_sales_goal_minor"] == 1000000

    # Staff Accountability & Multi-Branch Rollup (both Branch 1 & Branch 2!)
    acc = client.get(f"/api/v1/businesses/{bid1}/team/accountability?days=30", headers=headers).json()
    assert len(acc["members"]) == 1 and acc["members"][0]["sales_count"] >= 8
    rollup = client.get("/api/v1/businesses/rollup", headers=headers).json()
    assert rollup["branch_count"] == 2
    assert "KES" in rollup["totals_by_currency"]

    # Kenya KRA 3% Turnover Tax & eTIMS CSV export
    tax = client.get(f"/api/v1/businesses/{bid1}/tax/kenya-summary", headers=headers).json()
    assert tax["kra_pin"] == "A001234567Z"
    assert tax["tot_rate_pct"] == 3.0
    assert tax["estimated_tot_minor"] == int(round(tax["gross_taxable_turnover_minor"] * 0.03))
    etims = client.get(f"/api/v1/businesses/{bid1}/tax/etims-export", headers=headers)
    assert etims.status_code == 200 and "Seller KRA PIN" in etims.text and "A001234567Z" in etims.text

    # Forecast Walk-Forward Backtest (honest insufficient_history on empty Branch 2, real metrics on Branch 1!)
    bt_empty = client.get(f"/api/v1/businesses/{bid2}/intelligence/backtest", headers=headers).json()
    assert bt_empty["status"] == "insufficient_history"
    bt_ok = client.get(f"/api/v1/businesses/{bid1}/intelligence/backtest", headers=headers).json()
    assert bt_ok["status"] == "ok" and bt_ok["evaluated_days"] >= 2
    assert bt_ok["mae_minor"] >= 0 and 0 <= bt_ok["direction_accuracy_pct"] <= 100

    # Anonymous Peer Benchmarks strictly opt-in!
    bm_off = client.get(f"/api/v1/businesses/{bid1}/intelligence/benchmarks", headers=headers).json()
    assert bm_off["opted_in"] is False
    assert client.patch(f"/api/v1/businesses/{bid1}", headers=headers, json={"benchmark_opt_in": True}).status_code == 200
    bm_on = client.get(f"/api/v1/businesses/{bid1}/intelligence/benchmarks", headers=headers).json()
    assert bm_on["opted_in"] is True and len(bm_on["metrics"]) == 4

    # Cash-gap early warning SMS outbox trigger when big supplier bill due in 2 days!
    client.post(
        f"/api/v1/businesses/{bid1}/supplier-invoices",
        headers=headers,
        json={"supplier_id": sup_pricy["id"], "invoice_number": "BIG-GAP-01", "amount_minor": 3000000, "due_date": (today + timedelta(days=2)).isoformat()},
    )
    warn = trigger_cash_gap_warning_if_needed(db_session, db_session.get(Business, bid1))
    assert warn["triggered"] is True
    assert db_session.query(OutboxEvent).filter_by(business_id=bid1, event_type="notification.sms").count() >= 1
