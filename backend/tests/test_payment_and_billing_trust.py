import hashlib
import hmac
import json

import httpx

from app.core.config import settings
from app.models.entities import BillingInvoice, Business, MpesaTransaction, Notification, SecurityEvent
from app.services.billing_service import change_subscription_plan
from app.services.mpesa_service import verify_mpesa_transaction_via_adapter
from tests.conftest import create_shop, register_and_login


def test_mpesa_verification_never_fakes_provider_verified_and_rejects_mismatches(client, db_session, monkeypatch):
    user_data, headers = register_and_login(client, "mpesa.trust@dukapilot.co.ke", "Mpesa Owner")
    biz = create_shop(client, headers, "Mpesa Trust Shop")
    bid = biz["id"]

    # Record a sale with a manually typed M-Pesa code for KES 1,500 (150000 minor)
    sale = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 150000,
            "payment_method": "mpesa",
            "mpesa_reference": "SJR88TRUST1",
            "description": "Counter M-Pesa sale",
        },
    )
    assert sale.status_code == 201
    assert sale.json()["verification_status"] == "manually_recorded"

    mp_list = client.get(f"/api/v1/businesses/{bid}/mpesa/transactions", headers=headers).json()
    assert len(mp_list) == 1
    mp_id = mp_list[0]["id"]

    # 1. With Daraja unconfigured -> clicking verify MUST return 503 and MUST NOT mark provider_verified!
    monkeypatch.setattr(settings, "mpesa_consumer_key", "")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "")
    res_unconf = client.post(f"/api/v1/businesses/{bid}/mpesa/transactions/{mp_id}/verify", headers=headers)
    assert res_unconf.status_code == 503
    mp_after = db_session.get(MpesaTransaction, mp_id)
    assert mp_after.verification_status == "manually_recorded"

    # 2. With Daraja configured -> sends REAL OAuth + TransactionStatusQuery and sets verification_pending (NOT verified!)
    monkeypatch.setattr(settings, "mpesa_consumer_key", "test-key")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "test-secret")
    monkeypatch.setattr(settings, "mpesa_initiator_name", "dukapilot_api")
    monkeypatch.setattr(settings, "mpesa_security_credential", "encrypted-cred")
    monkeypatch.setattr(settings, "mpesa_result_url", "https://api.dukapilot.co.ke/api/v1/mpesa/webhook")

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if "oauth/v1/generate" in str(request.url):
            return httpx.Response(200, json={"access_token": "daraja-live-token-xyz"})
        if "transactionstatus/v1/query" in str(request.url):
            body = json.loads(request.content.decode("utf-8"))
            assert body["TransactionID"] == "SJR88TRUST1"
            assert body["CommandID"] == "TransactionStatusQuery"
            return httpx.Response(
                200,
                json={
                    "ResponseCode": "0",
                    "ConversationID": "AG_2027_CONV_01",
                    "OriginatorConversationID": "ORIG_01",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as mock_http:
        biz_obj = db_session.get(Business, bid)
        pending_out = verify_mpesa_transaction_via_adapter(
            db_session,
            business=biz_obj,
            user_id=user_data["id"],
            mpesa_tx_id=mp_id,
            http_client=mock_http,
        )
    assert pending_out["verification_status"] == "verification_pending"
    assert pending_out["conversation_id"] == "AG_2027_CONV_01"
    assert len(calls) == 2

    # 3. Signed webhook with WRONG amount (KES 1,200 instead of KES 1,500) -> MUST be rejected 409 & flagged!
    bad_payload = {
        "business_id": bid,
        "mpesa_receipt": "SJR88TRUST1",
        "phone_number": "+254711000222",
        "payer_name": "Payer",
        "amount_minor": 120000,
        "tx_type": "c2b_till",
    }
    bad_raw = json.dumps(bad_payload).encode("utf-8")
    bad_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), bad_raw, hashlib.sha256).hexdigest()
    bad_wh = client.post(
        "/api/v1/mpesa/webhook",
        content=bad_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": bad_sig},
    )
    assert bad_wh.status_code == 409
    db_session.expire_all()
    mp_flagged = db_session.get(MpesaTransaction, mp_id)
    assert mp_flagged.verification_status == "mismatch_flagged"
    assert "Amount mismatch" in mp_flagged.mismatch_reason
    assert db_session.query(Notification).filter_by(business_id=bid, category="mpesa_mismatch").count() >= 1

    # 4. Signed webhook with EXACT matching amount -> upgrades cleanly to provider_verified!
    good_payload = {**bad_payload, "amount_minor": 150000}
    good_raw = json.dumps(good_payload).encode("utf-8")
    good_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), good_raw, hashlib.sha256).hexdigest()
    good_wh = client.post(
        "/api/v1/mpesa/webhook",
        content=good_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": good_sig},
    )
    assert good_wh.status_code == 200
    assert good_wh.json()["verification_status"] == "provider_verified"
    assert good_wh.json()["verified_at"] is not None
    assert good_wh.json()["idempotent_duplicate"] is False

    # 5. Exact duplicate replay -> idempotent 200; tampered replay -> 409!
    dup_wh = client.post(
        "/api/v1/mpesa/webhook",
        content=good_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": good_sig},
    )
    assert dup_wh.status_code == 200
    assert dup_wh.json()["idempotent_duplicate"] is True

    tampered_raw = json.dumps({**good_payload, "amount_minor": 190000}).encode("utf-8")
    tampered_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), tampered_raw, hashlib.sha256).hexdigest()
    tampered_wh = client.post(
        "/api/v1/mpesa/webhook",
        content=tampered_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": tampered_sig},
    )
    assert tampered_wh.status_code == 409


