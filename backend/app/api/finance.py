from datetime import date

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.permissions import require_permission
from app.core.security import current_user, verify_signed_download_token
from app.models.entities import (
    Attachment,
    Business,
    BusinessTransaction,
    FinancialAccount,
    JournalEntry,
    Reconciliation,
    User,
)
from app.schemas.contracts import (
    AccountIn,
    JournalEntryIn,
    ReconciliationCompleteIn,
    ReconciliationStartIn,
    ReverseIn,
    TransactionIn,
)
from app.services.analytics_service import get_dashboard_overview
from app.services.attachment_service import save_receipt_attachment, serialize_attachment
from app.services.business_service import create_custom_payment_account
from app.services.ledger_service import compute_account_balances, post_journal_entry, reverse_journal_entry
from app.services.reconciliation_service import complete_reconciliation, serialize_reconciliation, start_reconciliation
from app.services.transaction_service import (
    record_business_transaction,
    reverse_business_transaction,
    serialize_transaction,
)

router = APIRouter()


@router.get("/businesses/{business_id}/accounts")
def list_accounts(
    business_id: str,
    payment_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "accounts.view")
    balances = compute_account_balances(db, business_id)
    if payment_only:
        balances = [b for b in balances if b["is_payment_account"]]
    return [
        {
            "id": b["account_id"],
            **b,
        }
        for b in balances
    ]


@router.post("/businesses/{business_id}/accounts", status_code=201)
def create_account(
    business_id: str,
    payload: AccountIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "accounts.manage")
    biz = db.get(Business, business_id)
    acc = create_custom_payment_account(
        db,
        business=biz,
        user=user,
        name=payload.name.strip(),
        account_type=payload.account_type,
        provider_name=payload.provider_name.strip(),
        account_ref=payload.account_ref.strip(),
        opening_balance_minor=payload.opening_balance_minor,
    )
    return {
        "id": acc.id,
        "code": acc.code,
        "name": acc.name,
        "account_type": acc.account_type,
        "category": acc.category,
        "normal_balance": acc.normal_balance,
        "is_payment_account": acc.is_payment_account,
        "provider_name": acc.provider_name,
        "account_ref": acc.account_ref,
        "currency": acc.currency,
        "balance_minor": acc.opening_balance_minor,
    }


@router.get("/businesses/{business_id}/overview")
def business_overview(
    business_id: str,
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return get_dashboard_overview(db, biz, period_start=period_start, period_end=period_end)


@router.post("/businesses/{business_id}/transactions", status_code=201)
def create_transaction(
    business_id: str,
    payload: TransactionIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)

    payload_dict = payload.model_dump(mode="json")
    cached = check_idempotency(db, business_id, "POST:/transactions", idempotency_key, payload_dict)
    if cached is not None:
        return cached

    tx = record_business_transaction(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        payload=payload,
        commit=False,
    )
    out = serialize_transaction(db, tx)
    store_idempotency(db, business_id, "POST:/transactions", idempotency_key, payload_dict, out, 201)
    db.commit()
    return out


@router.get("/businesses/{business_id}/transactions")
def list_transactions(
    business_id: str,
    tx_type: str | None = None,
    payment_method: str | None = None,
    status: str | None = None,
    search: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "transactions.view")
    q = db.query(BusinessTransaction).filter(BusinessTransaction.business_id == business_id)
    if tx_type:
        q = q.filter(BusinessTransaction.tx_type == tx_type)
    if payment_method:
        q = q.filter(BusinessTransaction.payment_method == payment_method)
    if status:
        q = q.filter(BusinessTransaction.status == status)
    if start_date:
        q = q.filter(BusinessTransaction.tx_date >= start_date)
    if end_date:
        q = q.filter(BusinessTransaction.tx_date <= end_date)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (BusinessTransaction.description.ilike(like))
            | (BusinessTransaction.reference.ilike(like))
            | (BusinessTransaction.mpesa_reference.ilike(like))
        )

    total = q.count()
    rows = q.order_by(BusinessTransaction.tx_date.desc(), BusinessTransaction.created_at.desc()).offset(offset).limit(limit).all()
    items = []
    for tx in rows:
        item = serialize_transaction(db, tx)
        atts = db.query(Attachment).filter_by(business_id=business_id, transaction_id=tx.id).all()
        item["attachments"] = [serialize_attachment(a) for a in atts]
        items.append(item)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/businesses/{business_id}/transactions/{tx_id}")
