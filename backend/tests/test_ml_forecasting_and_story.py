from datetime import datetime, timedelta, timezone

from tests.conftest import create_shop, register_and_login


def test_ml_intelligence_story_forecast_anomalies_stockouts_and_simulator(client):
    """Tests the full ledger-grounded Data Science & ML stack: Health Score, 14d Forecast, Z-Score Anomalies, Credit Scores, Stockout Velocity, Simulator & Public Demo Story."""
    _, headers = register_and_login(client, "ml.owner@dukapilot.co.ke", "ML Owner")
    bid = create_shop(client, headers, "Kilimani Smart Mart")["id"]
    today = datetime.now(timezone.utc).date()

    accts = client.get(f"/api/v1/businesses/{bid}/accounts?payment_only=true", headers=headers).json()
    cash_id = next(a["id"] for a in accts if a["code"] == "1000")
    assert client.post(
        f"/api/v1/businesses/{bid}/opening-balances",
        headers=headers,
        json={"balances": [{"account_id": cash_id, "amount_minor": 3000000}]},
    ).status_code == 201

    # Create fast-moving Star product (low remaining stock -> urgent stockout prediction) + slow mover
    fast_prod = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Jogoo Maize Flour 2kg", "unit": "pkt", "purchase_cost_minor": 15000, "selling_price_minor": 21000, "quantity_on_hand": 22, "low_stock_threshold": 5},
    ).json()
    slow_prod = client.post(
        f"/api/v1/businesses/{bid}/products",
        headers=headers,
        json={"name": "Decorative Vase", "unit": "pcs", "purchase_cost_minor": 80000, "selling_price_minor": 120000, "quantity_on_hand": 6, "low_stock_threshold": 1},
    ).json()

    # Seed 8 days of realistic daily sales & baseline expenses + 1 clear expense spike anomaly
    for offset in range(7, -1, -1):
        d = (today - timedelta(days=offset)).isoformat()
        client.post(
            f"/api/v1/businesses/{bid}/transactions",
            headers=headers,
            json={"tx_type": "cash_sale", "amount_minor": 42000, "tx_date": d, "payment_method": "cash", "product_id": fast_prod["id"], "quantity": 2, "description": "Daily flour sales"},
        )
        # Normal expense ~KES 300/day, EXCEPT Day -1 spikes to KES 4,500 (> 10x median!)
        exp_amt = 450000 if offset == 1 else 30000
        client.post(
            f"/api/v1/businesses/{bid}/transactions",
            headers=headers,
            json={"tx_type": "expense", "amount_minor": exp_amt, "tx_date": d, "payment_method": "cash", "description": "Daily shop expense"},
        )

    # Seed 2 customers: one reliable (paid), one high-risk (overdue + disputed)
    c_good = client.post(f"/api/v1/businesses/{bid}/customers", headers=headers, json={"name": "Asha Reliable", "phone": "+254700111001"}).json()
    c_risk = client.post(f"/api/v1/businesses/{bid}/customers", headers=headers, json={"name": "Peter Late", "phone": "+254700111002"}).json()
    client.post(f"/api/v1/businesses/{bid}/credit-sales", headers=headers, json={"customer_id": c_good["id"], "amount_minor": 200000, "due_date": (today + timedelta(days=10)).isoformat(), "description": "On-time credit"})
    client.post(f"/api/v1/businesses/{bid}/customer-payments", headers=headers, json={"customer_id": c_good["id"], "amount_minor": 200000, "payment_method": "cash", "account_id": cash_id})
    client.post(f"/api/v1/businesses/{bid}/credit-sales", headers=headers, json={"customer_id": c_risk["id"], "amount_minor": 600000, "due_date": (today - timedelta(days=20)).isoformat(), "description": "Overdue credit"})

    # Seed upcoming supplier bill due in 4 days
    sup = client.post(f"/api/v1/businesses/{bid}/suppliers", headers=headers, json={"name": "Unga Millers", "phone": "+254722111000"}).json()
    client.post(f"/api/v1/businesses/{bid}/supplier-invoices", headers=headers, json={"supplier_id": sup["id"], "invoice_number": "UM-ML-01", "amount_minor": 1200000, "due_date": (today + timedelta(days=4)).isoformat()})

    # 1. Fetch full Intelligence Story (EN + SW)
    story_res = client.get(f"/api/v1/businesses/{bid}/intelligence/story?language=en&horizon_days=14", headers=headers)
    assert story_res.status_code == 200
    st = story_res.json()

    assert 0 <= st["health"]["score"] <= 100
    assert len(st["health"]["pillars"]) == 5
    assert len(st["story"]["chapters"]) >= 2
    assert len(st["cash_forecast"]["history"]) == 14
    assert len(st["cash_forecast"]["forecast"]) == 14

    # Fast product started at 22, sold 16 -> 6 left at ~2/day => ~3 days until stockout!
    urgent = st["product_intelligence"]["urgent_stockouts"]
    assert any(u["product_id"] == fast_prod["id"] and u["predicted_days_until_stockout"] <= 4.0 for u in urgent)
    assert any(i["product_id"] == slow_prod["id"] and i["quadrant"] == "slow_capital_trap" for i in st["product_intelligence"]["items"])

    # Anomaly detector MUST catch the KES 4,500 expense spike!
    assert any(a["code"] == "expense_spike" for a in st["anomalies"])

    # Customer reliability model MUST rank Peter Late much lower than Asha Reliable!
    scores_by_name = {c["customer_name"]: c for c in st["customer_scores"]}
    assert scores_by_name["Asha Reliable"]["score"] > scores_by_name["Peter Late"]["score"]
    assert scores_by_name["Asha Reliable"]["tier"] == "reliable"
    assert scores_by_name["Peter Late"]["tier"] in ("watch", "high_risk")

    # Swahili story works cleanly too
    sw_res = client.get(f"/api/v1/businesses/{bid}/intelligence/story?language=sw", headers=headers)
    assert sw_res.status_code == 200
    assert sw_res.json()["story"]["headline"]

    # 2. What-If Cash & Restock Simulator: huge overspend must flip verdict to risky!
    sim_safe = client.post(
        f"/api/v1/businesses/{bid}/intelligence/simulate",
        headers=headers,
        json={"horizon_days": 14, "planned_stock_spend_minor": 0, "expected_credit_collected_minor": 0},
    )
    sim_risky = client.post(
        f"/api/v1/businesses/{bid}/intelligence/simulate",
        headers=headers,
        json={"horizon_days": 14, "planned_stock_spend_minor": 4000000, "expected_credit_collected_minor": 0},
    )
    assert sim_safe.status_code == 200 and sim_risky.status_code == 200
    assert sim_risky.json()["verdict"] == "risky"
    assert sim_risky.json()["lowest_projected_cash_minor"] < sim_safe.json()["lowest_projected_cash_minor"]

    # 3. Grounded Advisor answers forecast & stockout questions from real ML outputs
    ask_fc = client.post(f"/api/v1/businesses/{bid}/ai/ask", headers=headers, json={"question": "What is my cash forecast for next week?", "language": "en"})
    ask_so = client.post(f"/api/v1/businesses/{bid}/ai/ask", headers=headers, json={"question": "Which products will run out soon and what is my health score?", "language": "en"})
    assert ask_fc.status_code == 200 and "14-day cash outlook" in ask_fc.json()["answer"]
    assert ask_so.status_code == 200 and "Jogoo Maize Flour 2kg" in ask_so.json()["answer"]

    # 4. Public Live Demo Story endpoint for Landing Page returns real Mama Amina ML data
    pub = client.get("/api/v1/public/demo-story")
    assert pub.status_code == 200
    pub_data = pub.json()
    assert pub_data["health"]["score"] > 0
    assert len(pub_data["cash_forecast"]["forecast"]) == 7
    assert len(pub_data["money_composition"]["slices"]) == 4
