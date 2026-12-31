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


