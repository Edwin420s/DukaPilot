import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import Business, Customer, Supplier
from app.services.audit_service import record_audit
from app.services.inventory_service import create_product
from app.services.transaction_service import record_business_transaction

CSV_TEMPLATES = {
    "products": "name,sku,category,unit,purchase_cost,selling_price,quantity,low_stock_threshold\nJogoo Maize Flour 2kg,UNG-2KG,Staples,pkt,145,175,24,6\nFresh Fry Cooking Oil 1L,OIL-1L,Cooking,btl,290,340,18,5\n",
    "transactions": "date,type,amount,payment_method,description,mpesa_reference\n2026-12-30,cash_sale,4500,cash,Morning counter sales,\n2026-12-30,cash_sale,3200,mpesa,M-Pesa Till sales,SJL92K1M8P\n2026-12-30,expense,800,cash,Shop electricity tokens,\n2026-12-30,owner_withdrawal,1000,cash,Household groceries,\n",
    "customers": "name,phone,email,credit_limit,notes\nGrace Wanjiku,+254712345678,,5000,Regular estate customer\nDavid Ochieng,+254723456789,,8000,Pays every Friday\n",
    "suppliers": "name,phone,email,category,notes\nNairobi Wholesale Distributors,+254700112233,orders@nwd.co.ke,Groceries & Staples,Delivers Tuesdays & Fridays\n",
}


def _parse_minor(raw: str) -> int:
    clean = (raw or "").strip().replace(",", "").replace("KES", "").strip()
    if not clean:
        return 0
    try:
        dec = Decimal(clean)
        if dec < 0:
            raise ValueError("negative")
        return int((dec * 100).to_integral_value())
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid money amount: '{raw}'")


def preview_csv_import(import_type: str, csv_content: str) -> dict:
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="The CSV file appears to be empty or missing a header row.")

    headers = [h.strip().lower() for h in reader.fieldnames if h]
    valid_rows = []
    errors = []

    for idx, raw_row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        if not any(row.values()):
            continue
        row_errors = []
        parsed = {}

        try:
            if import_type == "products":
                name = row.get("name", "")
                if len(name) < 2:
                    row_errors.append("Missing product name")
                parsed = {
                    "name": name,
                    "sku": row.get("sku", ""),
                    "barcode": row.get("barcode", ""),
                    "category": row.get("category") or "General",
                    "unit": row.get("unit") or "pcs",
                    "purchase_cost_minor": _parse_minor(row.get("purchase_cost", "0")),
                    "selling_price_minor": _parse_minor(row.get("selling_price", "0")),
                    "quantity_on_hand": int(row.get("quantity") or 0),
                    "low_stock_threshold": int(row.get("low_stock_threshold") or 5),
                }
            elif import_type == "transactions":
                tx_type = row.get("type", "").lower()
                allowed_types = {"cash_sale", "expense", "stock_purchase", "owner_withdrawal", "owner_contribution", "other_income"}
                if tx_type not in allowed_types:
                    row_errors.append(f"Unsupported type '{tx_type}'. Use one of: {', '.join(sorted(allowed_types))}")
                amt_minor = _parse_minor(row.get("amount", "0"))
                if amt_minor <= 0:
                    row_errors.append("Amount must be greater than zero")
                dt_raw = row.get("date", "")
                tx_date = date.fromisoformat(dt_raw) if dt_raw else datetime.now(timezone.utc).date()
                pm = row.get("payment_method", "cash").lower() or "cash"
                if pm not in ("cash", "mpesa", "bank", "other"):
                    pm = "cash"
                parsed = {
                    "tx_date": tx_date.isoformat(),
                    "tx_type": tx_type,
                    "amount_minor": amt_minor,
                    "payment_method": pm,
                    "description": row.get("description") or f"Imported {tx_type.replace('_', ' ')}",
                    "mpesa_reference": row.get("mpesa_reference") or None,
                }
            elif import_type == "customers":
                name = row.get("name", "")
                if len(name) < 2:
                    row_errors.append("Missing customer name")
                parsed = {
                    "name": name,
                    "phone": row.get("phone", ""),
                    "email": row.get("email", ""),
                    "credit_limit_minor": _parse_minor(row.get("credit_limit", "0")),
                    "notes": row.get("notes", ""),
                }
            elif import_type == "suppliers":
                name = row.get("name", "")
                if len(name) < 2:
                    row_errors.append("Missing supplier name")
                parsed = {
                    "name": name,
                    "phone": row.get("phone", ""),
                    "email": row.get("email", ""),
                    "category": row.get("category") or "General Wholesale",
                    "notes": row.get("notes", ""),
                }
        except Exception as exc:
            row_errors.append(str(exc))

        if row_errors:
            errors.append({"row": idx, "errors": row_errors, "raw": row})
        else:
            valid_rows.append({"row": idx, "parsed": parsed})

    return {
        "import_type": import_type,
        "headers": headers,
        "total_rows": len(valid_rows) + len(errors),
        "valid_count": len(valid_rows),
        "error_count": len(errors),
        "preview_rows": valid_rows[:25],
        "errors": errors[:25],
    }


