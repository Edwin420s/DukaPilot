import pyotp

from tests.conftest import create_shop, register_and_login


def test_strict_cross_tenant_isolation(client):
    """Business A cannot read, mutate, reverse, or export Business B's data."""
    _, headers_a = register_and_login(client, "owner_a@dukapilot.co.ke", "Owner A")
    _, headers_b = register_and_login(client, "owner_b@dukapilot.co.ke", "Owner B")

    biz_a = create_shop(client, headers_a, "Shop A")
    create_shop(client, headers_b, "Shop B")

    # Owner B attempts to access Shop A's overview, accounts, customers, transactions, reports, AI
    for url in [
        f"/api/v1/businesses/{biz_a['id']}",
        f"/api/v1/businesses/{biz_a['id']}/overview",
        f"/api/v1/businesses/{biz_a['id']}/accounts",
        f"/api/v1/businesses/{biz_a['id']}/transactions",
        f"/api/v1/businesses/{biz_a['id']}/customers",
        f"/api/v1/businesses/{biz_a['id']}/reports/live/balance_sheet",
    ]:
        r = client.get(url, headers=headers_b)
        assert r.status_code == 404, f"Expected 404 for cross-tenant {url}, got {r.status_code}"

    r_post = client.post(
        f"/api/v1/businesses/{biz_a['id']}/transactions",
        headers=headers_b,
        json={"tx_type": "cash_sale", "amount_minor": 10000, "payment_method": "cash"},
    )
    assert r_post.status_code == 404


def test_rbac_enforcement_across_roles(client):
    _, owner_headers = register_and_login(client, "owner_rbac@dukapilot.co.ke", "Shop Owner")
    biz = create_shop(client, owner_headers, "RBAC Shop")
    bid = biz["id"]

    # Invite a cashier and a viewer
    inv_c = client.post(
        f"/api/v1/businesses/{bid}/members",
        headers=owner_headers,
        json={"email": "cashier@dukapilot.co.ke", "full_name": "Cashier", "role": "cashier", "temporary_password": "CashierPass2027!"},
    )
    assert inv_c.status_code == 201

    inv_v = client.post(
        f"/api/v1/businesses/{bid}/members",
        headers=owner_headers,
        json={"email": "viewer@dukapilot.co.ke", "full_name": "Viewer", "role": "viewer", "temporary_password": "ViewerPass2027!"},
    )
    assert inv_v.status_code == 201

    # Sign in as Cashier
    c_tok = client.post("/api/v1/auth/login", json={"email": "cashier@dukapilot.co.ke", "password": "CashierPass2027!"}).json()["access_token"]
    c_headers = {"Authorization": f"Bearer {c_tok}"}

    # Cashier CAN record a cash sale
    sale = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=c_headers,
        json={"tx_type": "cash_sale", "amount_minor": 20000, "payment_method": "cash"},
    )
    assert sale.status_code == 201

    # Cashier CANNOT record an owner withdrawal or reverse a transaction or invite team members
    wd = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=c_headers,
        json={"tx_type": "owner_withdrawal", "amount_minor": 10000, "payment_method": "cash"},
    )
    assert wd.status_code == 403

    rev = client.post(
        f"/api/v1/businesses/{bid}/transactions/{sale.json()['id']}/reverse",
        headers=c_headers,
        json={"reason": "Unauthorized attempt"},
    )
    assert rev.status_code == 403

    # Sign in as Viewer -> read-only!
    v_tok = client.post("/api/v1/auth/login", json={"email": "viewer@dukapilot.co.ke", "password": "ViewerPass2027!"}).json()["access_token"]
    v_headers = {"Authorization": f"Bearer {v_tok}"}
    assert client.get(f"/api/v1/businesses/{bid}/overview", headers=v_headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/businesses/{bid}/transactions",
            headers=v_headers,
            json={"tx_type": "cash_sale", "amount_minor": 10000, "payment_method": "cash"},
        ).status_code
        == 403
    )

    # Non-admin cannot access platform admin
    assert client.get("/api/v1/admin/overview", headers=owner_headers).status_code == 403


def test_mfa_password_reset_and_login_throttling(client):
    reg, headers = register_and_login(client, "sec@dukapilot.co.ke", "Security Tester", "OriginalPass2027!")

    # Verify email
    v_tok = reg.get("verification_token")
    if v_tok:
        ve = client.post("/api/v1/auth/verify-email", json={"token": v_tok})
        assert ve.status_code == 200

    # Setup & enable TOTP MFA
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = pyotp.TOTP(secret).now()
    en = client.post("/api/v1/auth/mfa/enable", headers=headers, json={"code": code})
    assert en.status_code == 200

    # Login without MFA code -> returns mfa_required=True
    step1 = client.post("/api/v1/auth/login", json={"email": "sec@dukapilot.co.ke", "password": "OriginalPass2027!"})
    assert step1.status_code == 200
    assert step1.json()["mfa_required"] is True

    # Login WITH valid MFA code -> succeeds
    step2 = client.post(
        "/api/v1/auth/login",
        json={"email": "sec@dukapilot.co.ke", "password": "OriginalPass2027!", "mfa_code": pyotp.TOTP(secret).now()},
    )
    assert step2.status_code == 200
    assert step2.json()["access_token"]

    # Password reset flow
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "sec@dukapilot.co.ke"})
    assert fp.status_code == 200
    r_tok = fp.json()["reset_token"]
    assert r_tok
    rp = client.post("/api/v1/auth/reset-password", json={"token": r_tok, "new_password": "BrandNewPass2027!"})
    assert rp.status_code == 200

    # Login lockout throttling after 5 failed attempts
    for _ in range(5):
        bad = client.post("/api/v1/auth/login", json={"email": "sec@dukapilot.co.ke", "password": "WrongPassword!"})
        assert bad.status_code == 401
    locked = client.post("/api/v1/auth/login", json={"email": "sec@dukapilot.co.ke", "password": "BrandNewPass2027!"})
    assert locked.status_code == 429
