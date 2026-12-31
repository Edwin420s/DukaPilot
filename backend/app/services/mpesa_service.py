import base64
import json
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import resolve_mpesa_conversation_business_id, set_tenant_context
from app.core.logging import logger
from app.models.entities import Business, BusinessTransaction, MpesaTransaction, Notification, SecurityEvent
from app.services.audit_service import record_audit


def get_mpesa_adapter_status() -> dict:
    return {
        "provider": "Safaricom M-Pesa Daraja",
        "environment": settings.mpesa_env,
        "shortcode": settings.mpesa_shortcode,
        "live_credentials_configured": settings.daraja_status_query_configured,
        "stk_push_configured": settings.daraja_stk_configured,
        "callback_token_configured": bool(settings.mpesa_callback_token),
        "ip_allowlist_configured": bool(settings.allowed_mpesa_callback_ips),
        "mode": "live_daraja_adapter" if settings.daraja_status_query_configured else "unconfigured_manual_only",
        "callback_auth": {
            "native_daraja_endpoint": "/api/v1/mpesa/daraja/callback",
            "native_daraja_mechanism": (
                "Private ResultURL callback token (MPESA_CALLBACK_TOKEN) + source IP allowlist "
                "(MPESA_ALLOWED_CALLBACK_IPS) + strict Daraja ConversationID, receipt, and exact amount correlation."
            ),
            "trusted_gateway_endpoint": "/api/v1/mpesa/webhook",
            "trusted_gateway_mechanism": (
                "HMAC-SHA256 X-Mpesa-Signature from a trusted payment gateway + X-Mpesa-Timestamp replay window "
                "+ source IP allowlist + business/receipt/amount consistency validation."
            ),
        },
        "policy": (
            "DukaPilot strictly separates manually recorded codes, customer-confirmed SMS receipts, "
            "pending Daraja checks, and independently provider-verified callbacks. "
            "A transaction is NEVER marked provider_verified without a verified Daraja callback matching business, receipt, and exact amount."
        ),
    }


def serialize_mpesa_tx(m: MpesaTransaction) -> dict:
    return {
        "id": m.id,
        "mpesa_receipt": m.mpesa_receipt,
        "phone_number": m.phone_number,
        "payer_name": m.payer_name,
        "amount_minor": m.amount_minor,
        "tx_type": m.tx_type,
        "verification_status": m.verification_status,
        "matched_transaction_id": m.matched_transaction_id,
        "conversation_id": m.conversation_id,
        "originator_conversation_id": m.originator_conversation_id,
        "verified_at": m.verified_at.isoformat() if m.verified_at else None,
        "mismatch_reason": m.mismatch_reason,
        "transacted_at": m.transacted_at.isoformat(),
        "created_at": m.created_at.isoformat(),
    }


def fetch_daraja_oauth_token(http_client: httpx.Client | None = None) -> str:
    """Acquires an OAuth2 access token from Safaricom Daraja API."""
    if not (settings.mpesa_consumer_key and settings.mpesa_consumer_secret):
        raise HTTPException(
            status_code=503,
            detail="Safaricom Daraja OAuth credentials are not configured.",
        )
    url = f"{settings.daraja_base_url}/oauth/v1/generate?grant_type=client_credentials"
    close_client = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.get(url, auth=(settings.mpesa_consumer_key, settings.mpesa_consumer_secret))
        if resp.status_code != 200:
            logger.warning("daraja_oauth_failed status=%s", resp.status_code)
            raise HTTPException(
                status_code=502,
                detail=f"Safaricom Daraja OAuth authentication failed (HTTP {resp.status_code}).",
            )
        token = resp.json().get("access_token", "")
        if not token:
            raise HTTPException(status_code=502, detail="Safaricom Daraja returned an empty access token.")
        return token
    except httpx.HTTPError as exc:
        logger.warning("daraja_oauth_network_error error=%s", exc)
        raise HTTPException(status_code=502, detail="Could not reach Safaricom Daraja authentication service.") from exc
    finally:
        if close_client:
            client.close()


def _normalize_kenyan_msisdn(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]
    if digits.startswith("254") and len(digits) == 12:
        return digits
    if len(digits) == 9 and digits[0] in ("7", "1"):
        return "254" + digits
    return digits


