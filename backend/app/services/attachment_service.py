import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_signed_download_token
from app.models.entities import Attachment, Business, BusinessTransaction
from app.services.audit_service import record_audit

ALLOWED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB


async def save_receipt_attachment(
    db: Session,
    *,
    business: Business,
    user_id: str,
    file: UploadFile,
    transaction_id: str | None = None,
) -> dict:
    if transaction_id:
        tx = (
            db.query(BusinessTransaction)
            .filter_by(id=transaction_id, business_id=business.id)
            .first()
        )
        if not tx:
            raise HTTPException(status_code=404, detail="Transaction not found.")

    ctype = (file.content_type or "application/octet-stream").lower()
    if ctype not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail="Unsupported file type. Upload a JPG, PNG, WebP, or PDF receipt.",
        )

