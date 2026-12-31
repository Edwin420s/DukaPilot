from datetime import date

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, set_tenant_context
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
def get_transaction(business_id: str, tx_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "transactions.view")
    tx = db.query(BusinessTransaction).filter_by(id=tx_id, business_id=business_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    out = serialize_transaction(db, tx)
    atts = db.query(Attachment).filter_by(business_id=business_id, transaction_id=tx.id).all()
    out["attachments"] = [serialize_attachment(a) for a in atts]
    entry = db.get(JournalEntry, tx.journal_entry_id)
    if entry:
        acc_names = {
            a.id: f"{a.code} {a.name}"
            for a in db.query(FinancialAccount).filter_by(business_id=business_id).all()
        }
        out["journal_lines"] = [
            {
                "account_id": ln.account_id,
                "account_name": acc_names.get(ln.account_id, ln.account_id),
                "debit_minor": ln.debit_minor,
                "credit_minor": ln.credit_minor,
                "memo": ln.memo,
            }
            for ln in entry.lines
        ]
    return out


@router.post("/businesses/{business_id}/transactions/{tx_id}/reverse")
def reverse_transaction(
    business_id: str,
    tx_id: str,
    payload: ReverseIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "transactions.reverse")
    biz = db.get(Business, business_id)
    return reverse_business_transaction(db, business=biz, user_id=user.id, tx_id=tx_id, reason=payload.reason)


@router.post("/businesses/{business_id}/journal-entries", status_code=201)
def create_journal_entry(
    business_id: str,
    payload: JournalEntryIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "journal.post")
    entry = post_journal_entry(db, business_id, user.id, payload)
    return {
        "id": entry.id,
        "reference": entry.reference,
        "description": entry.description,
        "entry_date": entry.entry_date.isoformat(),
        "currency": entry.currency,
        "status": entry.status,
        "lines": [
            {
                "account_id": ln.account_id,
                "debit_minor": ln.debit_minor,
                "credit_minor": ln.credit_minor,
                "memo": ln.memo,
            }
            for ln in entry.lines
        ],
    }


@router.get("/businesses/{business_id}/journal-entries")
def list_journal_entries(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.view")
    entries = (
        db.query(JournalEntry)
        .filter_by(business_id=business_id)
        .order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
        .limit(100)
        .all()
    )
    acc_map = {
        a.id: f"{a.code} {a.name}"
        for a in db.query(FinancialAccount).filter_by(business_id=business_id).all()
    }
    return [
        {
            "id": e.id,
            "reference": e.reference,
            "description": e.description,
            "entry_date": e.entry_date.isoformat(),
            "currency": e.currency,
            "status": e.status,
            "source_type": e.source_type,
            "reverses_entry_id": e.reverses_entry_id,
            "reversed_by_entry_id": e.reversed_by_entry_id,
            "created_at": e.created_at.isoformat(),
            "lines": [
                {
                    "account_id": ln.account_id,
                    "account_name": acc_map.get(ln.account_id, ln.account_id),
                    "debit_minor": ln.debit_minor,
                    "credit_minor": ln.credit_minor,
                    "memo": ln.memo,
                }
                for ln in e.lines
            ],
        }
        for e in entries
    ]


@router.post("/businesses/{business_id}/journal-entries/{entry_id}/reverse")
def reverse_entry(
    business_id: str,
    entry_id: str,
    payload: ReverseIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "journal.post")
    rev = reverse_journal_entry(db, business_id=business_id, user_id=user.id, entry_id=entry_id, reason=payload.reason)
    return {"reversal_entry_id": rev.id, "reference": rev.reference, "status": rev.status}


@router.post("/businesses/{business_id}/reconciliations", status_code=201)
def create_reconciliation(
    business_id: str,
    payload: ReconciliationStartIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reconciliation.manage")
    biz = db.get(Business, business_id)
    return start_reconciliation(
        db,
        business=biz,
        user_id=user.id,
        account_id=payload.account_id,
        counted_balance_minor=payload.counted_balance_minor,
        reconciliation_date=payload.reconciliation_date,
        notes=payload.notes,
    )


@router.get("/businesses/{business_id}/reconciliations")
def list_reconciliations(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.view")
    rows = (
        db.query(Reconciliation)
        .filter_by(business_id=business_id)
        .order_by(Reconciliation.reconciliation_date.desc(), Reconciliation.created_at.desc())
        .limit(50)
        .all()
    )
    return [serialize_reconciliation(db, r) for r in rows]


@router.post("/businesses/{business_id}/reconciliations/{reconciliation_id}/complete")
def finish_reconciliation(
    business_id: str,
    reconciliation_id: str,
    payload: ReconciliationCompleteIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reconciliation.manage")
    biz = db.get(Business, business_id)
    return complete_reconciliation(
        db,
        business=biz,
        user_id=user.id,
        reconciliation_id=reconciliation_id,
        notes=payload.notes,
        post_adjustment=payload.post_adjustment,
    )


@router.post("/businesses/{business_id}/attachments", status_code=201)
async def upload_attachment(
    business_id: str,
    file: UploadFile = File(...),
    transaction_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    return await save_receipt_attachment(db, business=biz, user_id=user.id, file=file, transaction_id=transaction_id)


@router.get("/attachments/{attachment_id}/download")
def download_attachment(attachment_id: str, token: str = Query(...), db: Session = Depends(get_db)):
    claims = verify_signed_download_token(token)
    if claims.get("rid") != attachment_id:
        raise HTTPException(status_code=403, detail="Invalid download token.")
    bid = claims.get("bid")
    if not bid:
        raise HTTPException(status_code=403, detail="Invalid download token.")
    set_tenant_context(db, bid)
    att = db.query(Attachment).filter_by(id=attachment_id, business_id=bid).first()
    if not att:
        raise HTTPException(status_code=404, detail="Receipt file not found.")
    full_path = settings.storage_path / att.storage_key
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Stored file not available.")
    return FileResponse(path=str(full_path), media_type=att.content_type, filename=att.filename)
