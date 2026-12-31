from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import CASHIER_ALLOWED_TX_TYPES
from app.models.entities import (
    Business,
    BusinessTransaction,
    CreditSale,
    Customer,
    CustomerPayment,
    ExpenseCategory,
    FinancialAccount,
    MpesaTransaction,
    Product,
    StockMovement,
    Supplier,
    SupplierInvoice,
    SupplierPayment,
)
from app.services.audit_service import record_audit
from app.services.inventory_service import apply_stock_change
from app.services.ledger_service import (
    get_system_account,
    post_balanced_entry,
    reverse_journal_entry,
)


def _generate_ref(prefix: str, tx_date: date) -> str:
    stamp = datetime.now(timezone.utc).strftime("%H%M%S%f")[:10]
    return f"{prefix}-{tx_date.strftime('%Y%m%d')}-{stamp}"


def _resolve_payment_account(
    db: Session,
    business_id: str,
    account_id: str | None,
    payment_method: str,
) -> FinancialAccount:
    if account_id:
        acc = (
            db.query(FinancialAccount)
            .filter(FinancialAccount.id == account_id, FinancialAccount.business_id == business_id)
            .first()
        )
        if not acc:
            raise HTTPException(status_code=404, detail="Selected payment account was not found.")
        return acc

    code_map = {"cash": "1000", "mpesa": "1010", "bank": "1020"}
    return get_system_account(db, business_id, code_map.get(payment_method, "1000"))


def serialize_transaction(db: Session, tx: BusinessTransaction) -> dict:
    acc = db.get(FinancialAccount, tx.account_id) if tx.account_id else None
    c_acc = db.get(FinancialAccount, tx.counter_account_id) if tx.counter_account_id else None
    exp_cat = db.get(ExpenseCategory, tx.expense_category_id) if tx.expense_category_id else None
    cust = db.get(Customer, tx.customer_id) if tx.customer_id else None
    sup = db.get(Supplier, tx.supplier_id) if tx.supplier_id else None
    prod = db.get(Product, tx.product_id) if tx.product_id else None

    return {
        "id": tx.id,
        "reference": tx.reference,
        "tx_type": tx.tx_type,
        "amount_minor": tx.amount_minor,
        "currency": tx.currency,
        "tx_date": tx.tx_date.isoformat(),
        "payment_method": tx.payment_method,
        "account_id": tx.account_id,
        "account_name": acc.name if acc else None,
        "counter_account_id": tx.counter_account_id,
        "counter_account_name": c_acc.name if c_acc else None,
        "expense_category_id": tx.expense_category_id,
        "expense_category_name": exp_cat.name if exp_cat else None,
        "customer_id": tx.customer_id,
        "customer_name": cust.name if cust else None,
        "supplier_id": tx.supplier_id,
        "supplier_name": sup.name if sup else None,
        "product_id": tx.product_id,
        "product_name": prod.name if prod else None,
        "quantity": tx.quantity,
        "description": tx.description,
        "mpesa_reference": tx.mpesa_reference,
        "verification_status": tx.verification_status,
        "status": tx.status,
        "source": tx.source,
        "client_operation_id": tx.client_operation_id,
        "journal_entry_id": tx.journal_entry_id,
        "reversal_reason": tx.reversal_reason,
        "created_by": tx.created_by,
        "created_at": tx.created_at.isoformat(),
    }


