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

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=422, detail="Receipt file must be 5 MB or smaller.")

    ext = ALLOWED_CONTENT_TYPES[ctype]
    storage_key = f"receipts/{business.id}/{uuid.uuid4().hex}{ext}"
    full_path = settings.storage_path / storage_key
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(data)

    safe_name = Path(file.filename or f"receipt{ext}").name[:200]
    att = Attachment(
        business_id=business.id,
        transaction_id=transaction_id,
        filename=safe_name,
        content_type=ctype,
        size_bytes=len(data),
        storage_key=storage_key,
        uploaded_by=user_id,
    )
    db.add(att)
    db.flush()

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="attachment.uploaded",
        resource_type="attachment",
        resource_id=att.id,
        detail=f"filename={safe_name}; bytes={len(data)}",
    )
    db.commit()
    db.refresh(att)
    return serialize_attachment(att)


def serialize_attachment(att: Attachment) -> dict:
    token = create_signed_download_token(att.id, att.business_id, ttl_seconds=600)
    return {
        "id": att.id,
        "transaction_id": att.transaction_id,
        "filename": att.filename,
        "content_type": att.content_type,
        "size_bytes": att.size_bytes,
        "download_url": f"/api/v1/attachments/{att.id}/download?token={token}",
        "created_at": att.created_at.isoformat(),
    }
