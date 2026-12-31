from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import (
    Business,
    BusinessTransaction,
    Product,
    StockMovement,
    Supplier,
    SupplierInvoice,
    SupplierPayment,
)


def compute_supplier_summary(db: Session, business_id: str, supplier: Supplier) -> dict:
    today = datetime.now(timezone.utc).date()
    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.business_id == business_id,
            SupplierInvoice.supplier_id == supplier.id,
            SupplierInvoice.status != "reversed",
        )
        .all()
    )
    total_billed = sum(i.total_minor for i in invoices)
    total_paid = sum(i.paid_minor for i in invoices)
    outstanding = max(total_billed - total_paid, 0)
    overdue = sum(
        max(i.total_minor - i.paid_minor, 0)
        for i in invoices
        if i.status in ("unpaid", "partial") and i.due_date < today
    )
    next_due = min(
        (i.due_date for i in invoices if i.status in ("unpaid", "partial") and i.total_minor > i.paid_minor),
        default=None,
    )
    return {
        "id": supplier.id,
        "name": supplier.name,
        "phone": supplier.phone,
        "email": supplier.email,
        "category": supplier.category,
        "notes": supplier.notes,
        "total_billed_minor": total_billed,
        "total_paid_minor": total_paid,
        "outstanding_payable_minor": outstanding,
        "overdue_payable_minor": overdue,
        "is_overdue": overdue > 0,
        "next_due_date": next_due.isoformat() if next_due else None,
        "invoice_count": len(invoices),
        "created_at": supplier.created_at.isoformat(),
    }


def list_suppliers_with_balances(db: Session, business_id: str) -> list[dict]:
    suppliers = (
        db.query(Supplier)
        .filter(Supplier.business_id == business_id, Supplier.is_active.is_(True))
        .order_by(Supplier.name.asc())
        .all()
    )
    return [compute_supplier_summary(db, business_id, s) for s in suppliers]


def get_supplier_statement(db: Session, business: Business, supplier_id: str) -> dict:
    supplier = (
        db.query(Supplier)
        .filter(Supplier.id == supplier_id, Supplier.business_id == business.id)
        .first()
    )
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found.")

    today = datetime.now(timezone.utc).date()
    summary = compute_supplier_summary(db, business.id, supplier)
    invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.business_id == business.id, SupplierInvoice.supplier_id == supplier.id)
        .order_by(SupplierInvoice.due_date.asc())
        .all()
    )
    payments = (
        db.query(SupplierPayment)
        .filter(SupplierPayment.business_id == business.id, SupplierPayment.supplier_id == supplier.id)
        .order_by(SupplierPayment.payment_date.desc())
        .all()
    )

    lines = []
    for inv in invoices:
        if inv.status == "reversed":
            continue
        tx = db.get(BusinessTransaction, inv.transaction_id)
        lines.append({
            "date": tx.tx_date.isoformat() if tx else inv.created_at.date().isoformat(),
            "type": "invoice",
            "reference": inv.invoice_number,
            "description": inv.notes or "Supplier stock purchase",
            "billed_minor": inv.total_minor,
            "paid_minor": 0,
            "due_date": inv.due_date.isoformat(),
            "status": "overdue" if (inv.status in ("unpaid", "partial") and inv.due_date < today) else inv.status,
        })
    for p in payments:
        tx = db.get(BusinessTransaction, p.transaction_id)
        if tx and tx.status == "reversed":
            continue
        lines.append({
            "date": p.payment_date.isoformat(),
            "type": "payment",
            "reference": tx.reference if tx else p.id[:8],
            "description": p.notes or f"Payment ({p.payment_method})",
            "billed_minor": 0,
            "paid_minor": p.amount_minor,
            "payment_method": p.payment_method,
            "status": "confirmed",
        })

    lines.sort(key=lambda x: x["date"])
    running = 0
    for ln in lines:
        running += ln["billed_minor"] - ln["paid_minor"]
        ln["running_balance_minor"] = running

    return {
        "business_name": business.name,
        "currency": business.currency,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "supplier": summary,
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "total_minor": i.total_minor,
                "paid_minor": i.paid_minor,
                "balance_minor": max(i.total_minor - i.paid_minor, 0),
                "due_date": i.due_date.isoformat(),
                "is_overdue": i.due_date < today and i.total_minor > i.paid_minor,
                "status": i.status,
            }
            for i in invoices
            if i.status != "reversed"
        ],
        "statement_lines": lines,
    }


def get_supplier_price_comparisons(db: Session, business_id: str) -> list[dict]:
    """Compares unit purchase costs across suppliers for every product bought from suppliers."""
    rows = (
        db.query(StockMovement, Product.name, Supplier.name)
        .join(Product, Product.id == StockMovement.product_id)
        .join(Supplier, Supplier.id == StockMovement.supplier_id)
        .filter(
            StockMovement.business_id == business_id,
            StockMovement.movement_type == "purchase",
            StockMovement.supplier_id.isnot(None),
            StockMovement.unit_cost_minor > 0,
        )
        .order_by(StockMovement.movement_date.desc())
        .all()
    )
    by_product: dict[str, dict] = {}
    for mv, prod_name, sup_name in rows:
        entry = by_product.setdefault(
            mv.product_id,
            {"product_id": mv.product_id, "product_name": prod_name, "suppliers": {}},
        )
        if mv.supplier_id not in entry["suppliers"]:
            entry["suppliers"][mv.supplier_id] = {
                "supplier_id": mv.supplier_id,
                "supplier_name": sup_name,
                "latest_unit_cost_minor": mv.unit_cost_minor,
                "last_purchase_date": mv.movement_date.isoformat(),
                "min_unit_cost_minor": mv.unit_cost_minor,
                "max_unit_cost_minor": mv.unit_cost_minor,
                "purchase_count": 1,
            }
        else:
            s_info = entry["suppliers"][mv.supplier_id]
            s_info["min_unit_cost_minor"] = min(s_info["min_unit_cost_minor"], mv.unit_cost_minor)
            s_info["max_unit_cost_minor"] = max(s_info["max_unit_cost_minor"], mv.unit_cost_minor)
            s_info["purchase_count"] += 1

    comparisons = []
    for item in by_product.values():
        sup_list = sorted(item["suppliers"].values(), key=lambda x: x["latest_unit_cost_minor"])
        best_cost = sup_list[0]["latest_unit_cost_minor"] if sup_list else 0
        highest_cost = sup_list[-1]["latest_unit_cost_minor"] if sup_list else 0
        comparisons.append({
            "product_id": item["product_id"],
            "product_name": item["product_name"],
            "best_supplier_name": sup_list[0]["supplier_name"] if sup_list else "",
            "best_unit_cost_minor": best_cost,
            "potential_unit_saving_minor": max(highest_cost - best_cost, 0),
            "suppliers": sup_list,
        })
    return comparisons
