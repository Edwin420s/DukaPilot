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