def initiate_daraja_stk_push(
    *,
    phone_number: str,
    amount_minor: int,
    account_reference: str,
    transaction_desc: str,
    http_client: httpx.Client | None = None,
) -> dict:
    """Initiates a genuine Safaricom Daraja Lipa Na M-Pesa Online STK Push request."""
    if not settings.daraja_stk_configured:
        raise HTTPException(
            status_code=503,
            detail="Safaricom Daraja STK Push credentials are not configured on this server.",
        )
    msisdn = _normalize_kenyan_msisdn(phone_number)
    if len(msisdn) != 12 or not msisdn.startswith("254"):
        raise HTTPException(status_code=422, detail="Enter a valid Kenyan M-Pesa phone number (e.g. +254712345678).")

    if amount_minor < 100 or amount_minor % 100 != 0:
        raise HTTPException(
            status_code=422,
            detail=(
                "M-Pesa STK Push only accepts exact whole-shilling amounts (at least KES 1, no fractional cents) "
                "so the provider charge reconciles exactly with the ledger."
            ),
        )
    amount_kes = amount_minor // 100
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    raw_pwd = f"{settings.mpesa_shortcode}{settings.mpesa_passkey}{timestamp}".encode("utf-8")
    password_b64 = base64.b64encode(raw_pwd).decode("utf-8")

    token = fetch_daraja_oauth_token(http_client=http_client)
    url = f"{settings.daraja_base_url}/mpesa/stkpush/v1/processrequest"
    body = {
        "BusinessShortCode": settings.mpesa_shortcode,
        "Password": password_b64,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": amount_kes,
        "PartyA": msisdn,
        "PartyB": settings.mpesa_shortcode,
        "PhoneNumber": msisdn,
        "CallBackURL": settings.mpesa_stk_callback_url,
        "AccountReference": account_reference[:12],
        "TransactionDesc": transaction_desc[:40],
    }

    close_client = http_client is None
    client = http_client or httpx.Client(timeout=20.0)
    try:
        resp = client.post(url, json=body, headers={"Authorization": f"Bearer {token}"})
        data = resp.json() if resp.content else {}
        if resp.status_code != 200 or str(data.get("ResponseCode", "")) != "0":
            err_msg = data.get("errorMessage") or data.get("ResponseDescription") or f"HTTP {resp.status_code}"
            raise HTTPException(status_code=502, detail=f"M-Pesa STK Push initiation failed: {err_msg}")
        return {
            "checkout_request_id": data.get("CheckoutRequestID", ""),
            "merchant_request_id": data.get("MerchantRequestID", ""),
            "customer_message": data.get("CustomerMessage", "STK prompt sent to phone."),
            "raw_response": data,
        }
    except httpx.HTTPError as exc:
        logger.warning("daraja_stk_network_error error=%s", exc)
        raise HTTPException(status_code=502, detail="Could not reach Safaricom Daraja STK Push service.") from exc
    finally:
        if close_client:
            client.close()


def record_mpesa_reference(
    db: Session,
    *,
    business: Business,
    user_id: str,
    payload,
) -> dict:
    receipt = payload.mpesa_receipt.strip().upper()
    existing = (
        db.query(MpesaTransaction)
        .filter_by(business_id=business.id, mpesa_receipt=receipt)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail=f"M-Pesa reference '{receipt}' is already recorded.")

    rec = MpesaTransaction(
        business_id=business.id,
        mpesa_receipt=receipt,
        phone_number=payload.phone_number.strip(),
        payer_name=payload.payer_name.strip(),
        amount_minor=payload.amount_minor,
        tx_type=payload.tx_type,
        verification_status=payload.verification_status,
        matched_transaction_id=payload.matched_transaction_id,
    )
    db.add(rec)
    db.flush()

    if payload.matched_transaction_id:
        tx = (
            db.query(BusinessTransaction)
            .filter_by(id=payload.matched_transaction_id, business_id=business.id)
            .first()
        )
        if tx:
            tx.mpesa_reference = receipt
            tx.verification_status = payload.verification_status

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="mpesa.reference.recorded",
        resource_type="mpesa_transaction",
        resource_id=rec.id,
        detail=f"receipt={receipt}; status={rec.verification_status}; amount_minor={rec.amount_minor}",
    )
    db.commit()
    db.refresh(rec)
    return serialize_mpesa_tx(rec)


