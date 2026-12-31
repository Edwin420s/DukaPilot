from datetime import date, timedelta

from tests.conftest import create_shop, register_and_login


def test_all_essential_financial_accounting_rules(client):
    """Verifies every critical accounting rule & equation against a real database."""
    _, headers = register_and_login(client, "accounting@dukapilot.co.ke")
    biz = create_shop(client, headers, "Mombasa Corner Minimart")
    bid = biz["id"]

    accts = {a["code"]: a["id"] for a in client.get(f"/api/v1/businesses/{bid}/accounts", headers=headers).json()}
    cash_id = accts["1000"]
    mpesa_id = accts["1010"]

    # 1. Opening balances: KES 10,000 cash
    ob = client.post(
        f"/api/v1/businesses/{bid}/opening-balances",
        headers=headers,
        json={"balances": [{"account_id": cash_id, "amount_minor": 1000000}]},
    )
    assert ob.status_code == 201

    # 2. Add Product: 10 units @ KES 100 cost, KES 150 sell
    p = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={
            "name": "Unga 2kg",
            "sku": "UNG-1",
            "unit": "pkt",
            "purchase_cost_minor": 10000,
            "selling_price_minor": 15000,
            "quantity_on_hand": 10,
            "low_stock_threshold": 3,
        },
    )
    assert p.status_code == 201
    prod_id = p.json()["id"]

    # 3. Stock purchase of 10 more units @ KES 120 on credit -> weighted avg cost = (10*100 + 10*120)/20 = KES 110 (11000)
    sup = client.post(f"/api/v1/businesses/{bid}/suppliers", headers=headers, json={"name": "Nairobi Millers"}).json()
    inv = client.post(
        f"/api/v1/businesses/{bid}/supplier-invoices",
        headers=headers,
        json={
            "supplier_id": sup["id"],
            "amount_minor": 120000,  # 10 * 12000
            "due_date": str(date.today() + timedelta(days=5)),
            "invoice_number": "NM-001",
            "product_id": prod_id,
            "quantity": 10,
        },
    )
    assert inv.status_code == 201
    prods = client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()
    assert prods[0]["quantity_on_hand"] == 20
    assert prods[0]["purchase_cost_minor"] == 11000  # Weighted-average cost exact!

    # 4. Supplier partial payment of KES 500 -> AP drops from 1,200 to 700
    sp = client.post(
        f"/api/v1/businesses/{bid}/supplier-payments",
        headers=headers,
        json={
            "supplier_id": sup["id"],
            "amount_minor": 50000,
            "account_id": cash_id,
            "payment_method": "cash",
        },
    )
    assert sp.status_code == 201
    sups = client.get(f"/api/v1/businesses/{bid}/suppliers", headers=headers).json()
    assert sups[0]["outstanding_payable_minor"] == 70000

    # 5. Cash sale of 5 units @ KES 150 = KES 750; COGS = 5 * 110 = KES 550; Gross Profit = KES 200
    sale = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers={**headers, "Idempotency-Key": "sale-idem-001"},
        json={
            "tx_type": "cash_sale",
            "amount_minor": 75000,
            "payment_method": "cash",
            "account_id": cash_id,
            "product_id": prod_id,
            "quantity": 5,
            "description": "Sold 5 Unga",
        },
    )
    assert sale.status_code == 201
    sale_id = sale.json()["id"]

    # 5b. Duplicate submission with same Idempotency-Key returns same ID, does NOT double record!
    sale_dup = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers={**headers, "Idempotency-Key": "sale-idem-001"},
        json={
            "tx_type": "cash_sale",
            "amount_minor": 75000,
            "payment_method": "cash",
            "account_id": cash_id,
            "product_id": prod_id,
            "quantity": 5,
            "description": "Sold 5 Unga",
        },
    )
    assert sale_dup.status_code == 201
    assert sale_dup.json()["id"] == sale_id

    # 6. Credit sale of 4 units @ KES 150 = KES 600; COGS = 4 * 110 = KES 440
    cust = client.post(
        f"/api/v1/businesses/{bid}/customers",
        headers=headers,
        json={"name": "Grace Wanjiku", "credit_limit_minor": 100000},
    ).json()
    cs = client.post(
        f"/api/v1/businesses/{bid}/credit-sales",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "amount_minor": 60000,
            "due_date": str(date.today() + timedelta(days=7)),
            "product_id": prod_id,
            "quantity": 4,
        },
    )
    assert cs.status_code == 201

    # 7. Partial customer repayment of KES 250 -> AR drops from 600 to 350
    cp = client.post(
        f"/api/v1/businesses/{bid}/customer-payments",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "amount_minor": 25000,
            "account_id": mpesa_id,
            "payment_method": "mpesa",
        },
    )
    assert cp.status_code == 201
    custs = client.get(f"/api/v1/businesses/{bid}/customers", headers=headers).json()
    assert custs[0]["outstanding_balance_minor"] == 35000

    # 8. Shop expense of KES 150 + Personal withdrawal of KES 400
    exp_cats = client.get(f"/api/v1/businesses/{bid}/expense-categories", headers=headers).json()
    e_res = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "expense",
            "amount_minor": 15000,
            "payment_method": "cash",
            "account_id": cash_id,
            "expense_category_id": exp_cats[0]["id"],
            "description": "Electricity token",
        },
    )
    assert e_res.status_code == 201

    wd_res = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "owner_withdrawal",
            "amount_minor": 40000,
            "payment_method": "cash",
            "account_id": cash_id,
            "description": "Family lunch & groceries",
        },
    )
    assert wd_res.status_code == 201

    # CHECK INCOME STATEMENT:
    # Revenue = 750 + 600 = 1,350 (135000)
    # COGS = 550 + 440 = 990 (99000)
    # Gross Profit = 360 (36000)
    # Operating Expenses = 150 (15000) -- MUST NOT include KES 400 personal withdrawal!
    # Net Operating Profit = 210 (21000)
    inc = client.get(f"/api/v1/businesses/{bid}/reports/live/income_statement", headers=headers).json()
    s = inc["summary"]
    assert s["revenue_minor"] == 135000
    assert s["cogs_minor"] == 99000
    assert s["gross_profit_minor"] == 36000
    assert s["operating_expenses_minor"] == 15000
    assert s["net_operating_result_minor"] == 21000
    assert s["personal_withdrawals_minor"] == 40000

    # CHECK BALANCE SHEET & TRIAL BALANCE: MUST BALANCE TO THE EXACT SINGLE CENT!
    bs = client.get(f"/api/v1/businesses/{bid}/reports/live/balance_sheet", headers=headers).json()
    assert bs["summary"]["is_balanced"] is True
    assert bs["summary"]["total_assets_minor"] == bs["summary"]["total_liabilities_and_equity_minor"]

    tb = client.get(f"/api/v1/businesses/{bid}/reports/live/trial_balance", headers=headers).json()
    assert tb["summary"]["is_balanced"] is True
    assert tb["summary"]["total_debits_minor"] == tb["summary"]["total_credits_minor"]

    # 9. Reversal of cash sale restores exact stock & revenue
    rev = client.post(
        f"/api/v1/businesses/{bid}/transactions/{sale_id}/reverse",
        headers=headers,
        json={"reason": "Customer returned goods immediately"},
    )
    assert rev.status_code == 200
    prods_after = client.get(f"/api/v1/businesses/{bid}/products", headers=headers).json()
    assert prods_after[0]["quantity_on_hand"] == 16  # 20 - 5 - 4 + 5 restored = 16!

    inc_after = client.get(f"/api/v1/businesses/{bid}/reports/live/income_statement", headers=headers).json()
    assert inc_after["summary"]["revenue_minor"] == 60000  # Only credit sale remains

    # 10. Reconciliation detects exact cash shortage & posts adjustment cleanly
    # Expected cash: 1,000,000 (open) - 50,000 (sup) + 75,000 (sale) - 75,000 (rev) - 15,000 (exp) - 40,000 (wd) = 895,000
    rec = client.post(
        f"/api/v1/businesses/{bid}/reconciliations",
        headers=headers,
        json={"account_id": cash_id, "counted_balance_minor": 890000, "notes": "Short by KES 50"},
    )
    assert rec.status_code == 201
    assert rec.json()["expected_balance_minor"] == 895000
    assert rec.json()["variance_minor"] == -5000

    done = client.post(
        f"/api/v1/businesses/{bid}/reconciliations/{rec.json()['id']}/complete",
        headers=headers,
        json={"notes": "Recorded shortage", "post_adjustment": True},
    )
    assert done.status_code == 200
    assert done.json()["adjustment_entry_id"] is not None

    # Balance Sheet STILL balances after reconciliation adjustment!
    bs2 = client.get(f"/api/v1/businesses/{bid}/reports/live/balance_sheet", headers=headers).json()
    assert bs2["summary"]["is_balanced"] is True