def test_subscription_paid_upgrade_requires_verified_payment_lifecycle(client, db_session, monkeypatch):
    user_data, headers = register_and_login(client, "billing.trust@dukapilot.co.ke", "Billing Owner")
    biz = create_shop(client, headers, "Billing Trust Shop")
    bid = biz["id"]

    # 1. Requesting paid Growth upgrade WITHOUT Daraja STK configured creates unpaid awaiting_payment invoice
    #    and MUST keep active subscription on Free!
    monkeypatch.setattr(settings, "mpesa_passkey", "")
    req1 = client.post(
        f"/api/v1/businesses/{bid}/billing/plan",
        headers=headers,
        json={"plan_code": "growth", "payment_method": "mpesa", "payer_phone": "+254712345678"},
    )
    assert req1.status_code == 200
    data1 = req1.json()
    assert data1["subscription"]["plan_code"] == "free"
    assert data1["checkout"]["payment_required"] is True
    inv1 = data1["pending_invoice"]
    assert inv1["status"] == "awaiting_payment"
    assert inv1["paid_at"] is None

    # 2. Invalid billing webhook signature -> rejected 401
    bad_sig_wh = client.post(
        "/api/v1/billing/webhook",
        json={"invoice_number": inv1["invoice_number"], "amount_minor": inv1["amount_minor"], "payment_reference": "REF1", "status": "paid"},
        headers={"X-Billing-Signature": "wrong-sig"},
    )
    assert bad_sig_wh.status_code == 401

    # 3. Underpaid billing webhook -> rejected 409, logs SecurityEvent, leaves plan on Free!
    under_payload = {
        "invoice_number": inv1["invoice_number"],
        "amount_minor": 10000,
        "payment_reference": "SJR_UNDERPAID",
        "status": "paid",
    }
    under_raw = json.dumps(under_payload).encode("utf-8")
    under_sig = hmac.new(settings.billing_webhook_secret.encode("utf-8"), under_raw, hashlib.sha256).hexdigest()
    under_res = client.post(
        "/api/v1/billing/webhook",
        content=under_raw,
        headers={"Content-Type": "application/json", "X-Billing-Signature": under_sig},
    )
    assert under_res.status_code == 409
    assert client.get(f"/api/v1/businesses/{bid}/billing", headers=headers).json()["subscription"]["plan_code"] == "free"
    assert db_session.query(SecurityEvent).filter_by(event_type="billing_payment_amount_mismatch").count() >= 1

    # 4. Failed payment callback marks invoice failed and leaves plan on Free!
    fail_payload = {
        "invoice_number": inv1["invoice_number"],
        "amount_minor": inv1["amount_minor"],
        "payment_reference": "SJR_CANCELLED",
        "status": "failed",
    }
    fail_raw = json.dumps(fail_payload).encode("utf-8")
    fail_sig = hmac.new(settings.billing_webhook_secret.encode("utf-8"), fail_raw, hashlib.sha256).hexdigest()
    fail_res = client.post(
        "/api/v1/billing/webhook",
        content=fail_raw,
        headers={"Content-Type": "application/json", "X-Billing-Signature": fail_sig},
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["invoice"]["status"] == "failed"
    assert fail_res.json()["subscription_plan"] == "free"

    # 5. With Daraja STK Push configured -> calls real /mpesa/stkpush/v1/processrequest and sets pending_payment!
    monkeypatch.setattr(settings, "mpesa_consumer_key", "stk-key")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "stk-secret")
    monkeypatch.setattr(settings, "mpesa_passkey", "stk-passkey")
    monkeypatch.setattr(settings, "mpesa_stk_callback_url", "https://api.dukapilot.co.ke/api/v1/billing/webhook")

    def stk_handler(request: httpx.Request) -> httpx.Response:
        if "oauth/v1/generate" in str(request.url):
            return httpx.Response(200, json={"access_token": "stk-oauth-token"})
        if "stkpush/v1/processrequest" in str(request.url):
            body = json.loads(request.content.decode("utf-8"))
            assert body["PhoneNumber"] == "254712345678"
            assert body["Amount"] == 399
            return httpx.Response(
                200,
                json={
                    "ResponseCode": "0",
                    "CheckoutRequestID": "ws_CO_2027_001",
                    "MerchantRequestID": "mr_001",
                    "CustomerMessage": "Enter your M-Pesa PIN on phone 254712345678.",
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(stk_handler)) as mock_http:
        biz_obj = db_session.get(Business, bid)
        stk_out = change_subscription_plan(
            db_session,
            business=biz_obj,
            user_id=user_data["id"],
            plan_code="growth",
            payment_method="mpesa",
            payer_phone="0712345678",
            http_client=mock_http,
        )
    assert stk_out["subscription"]["plan_code"] == "free"
    assert stk_out["pending_invoice"]["status"] == "pending_payment"
    assert stk_out["pending_invoice"]["checkout_request_id"] == "ws_CO_2027_001"
    inv2_num = stk_out["pending_invoice"]["invoice_number"]
    inv2_amt = stk_out["pending_invoice"]["amount_minor"]

    # 6. Exact-amount verified webhook activates Growth plan cleanly and is idempotent on replay!
    ok_payload = {
        "invoice_number": inv2_num,
        "amount_minor": inv2_amt,
        "payment_reference": "SJR_VERIFIED_PAID",
        "status": "paid",
    }
    ok_raw = json.dumps(ok_payload).encode("utf-8")
    ok_sig = hmac.new(settings.billing_webhook_secret.encode("utf-8"), ok_raw, hashlib.sha256).hexdigest()
    ok_res = client.post(
        "/api/v1/billing/webhook",
        content=ok_raw,
        headers={"Content-Type": "application/json", "X-Billing-Signature": ok_sig},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["subscription_plan"] == "growth"
    assert ok_res.json()["invoice"]["status"] == "paid"
    assert ok_res.json()["invoice"]["paid_at"] is not None

    replay_res = client.post(
        "/api/v1/billing/webhook",
        content=ok_raw,
        headers={"Content-Type": "application/json", "X-Billing-Signature": ok_sig},
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["idempotent_duplicate"] is True

    # 7. Owner can cancel an unpaid Business upgrade invoice without losing Growth plan!
    monkeypatch.setattr(settings, "mpesa_passkey", "")
    req3 = client.post(
        f"/api/v1/businesses/{bid}/billing/plan",
        headers=headers,
        json={"plan_code": "business", "payment_method": "invoice"},
    )
    assert req3.status_code == 200
    inv3_id = req3.json()["pending_invoice"]["id"]
    cancel_res = client.post(f"/api/v1/businesses/{bid}/billing/invoices/{inv3_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["subscription"]["plan_code"] == "growth"
    assert db_session.get(BillingInvoice, inv3_id).status == "cancelled"


def test_native_daraja_callback_auth_correlation_and_replay_protection(client, db_session, monkeypatch):
    """Tests native Safaricom Daraja ResultURL callback token, IP allowlist, ConversationID, amount/receipt validation, and replay."""
    import time

    user_data, headers = register_and_login(client, "daraja.native@dukapilot.co.ke", "Daraja Owner")
    biz = create_shop(client, headers, "Daraja Native Shop")
    bid = biz["id"]

    # Record a KES 2,500 M-Pesa sale
    sale = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 250000,
            "payment_method": "mpesa",
            "mpesa_reference": "SJR99NATIVE1",
            "description": "Wholesale bag sale",
        },
    )
    assert sale.status_code == 201
    mp_id = client.get(f"/api/v1/businesses/{bid}/mpesa/transactions", headers=headers).json()[0]["id"]

    # Check honest adapter status metadata
    st = client.get(f"/api/v1/businesses/{bid}/mpesa/status", headers=headers).json()
    assert "callback_auth" in st
    assert st["callback_auth"]["native_daraja_endpoint"] == "/api/v1/mpesa/daraja/callback"
    assert st["callback_auth"]["trusted_gateway_endpoint"] == "/api/v1/mpesa/webhook"

    # Initiate real Daraja Transaction Status Query -> sets verification_pending + ConversationID
    monkeypatch.setattr(settings, "mpesa_consumer_key", "daraja-key")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "daraja-sec")
    monkeypatch.setattr(settings, "mpesa_initiator_name", "dukapilot_api")
    monkeypatch.setattr(settings, "mpesa_security_credential", "enc-cred")
    monkeypatch.setattr(settings, "mpesa_result_url", "https://api.dukapilot.co.ke/api/v1/mpesa/daraja/callback?token=tok")

    def daraja_handler(request: httpx.Request) -> httpx.Response:
        if "oauth/v1/generate" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok-native"})
        return httpx.Response(
            200,
            json={
                "ResponseCode": "0",
                "ConversationID": "AG_NATIVE_CONV_99",
                "OriginatorConversationID": "ORIG_NATIVE_99",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(daraja_handler)) as mock_http:
        out = verify_mpesa_transaction_via_adapter(
            db_session,
            business=db_session.get(Business, bid),
            user_id=user_data["id"],
            mpesa_tx_id=mp_id,
            http_client=mock_http,
        )
    assert out["verification_status"] == "verification_pending"

    native_payload = {
        "Result": {
            "ResultType": 0,
            "ResultCode": 0,
            "ResultDesc": "The service request is processed successfully.",
            "OriginatorConversationID": "ORIG_NATIVE_99",
            "ConversationID": "AG_NATIVE_CONV_99",
            "TransactionID": "SJR99NATIVE1",
            "ResultParameters": {
                "ResultParameter": [
                    {"Key": "ReceiptNo", "Value": "SJR99NATIVE1"},
                    {"Key": "Amount", "Value": 2500.0},
                ]
            },
        }
    }

    # 1. Closed (503) when MPESA_CALLBACK_TOKEN is unset
    monkeypatch.setattr(settings, "mpesa_callback_token", "")
    assert client.post("/api/v1/mpesa/daraja/callback", json=native_payload).status_code == 503

    # 2. Wrong token -> 401
    monkeypatch.setattr(settings, "mpesa_callback_token", "secret-daraja-token-2027")
    assert client.post("/api/v1/mpesa/daraja/callback?token=wrong", json=native_payload).status_code == 401

    # 3. IP allowlist enforcement -> non-matching client IP rejected 403
    monkeypatch.setattr(settings, "mpesa_allowed_callback_ips", "196.201.214.200")
    assert client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=native_payload).status_code == 403
    monkeypatch.setattr(settings, "mpesa_allowed_callback_ips", "")

    # 4. Unknown ConversationID -> 404
    unknown_conv = json.loads(json.dumps(native_payload))
    unknown_conv["Result"]["ConversationID"] = "AG_UNKNOWN_999"
    unknown_conv["Result"]["OriginatorConversationID"] = "ORIG_UNKNOWN_999"
    assert client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=unknown_conv).status_code == 404

    # 5. Non-zero ResultCode (failed Daraja query) -> marks mismatch_flagged (NEVER provider_verified)
    failed_query = json.loads(json.dumps(native_payload))
    failed_query["Result"]["ResultCode"] = 2001
    failed_query["Result"]["ResultDesc"] = "The initiator information is invalid."
    fail_res = client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=failed_query)
    assert fail_res.status_code == 200
    assert fail_res.json()["verification_status"] == "mismatch_flagged"

    # 6. Receipt mismatch -> 409
    bad_rcpt = json.loads(json.dumps(native_payload))
    bad_rcpt["Result"]["ResultParameters"]["ResultParameter"][0]["Value"] = "SJR_OTHER_CODE"
    assert client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=bad_rcpt).status_code == 409

    # 7. Amount mismatch (2000 instead of 2500) -> 409 + mismatch_flagged
    bad_amt = json.loads(json.dumps(native_payload))
    bad_amt["Result"]["ResultParameters"]["ResultParameter"][1]["Value"] = 2000.0
    assert client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=bad_amt).status_code == 409

    # 8. Valid delayed Daraja ResultURL callback -> upgrades cleanly to provider_verified & idempotent replay!
    ok_res = client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=native_payload)
    assert ok_res.status_code == 200
    assert ok_res.json()["verification_status"] == "provider_verified"
    assert ok_res.json()["idempotent_duplicate"] is False

    replay_res = client.post("/api/v1/mpesa/daraja/callback?token=secret-daraja-token-2027", json=native_payload)
    assert replay_res.status_code == 200
    assert replay_res.json()["idempotent_duplicate"] is True

    # 9. Gateway webhook timestamp replay protection & ConversationID mismatch check
    sale2 = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={
            "tx_type": "cash_sale",
            "amount_minor": 100000,
            "payment_method": "mpesa",
            "mpesa_reference": "SJR99GW02",
            "description": "Gateway timestamp test",
        },
    )
    assert sale2.status_code == 201
    mp2 = db_session.query(MpesaTransaction).filter_by(business_id=bid, mpesa_receipt="SJR99GW02").first()
    mp2.conversation_id = "AG_GW_EXPECTED_02"
    db_session.commit()

    gw_payload = {
        "business_id": bid,
        "mpesa_receipt": "SJR99GW02",
        "amount_minor": 100000,
        "conversation_id": "AG_GW_EXPECTED_02",
        "tx_type": "c2b_till",
    }
    gw_raw = json.dumps(gw_payload).encode("utf-8")
    gw_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), gw_raw, hashlib.sha256).hexdigest()

    # Stale timestamp (> 300s old) MUST be rejected with 401
    stale_ts = str(int(time.time()) - 900)
    stale_res = client.post(
        "/api/v1/mpesa/webhook",
        content=gw_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": gw_sig, "X-Mpesa-Timestamp": stale_ts},
    )
    assert stale_res.status_code == 401

    # Wrong conversation_id -> 409 mismatch_flagged
    wrong_conv_raw = json.dumps({**gw_payload, "conversation_id": "AG_FORGED_CONV"}).encode("utf-8")
    wrong_conv_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), wrong_conv_raw, hashlib.sha256).hexdigest()
    fresh_ts = str(int(time.time()))
    wrong_conv_res = client.post(
        "/api/v1/mpesa/webhook",
        content=wrong_conv_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": wrong_conv_sig, "X-Mpesa-Timestamp": fresh_ts},
    )
    assert wrong_conv_res.status_code == 409

    # Wrong business_id -> 404
    wrong_biz_raw = json.dumps({**gw_payload, "business_id": "non-existent-biz"}).encode("utf-8")
    wrong_biz_sig = hmac.new(settings.mpesa_webhook_secret.encode("utf-8"), wrong_biz_raw, hashlib.sha256).hexdigest()
    assert client.post(
        "/api/v1/mpesa/webhook",
        content=wrong_biz_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": wrong_biz_sig, "X-Mpesa-Timestamp": fresh_ts},
    ).status_code == 404

    # Valid fresh timestamp + matching conversation_id -> 200 provider_verified
    ok_gw = client.post(
        "/api/v1/mpesa/webhook",
        content=gw_raw,
        headers={"Content-Type": "application/json", "X-Mpesa-Signature": gw_sig, "X-Mpesa-Timestamp": fresh_ts},
    )
    assert ok_gw.status_code == 200
    assert ok_gw.json()["verification_status"] == "provider_verified"

    # 10. Authorization: Bearer header works on native Daraja callback without exposing token in query URL
    bearer_replay = client.post(
        "/api/v1/mpesa/daraja/callback",
        json=native_payload,
        headers={"Authorization": "Bearer secret-daraja-token-2027"},
    )
    assert bearer_replay.status_code == 200
    assert bearer_replay.json()["idempotent_duplicate"] is True


