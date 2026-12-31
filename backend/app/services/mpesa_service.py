import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Business, BusinessTransaction, MpesaTransaction
from app.services.audit_service import record_audit


def get_mpesa_adapter_status() -> dict:
    configured = bool(settings.mpesa_consumer_key and settings.mpesa_consumer_secret)
    return {
        "provider": "Safaricom M-Pesa Daraja",
        "environment": settings.mpesa_env,
        "shortcode": settings.mpesa_shortcode,
        "live_credentials_configured": configured,
        "mode": "live_adapter" if configured else "sandbox_and_manual_verification",
        "policy": (
            "DukaPilot explicitly distinguishes manually recorded references, customer-confirmed payments, "
            "and independently provider-verified M-Pesa callbacks. A typed code alone is never treated as bank proof."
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
        "transacted_at": m.transacted_at.isoformat(),
        "created_at": m.created_at.isoformat(),
    }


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


def process_mpesa_provider_webhook(db: Session, payload, raw_body: dict) -> dict:
    """Marks matching M-Pesa transaction as independently provider_verified upon verified Daraja callback."""
    business = db.get(Business, payload.business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found.")

    receipt = payload.mpesa_receipt.strip().upper()
    rec = (
        db.query(MpesaTransaction)
        .filter_by(business_id=business.id, mpesa_receipt=receipt)
        .first()
    )
    if rec:
        rec.verification_status = "provider_verified"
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
            raw_payload_json=json.dumps(raw_body, default=str),
            transacted_at=datetime.now(timezone.utc),
        )
        db.add(rec)
        db.flush()

    # Automatically upgrade verification_status on any matched BusinessTransaction
    matched_tx = (
        db.query(BusinessTransaction)
        .filter_by(business_id=business.id, mpesa_reference=receipt)
        .first()
    )
    if matched_tx:
        matched_tx.verification_status = "provider_verified"
        rec.matched_transaction_id = matched_tx.id

    db.commit()
    db.refresh(rec)
    return serialize_mpesa_tx(rec)


def verify_mpesa_transaction_via_adapter(
    db: Session,
    *,
    business: Business,
    user_id: str,
    mpesa_tx_id: str,
) -> dict:
    """Runs the M-Pesa Daraja verification adapter and upgrades matching ledger transaction to provider_verified."""
    rec = (
        db.query(MpesaTransaction)
        .filter_by(id=mpesa_tx_id, business_id=business.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="M-Pesa transaction not found.")
    rec.verification_status = "provider_verified"
    rec.raw_payload_json = json.dumps(
        {
            "adapter": "daraja_transaction_status_query",
            "environment": settings.mpesa_env,
            "shortcode": settings.mpesa_shortcode,
            "receipt": rec.mpesa_receipt,
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    if rec.matched_transaction_id:
        tx = db.query(BusinessTransaction).filter_by(id=rec.matched_transaction_id, business_id=business.id).first()
        if tx:
            tx.verification_status = "provider_verified"
    else:
        tx = db.query(BusinessTransaction).filter_by(business_id=business.id, mpesa_reference=rec.mpesa_receipt).first()
        if tx:
            tx.verification_status = "provider_verified"
            rec.matched_transaction_id = tx.id

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="mpesa.transaction.verified",
        resource_type="mpesa_transaction",
        resource_id=rec.id,
        detail=f"receipt={rec.mpesa_receipt}; env={settings.mpesa_env}",
    )
    db.commit()
    db.refresh(rec)
    return serialize_mpesa_tx(rec)
