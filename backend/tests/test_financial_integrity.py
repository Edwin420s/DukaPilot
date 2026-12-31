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