def test_stk_push_rejects_fractional_kes_and_redacts_callback_tokens(monkeypatch):
    """Ensures STK Push never silently rounds fractional cents and log redaction scrubs URL callback tokens."""
    import pytest
    from fastapi import HTTPException

    from app.core.logging import redact_sensitive
    from app.services.mpesa_service import initiate_daraja_stk_push

    monkeypatch.setattr(settings, "mpesa_consumer_key", "stk-k")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "stk-s")
    monkeypatch.setattr(settings, "mpesa_passkey", "stk-p")
    monkeypatch.setattr(settings, "mpesa_stk_callback_url", "https://api.dukapilot.co.ke/api/v1/billing/webhook")

    # Fractional amount (KES 399.50 = 39950 minor) MUST be rejected with 422 rather than silently rounded!
    with pytest.raises(HTTPException) as exc_frac:
        initiate_daraja_stk_push(
            phone_number="+254712345678",
            amount_minor=39950,
            account_reference="INV-FRAC",
            transaction_desc="Fractional test",
        )
    assert exc_frac.value.status_code == 422

    # Sub-shilling amount (50 cents) MUST be rejected with 422
    with pytest.raises(HTTPException) as exc_small:
        initiate_daraja_stk_push(
            phone_number="+254712345678",
            amount_minor=50,
            account_reference="INV-TINY",
            transaction_desc="Sub-shilling test",
        )
    assert exc_small.value.status_code == 422

    # URL query token & X-Callback-Token header MUST be scrubbed in logs
    scrubbed = redact_sensitive(
        "POST https://api.dukapilot.co.ke/api/v1/mpesa/daraja/callback?token=superSecretToken999&x=1 X-Callback-Token: anotherSecret888"
    )
    assert "superSecretToken999" not in scrubbed
    assert "anotherSecret888" not in scrubbed
    assert "token=[REDACTED]" in scrubbed
    assert "X-Callback-Token: [REDACTED]" in scrubbed