def verify_mpesa_transaction_via_adapter(
    db: Session,
    *,
    business: Business,
    user_id: str,
    mpesa_tx_id: str,
    http_client: httpx.Client | None = None,
) -> dict:
    """Submits a genuine Safaricom Daraja Transaction Status Query.

    NEVER marks a payment as provider_verified directly on button click.
    - If Daraja live credentials are not configured -> refuses cleanly with HTTP 503 and preserves existing status.
    - If Daraja is configured -> calls Safaricom OAuth + TransactionStatusQuery and sets verification_pending until
      the authenticated Safaricom ResultURL callback confirms ConversationID, receipt, and exact amount.
    """
    rec = (
        db.query(MpesaTransaction)
        .filter_by(id=mpesa_tx_id, business_id=business.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="M-Pesa transaction not found.")
    if rec.verification_status == "provider_verified":
        return serialize_mpesa_tx(rec)

    if not settings.daraja_status_query_configured:
        record_audit(
            db,
            business_id=business.id,
            actor_user_id=user_id,
            action="mpesa.verification.unconfigured",
            resource_type="mpesa_transaction",
            resource_id=rec.id,
            detail=f"receipt={rec.mpesa_receipt}; status_preserved={rec.verification_status}",
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail=(
                f"Safaricom M-Pesa Daraja live verification is not configured on this server. "
                f"Transaction '{rec.mpesa_receipt}' remains '{rec.verification_status}'. "
                f"Only an authenticated Daraja callback matching ConversationID, receipt, and exact amount can mark it provider_verified."
            ),
        )

    token = fetch_daraja_oauth_token(http_client=http_client)
    url = f"{settings.daraja_base_url}/mpesa/transactionstatus/v1/query"
    request_body = {
        "Initiator": settings.mpesa_initiator_name,
        "SecurityCredential": settings.mpesa_security_credential,
        "CommandID": "TransactionStatusQuery",
        "TransactionID": rec.mpesa_receipt,
        "PartyA": settings.mpesa_shortcode,
        "IdentifierType": "4",
        "ResultURL": settings.mpesa_result_url,
        "QueueTimeOutURL": settings.mpesa_timeout_url or settings.mpesa_result_url,
        "Remarks": f"DukaPilot verification for {business.name[:40]}",
        "Occasion": rec.id,
    }

    close_client = http_client is None
    client = http_client or httpx.Client(timeout=20.0)
    try:
        resp = client.post(url, json=request_body, headers={"Authorization": f"Bearer {token}"})
        data = resp.json() if resp.content else {}
    except httpx.HTTPError as exc:
        logger.warning("daraja_status_query_network_error error=%s", exc)
        raise HTTPException(status_code=502, detail="Could not reach Safaricom Daraja verification endpoint.") from exc
    finally:
        if close_client:
            client.close()

    if resp.status_code != 200 or str(data.get("ResponseCode", "")) != "0":
        err_msg = data.get("errorMessage") or data.get("ResponseDescription") or f"HTTP {resp.status_code}"
        raise HTTPException(status_code=502, detail=f"Daraja Transaction Status query rejected: {err_msg}")

    rec.verification_status = "verification_pending"
    rec.conversation_id = str(data.get("ConversationID", ""))[:120]
    rec.originator_conversation_id = str(data.get("OriginatorConversationID", ""))[:120]
    rec.raw_payload_json = json.dumps(data, default=str)

    if rec.matched_transaction_id:
        tx = db.query(BusinessTransaction).filter_by(id=rec.matched_transaction_id, business_id=business.id).first()
        if tx:
            tx.verification_status = "verification_pending"

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="mpesa.verification.requested",
        resource_type="mpesa_transaction",
        resource_id=rec.id,
        detail=f"receipt={rec.mpesa_receipt}; conversation_id={rec.conversation_id}; status=verification_pending",
    )
    db.commit()
    db.refresh(rec)
    return serialize_mpesa_tx(rec)


def _flag_mismatch(
    db: Session,
    *,
    business_id: str,
    rec: MpesaTransaction | None,
    matched_tx: BusinessTransaction | None,
    receipt: str,
    reason: str,
    raw_body: dict,
) -> None:
    if rec:
        rec.verification_status = "mismatch_flagged"
        rec.mismatch_reason = reason
        rec.raw_payload_json = json.dumps(raw_body, default=str)
    if matched_tx:
        matched_tx.verification_status = "mismatch_flagged"
    db.add(
        Notification(
            business_id=business_id,
            channel="in_app",
            category="mpesa_mismatch",
            title=f"M-Pesa verification mismatch: {receipt}",
            body=reason,
            severity="critical",
        )
    )
    db.add(SecurityEvent(event_type="mpesa_callback_mismatch", detail=f"business={business_id}; {reason}"))
    db.commit()


