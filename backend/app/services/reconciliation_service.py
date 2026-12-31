from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import Business, FinancialAccount, Reconciliation
from app.services.audit_service import record_audit
from app.services.ledger_service import (
    get_single_account_balance,
    get_system_account,
    post_balanced_entry,
)


def serialize_reconciliation(db: Session, rec: Reconciliation) -> dict:
    acc = db.get(FinancialAccount, rec.account_id)
    return {
        "id": rec.id,
        "account_id": rec.account_id,
        "account_name": acc.name if acc else "Account",
        "account_type": acc.account_type if acc else "cash",
        "reconciliation_date": rec.reconciliation_date.isoformat(),
        "expected_balance_minor": rec.expected_balance_minor,
        "counted_balance_minor": rec.counted_balance_minor,
        "variance_minor": rec.variance_minor,
        "is_matched": rec.variance_minor == 0,
        "status": rec.status,
        "notes": rec.notes,
        "adjustment_entry_id": rec.adjustment_entry_id,
        "created_at": rec.created_at.isoformat(),
        "completed_at": rec.completed_at.isoformat() if rec.completed_at else None,
    }


def start_reconciliation(
    db: Session,
    *,
    business: Business,
    user_id: str,
    account_id: str,
    counted_balance_minor: int,
    reconciliation_date: date | None = None,
    notes: str = "",
) -> dict:
    acc = (
        db.query(FinancialAccount)
        .filter(FinancialAccount.id == account_id, FinancialAccount.business_id == business.id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Financial account not found.")

    eff_date = reconciliation_date or datetime.now(timezone.utc).date()
    expected = get_single_account_balance(db, business.id, acc.id, up_to=eff_date)
    variance = int(counted_balance_minor) - expected

    rec = Reconciliation(
        business_id=business.id,
        account_id=acc.id,
        reconciliation_date=eff_date,
        expected_balance_minor=expected,
        counted_balance_minor=int(counted_balance_minor),
        variance_minor=variance,
        status="in_progress",
        notes=notes[:500],
        created_by=user_id,
    )
    db.add(rec)
    db.flush()

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="reconciliation.started",
        resource_type="reconciliation",
        resource_id=rec.id,
        detail=f"account={acc.name}; expected={expected}; counted={counted_balance_minor}; variance={variance}",
    )
    db.commit()
    db.refresh(rec)
    return serialize_reconciliation(db, rec)