def commit_csv_import(
    db: Session,
    *,
    business: Business,
    user_id: str,
    user_role: str,
    import_type: str,
    csv_content: str,
    default_account_id: str | None = None,
) -> dict:
    preview = preview_csv_import(import_type, csv_content)
    if preview["valid_count"] == 0:
        raise HTTPException(
            status_code=422,
            detail="No valid rows found to import. Please fix the highlighted CSV errors first.",
        )

    # Re-parse all valid rows (preview truncates display at 25, commit handles all)
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    imported = 0
    skipped = 0
    errors = []

    for idx, raw_row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        if not any(row.values()):
            continue
        try:
            if import_type == "products":
                name = row.get("name", "")
                if len(name) < 2:
                    raise ValueError("Missing product name")
                payload = SimpleNamespace(
                    name=name,
                    sku=row.get("sku", ""),
                    barcode=row.get("barcode", ""),
                    category=row.get("category") or "General",
                    unit=row.get("unit") or "pcs",
                    purchase_cost_minor=_parse_minor(row.get("purchase_cost", "0")),
                    selling_price_minor=_parse_minor(row.get("selling_price", "0")),
                    quantity_on_hand=int(row.get("quantity") or 0),
                    low_stock_threshold=int(row.get("low_stock_threshold") or 5),
                )
                create_product(db, business=business, user_id=user_id, payload=payload)
                imported += 1

            elif import_type == "transactions":
                tx_type = row.get("type", "").lower()
                if tx_type not in {"cash_sale", "expense", "stock_purchase", "owner_withdrawal", "owner_contribution", "other_income"}:
                    raise ValueError(f"Unsupported type '{tx_type}'")
                amt_minor = _parse_minor(row.get("amount", "0"))
                if amt_minor <= 0:
                    raise ValueError("Amount must be > 0")
                tx_date = date.fromisoformat(row["date"]) if row.get("date") else datetime.now(timezone.utc).date()
                pm = row.get("payment_method", "cash").lower() or "cash"
                if pm not in ("cash", "mpesa", "bank", "other"):
                    pm = "cash"
                payload = SimpleNamespace(
                    tx_type=tx_type,
                    amount_minor=amt_minor,
                    tx_date=tx_date,
                    payment_method=pm,
                    account_id=default_account_id,
                    counter_account_id=None,
                    expense_category_id=None,
                    customer_id=None,
                    credit_sale_id=None,
                    supplier_id=None,
                    supplier_invoice_id=None,
                    product_id=None,
                    quantity=None,
                    unit_cost_minor=None,
                    due_date=None,
                    invoice_number=None,
                    mpesa_reference=row.get("mpesa_reference") or None,
                    verification_status="manually_recorded" if row.get("mpesa_reference") else "confirmed",
                    description=row.get("description") or f"CSV Import: {tx_type}",
                    reference=None,
                    source="csv_import",
                    client_operation_id=None,
                )
                record_business_transaction(
                    db,
                    business=business,
                    user_id=user_id,
                    user_role=user_role,
                    payload=payload,
                    commit=True,
                )
                imported += 1

            elif import_type == "customers":
                name = row.get("name", "")
                if len(name) < 2:
                    raise ValueError("Missing customer name")
                db.add(
                    Customer(
                        business_id=business.id,
                        name=name,
                        phone=row.get("phone", ""),
                        email=row.get("email", ""),
                        credit_limit_minor=_parse_minor(row.get("credit_limit", "0")),
                        notes=row.get("notes", ""),
                    )
                )
                db.commit()
                imported += 1

            elif import_type == "suppliers":
                name = row.get("name", "")
                if len(name) < 2:
                    raise ValueError("Missing supplier name")
                db.add(
                    Supplier(
                        business_id=business.id,
                        name=name,
                        phone=row.get("phone", ""),
                        email=row.get("email", ""),
                        category=row.get("category") or "General Wholesale",
                        notes=row.get("notes", ""),
                    )
                )
                db.commit()
                imported += 1
        except Exception as exc:
            db.rollback()
            skipped += 1
            errors.append({"row": idx, "error": str(exc)})

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="import.csv.committed",
        resource_type="csv_import",
        resource_id=business.id,
        detail=f"type={import_type}; imported={imported}; skipped={skipped}",
    )
    db.commit()
    return {
        "import_type": import_type,
        "imported_count": imported,
        "skipped_count": skipped,
        "errors": errors,
    }
