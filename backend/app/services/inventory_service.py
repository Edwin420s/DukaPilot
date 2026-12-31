from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.entities import Business, Product, StockMovement, Supplier
from app.services.audit_service import record_audit
from app.services.ledger_service import get_system_account, post_balanced_entry


def serialize_product(p: Product) -> dict:
    margin_minor = p.selling_price_minor - p.purchase_cost_minor
    margin_pct = round((margin_minor / p.selling_price_minor) * 100, 1) if p.selling_price_minor > 0 else 0.0
    stock_value_minor = p.quantity_on_hand * p.purchase_cost_minor
    retail_value_minor = p.quantity_on_hand * p.selling_price_minor
    return {
        "id": p.id,
        "name": p.name,
        "sku": p.sku,
        "barcode": p.barcode,
        "category": p.category,
        "unit": p.unit,
        "purchase_cost_minor": p.purchase_cost_minor,
        "selling_price_minor": p.selling_price_minor,
        "margin_minor": margin_minor,
        "margin_pct": margin_pct,
        "quantity_on_hand": p.quantity_on_hand,
        "low_stock_threshold": p.low_stock_threshold,
        "is_low_stock": p.quantity_on_hand <= p.low_stock_threshold,
        "stock_value_minor": stock_value_minor,
        "retail_value_minor": retail_value_minor,
        "is_active": p.is_active,
        "created_at": p.created_at.isoformat(),
    }


def apply_stock_change(
    db: Session,
    *,
    business: Business,
    product: Product,
    user_id: str,
    movement_type: str,
    quantity_delta: int,
    unit_cost_minor: int | None = None,
    supplier_id: str | None = None,
    transaction_id: str | None = None,
    movement_date: date | None = None,
    notes: str = "",
) -> tuple[StockMovement, int]:
    """Updates product quantity & weighted-average cost; returns (StockMovement, cost_of_movement_minor)."""
    eff_date = movement_date or datetime.now(timezone.utc).date()
    old_qty = product.quantity_on_hand
    old_cost = product.purchase_cost_minor
    new_qty = old_qty + quantity_delta

    if new_qty < 0 and not business.allow_negative_stock:
        raise HTTPException(
            status_code=422,
            detail=f"Not enough stock for '{product.name}'. Available: {old_qty} {product.unit}, requested reduction: {abs(quantity_delta)}.",
        )

    if quantity_delta > 0 and movement_type in ("purchase", "opening", "return_in"):
        in_cost = unit_cost_minor if unit_cost_minor is not None else old_cost
        if movement_type == "purchase" and in_cost > 0:
            base_qty = max(old_qty, 0)
            total_qty = base_qty + quantity_delta
            if total_qty > 0:
                weighted_avg = ((base_qty * old_cost) + (quantity_delta * in_cost)) // total_qty
                product.purchase_cost_minor = weighted_avg
        elif old_cost == 0 and in_cost > 0:
            product.purchase_cost_minor = in_cost
        effective_unit_cost = in_cost
    else:
        effective_unit_cost = unit_cost_minor if (unit_cost_minor is not None and unit_cost_minor > 0) else old_cost

    product.quantity_on_hand = new_qty
    total_cost = abs(quantity_delta) * effective_unit_cost

    mv = StockMovement(
        business_id=business.id,
        product_id=product.id,
        supplier_id=supplier_id,
        transaction_id=transaction_id,
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        unit_cost_minor=effective_unit_cost,
        total_cost_minor=total_cost,
        balance_after=new_qty,
        notes=notes[:300],
        movement_date=eff_date,
        created_by=user_id,
    )
    db.add(mv)
    db.flush()
    return mv, total_cost