def process_mpesa_provider_webhook(db: Session, payload, raw_body: dict) -> dict:
    """Validates a trusted gateway-signed callback against business, receipt, ConversationID, and exact amount.

    - Duplicate verified callbacks with identical amount return idempotently without re-mutating.
    - Mismatched ConversationID or amount is REJECTED (HTTP 409) and flagged as mismatch_flagged.
    """
    business = db.get(Business, payload.business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found.")

    set_tenant_context(db, business.id)

    receipt = payload.mpesa_receipt.strip().upper()
    rec = (
        db.query(MpesaTransaction)
        .filter_by(business_id=business.id, mpesa_receipt=receipt)
        .first()
    )
    matched_tx = None
    if rec and rec.matched_transaction_id:
        matched_tx = db.query(BusinessTransaction).filter_by(
            id=rec.matched_transaction_id, business_id=business.id
        ).first()
    if not matched_tx:
        matched_tx = (
            db.query(BusinessTransaction)
            .filter_by(business_id=business.id, mpesa_reference=receipt)
            .first()
        )

    # Idempotent handling of duplicate verified callbacks
    if rec and rec.verification_status == "provider_verified":
        if rec.amount_minor == payload.amount_minor:
            out = serialize_mpesa_tx(rec)
            out["idempotent_duplicate"] = True
            return out
        reason = f"Duplicate callback amount mismatch: verified={rec.amount_minor} vs callback={payload.amount_minor}"
        db.add(SecurityEvent(event_type="mpesa_callback_amount_mismatch", detail=f"business={business.id}; receipt={receipt}; {reason}"))
        db.commit()
        raise HTTPException(status_code=409, detail=reason)

    # Validate Daraja ConversationID correlation when present
    incoming_conv = (getattr(payload, "conversation_id", "") or "").strip()
    if rec and rec.conversation_id and incoming_conv and incoming_conv != rec.conversation_id:
        reason = f"ConversationID mismatch for {receipt}: expected {rec.conversation_id}, got {incoming_conv}."
        _flag_mismatch(db, business_id=business.id, rec=rec, matched_tx=matched_tx, receipt=receipt, reason=reason, raw_body=raw_body)
        raise HTTPException(status_code=409, detail=reason)

    # Enforce exact consistency against existing M-Pesa record & matched BusinessTransaction
    expected_minor = None
    if rec is not None and rec.amount_minor != payload.amount_minor:
        expected_minor = rec.amount_minor
    elif matched_tx is not None and matched_tx.amount_minor != payload.amount_minor:
        expected_minor = matched_tx.amount_minor

    if expected_minor is not None:
        reason = (
            f"Amount mismatch for M-Pesa receipt {receipt}: shop recorded {expected_minor} minor units, "
            f"provider callback reported {payload.amount_minor} minor units."
        )
        _flag_mismatch(db, business_id=business.id, rec=rec, matched_tx=matched_tx, receipt=receipt, reason=reason, raw_body=raw_body)
        raise HTTPException(status_code=409, detail=reason)

    now = datetime.now(timezone.utc)
    if rec:
        rec.verification_status = "provider_verified"
        rec.verified_at = now
        rec.mismatch_reason = ""
        rec.phone_number = payload.phone_number or rec.phone_number
        rec.payer_name = payload.payer_name or rec.payer_name
        rec.raw_payload_json = json.dumps(raw_body, default=str)
    else:
        rec = MpesaTransaction(
            business_id=business.id,
            mpesa_receipt=receipt,
            phone_number=payload.phone_number,
            payer_name=payload.payer_name,
            amount_minor=payload.amount_minor,
            tx_type=payload.tx_type,
            verification_status="provider_verified",
            verified_at=now,
            raw_payload_json=json.dumps(raw_body, default=str),
            transacted_at=now,
        )
        db.add(rec)
        db.flush()

    if matched_tx:
        matched_tx.verification_status = "provider_verified"
        rec.matched_transaction_id = matched_tx.id

    db.commit()
    db.refresh(rec)
    out = serialize_mpesa_tx(rec)
    out["idempotent_duplicate"] = False
    return out


def process_daraja_native_status_callback(db: Session, raw_body: dict) -> dict:
    """Processes Safaricom Daraja's native TransactionStatusQuery ResultURL callback payload.

    Resolves owning tenant via narrow PostgreSQL SECURITY DEFINER function using Daraja's ConversationID /
    OriginatorConversationID, verifies ResultCode == 0, receipt match, and exact amount match before upgrading.
    """
    result = raw_body.get("Result")
    if not isinstance(result, dict):
        raise HTTPException(status_code=422, detail="Invalid Safaricom Daraja Result payload.")

    conv_id = str(result.get("ConversationID", "")).strip()
    orig_conv_id = str(result.get("OriginatorConversationID", "")).strip()
    lookup_key = conv_id or orig_conv_id
    if not lookup_key:
        raise HTTPException(status_code=422, detail="Missing Daraja ConversationID / OriginatorConversationID.")

    business_id = resolve_mpesa_conversation_business_id(db, lookup_key)
    if not business_id and orig_conv_id and orig_conv_id != lookup_key:
        business_id = resolve_mpesa_conversation_business_id(db, orig_conv_id)
    if not business_id:
        raise HTTPException(status_code=404, detail="No pending M-Pesa verification matches this ConversationID.")

    set_tenant_context(db, business_id)

    rec = (
        db.query(MpesaTransaction)
        .filter(
            MpesaTransaction.business_id == business_id,
            (MpesaTransaction.conversation_id == conv_id)
            | (MpesaTransaction.originator_conversation_id == orig_conv_id),
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Pending M-Pesa transaction not found for ConversationID.")

    matched_tx = None
    if rec.matched_transaction_id:
        matched_tx = db.query(BusinessTransaction).filter_by(id=rec.matched_transaction_id, business_id=business_id).first()

    # Extract ResultParameters list
    params_map = {}
    rp = (result.get("ResultParameters") or {}).get("ResultParameter") or []
    if isinstance(rp, list):
        for item in rp:
            if isinstance(item, dict) and "Key" in item:
                params_map[str(item["Key"])] = item.get("Value")

    result_code = int(result.get("ResultCode", -1))
    if result_code != 0:
        reason = str(result.get("ResultDesc") or f"Daraja query failed with ResultCode={result_code}")
        _flag_mismatch(db, business_id=business_id, rec=rec, matched_tx=matched_tx, receipt=rec.mpesa_receipt, reason=reason, raw_body=raw_body)
        return {**serialize_mpesa_tx(rec), "result_code": result_code}

    reported_receipt = str(params_map.get("ReceiptNo") or result.get("TransactionID") or "").strip().upper()
    if reported_receipt and reported_receipt != rec.mpesa_receipt:
        reason = f"Receipt mismatch in Daraja callback: expected {rec.mpesa_receipt}, received {reported_receipt}."
        _flag_mismatch(db, business_id=business_id, rec=rec, matched_tx=matched_tx, receipt=rec.mpesa_receipt, reason=reason, raw_body=raw_body)
        raise HTTPException(status_code=409, detail=reason)

    raw_amount = params_map.get("Amount")
    if raw_amount is None:
        raise HTTPException(status_code=422, detail="Daraja callback missing Amount parameter.")
    reported_minor = int(round(float(raw_amount) * 100))

    # Idempotent replay if already verified with identical amount
    if rec.verification_status == "provider_verified":
        if rec.amount_minor == reported_minor:
            return {**serialize_mpesa_tx(rec), "idempotent_duplicate": True}
        raise HTTPException(status_code=409, detail="Conflicting replay amount on already-verified M-Pesa receipt.")

    if reported_minor != rec.amount_minor or (matched_tx and matched_tx.amount_minor != reported_minor):
        reason = f"Amount mismatch in Daraja callback for {rec.mpesa_receipt}: recorded {rec.amount_minor}, Daraja reported {reported_minor}."
        _flag_mismatch(db, business_id=business_id, rec=rec, matched_tx=matched_tx, receipt=rec.mpesa_receipt, reason=reason, raw_body=raw_body)
        raise HTTPException(status_code=409, detail=reason)

    now = datetime.now(timezone.utc)
    rec.verification_status = "provider_verified"
    rec.verified_at = now
    rec.mismatch_reason = ""
    rec.raw_payload_json = json.dumps(raw_body, default=str)
    if matched_tx:
        matched_tx.verification_status = "provider_verified"
    db.commit()
    db.refresh(rec)
    return {**serialize_mpesa_tx(rec), "idempotent_duplicate": False}
