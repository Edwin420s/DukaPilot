from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, update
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
    """Updates product quantity & weighted-average cost atomically to prevent concurrent oversells or lost updates."""
    eff_date = movement_date or datetime.now(timezone.utc).date()
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        # Row-level lock on PostgreSQL serializes concurrent cashiers & restocks before reading cost/qty
        product = (
            db.query(Product)
            .filter(Product.id == product.id, Product.business_id == business.id)
            .with_for_update()
            .one()
        )
    else:
        db.refresh(product)

    old_qty = product.quantity_on_hand
    old_cost = product.purchase_cost_minor

    if quantity_delta > 0 and movement_type in ("purchase", "opening", "return_in"):
        in_cost = unit_cost_minor if unit_cost_minor is not None else old_cost
        new_cost = old_cost
        if movement_type == "purchase" and in_cost > 0:
            base_qty = max(old_qty, 0)
            total_qty = base_qty + quantity_delta
            if total_qty > 0:
                new_cost = ((base_qty * old_cost) + (quantity_delta * in_cost)) // total_qty
        elif old_cost == 0 and in_cost > 0:
            new_cost = in_cost
        effective_unit_cost = in_cost
        db.execute(
            update(Product)
            .where(Product.id == product.id, Product.business_id == business.id)
            .values(
                quantity_on_hand=Product.quantity_on_hand + quantity_delta,
                purchase_cost_minor=new_cost,
            )
        )
    else:
        effective_unit_cost = unit_cost_minor if (unit_cost_minor is not None and unit_cost_minor > 0) else old_cost
        stmt = (
            update(Product)
            .where(Product.id == product.id, Product.business_id == business.id)
            .values(quantity_on_hand=Product.quantity_on_hand + quantity_delta)
        )
        if quantity_delta < 0 and not business.allow_negative_stock:
            stmt = stmt.where(Product.quantity_on_hand + quantity_delta >= 0)
        res = db.execute(stmt)
        if res.rowcount == 0:
            db.refresh(product)
            raise HTTPException(
                status_code=422,
                detail=f"Not enough stock for '{product.name}'. Available: {product.quantity_on_hand} {product.unit}, requested reduction: {abs(quantity_delta)}.",
            )

    db.refresh(product)
    new_qty = product.quantity_on_hand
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


def create_product(db: Session, *, business: Business, user_id: str, payload) -> dict:
    product = Product(
        business_id=business.id,
        name=payload.name.strip(),
        sku=payload.sku.strip(),
        barcode=payload.barcode.strip(),
        category=payload.category.strip() or "General",
        unit=payload.unit.strip() or "pcs",
        purchase_cost_minor=payload.purchase_cost_minor,
        selling_price_minor=payload.selling_price_minor,
        quantity_on_hand=0,
        low_stock_threshold=payload.low_stock_threshold,
    )
    db.add(product)
    db.flush()

    if payload.quantity_on_hand > 0:
        mv, total_cost = apply_stock_change(
            db,
            business=business,
            product=product,
            user_id=user_id,
            movement_type="opening",
            quantity_delta=payload.quantity_on_hand,
            unit_cost_minor=payload.purchase_cost_minor,
            notes="Initial opening stock",
        )
        if total_cost > 0:
            inv_acc = get_system_account(db, business.id, "1200")
            cap_acc = get_system_account(db, business.id, "3000")
            post_balanced_entry(
                db,
                business_id=business.id,
                user_id=user_id,
                reference=f"INV-OPEN-{product.id[:8]}",
                description=f"Opening stock for {product.name} ({payload.quantity_on_hand} {product.unit})",
                currency=business.currency,
                lines=[
                    {"account_id": inv_acc.id, "debit_minor": total_cost, "credit_minor": 0, "memo": product.name},
                    {"account_id": cap_acc.id, "debit_minor": 0, "credit_minor": total_cost, "memo": "Opening inventory equity"},
                ],
                source_type="opening_balance",
                source_id=mv.id,
                commit=False,
            )

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="inventory.product.created",
        resource_type="product",
        resource_id=product.id,
        detail=f"name={product.name}; qty={product.quantity_on_hand}",
    )
    db.commit()
    db.refresh(product)
    return serialize_product(product)


def record_standalone_stock_movement(db: Session, *, business: Business, user_id: str, payload) -> dict:
    product = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.business_id == business.id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    if payload.supplier_id:
        sup = db.query(Supplier).filter_by(id=payload.supplier_id, business_id=business.id).first()
        if not sup:
            raise HTTPException(status_code=404, detail="Supplier not found.")

    mtype = payload.movement_type
    qty = payload.quantity
    if mtype in ("sale", "damaged", "return_out"):
        delta = -abs(qty)
    elif mtype in ("purchase", "return_in"):
        delta = abs(qty)
    else:
        delta = qty  # adjustment or transfer can be signed

    if delta == 0:
        raise HTTPException(status_code=422, detail="Quantity change cannot be zero.")

    mv, total_cost = apply_stock_change(
        db,
        business=business,
        product=product,
        user_id=user_id,
        movement_type=mtype,
        quantity_delta=delta,
        unit_cost_minor=payload.unit_cost_minor,
        supplier_id=payload.supplier_id,
        movement_date=payload.movement_date,
        notes=payload.notes or f"Stock {mtype}",
    )

    if total_cost > 0:
        inv_acc = get_system_account(db, business.id, "1200")
        adj_acc = get_system_account(db, business.id, "5100")
        if mtype == "purchase":
            pay_acc_id = payload.payment_account_id or get_system_account(db, business.id, "1000").id
            lines = [
                {"account_id": inv_acc.id, "debit_minor": total_cost, "credit_minor": 0, "memo": f"Stock purchase: {product.name}"},
                {"account_id": pay_acc_id, "debit_minor": 0, "credit_minor": total_cost, "memo": "Stock purchase payment"},
            ]
        elif delta < 0:
            # Damaged / negative adjustment / return_out reduces inventory asset
            lines = [
                {"account_id": adj_acc.id, "debit_minor": total_cost, "credit_minor": 0, "memo": f"Stock {mtype}: {product.name}"},
                {"account_id": inv_acc.id, "debit_minor": 0, "credit_minor": total_cost, "memo": product.name},
            ]
        else:
            lines = [
                {"account_id": inv_acc.id, "debit_minor": total_cost, "credit_minor": 0, "memo": f"Stock {mtype}: {product.name}"},
                {"account_id": adj_acc.id, "debit_minor": 0, "credit_minor": total_cost, "memo": product.name},
            ]
        post_balanced_entry(
            db,
            business_id=business.id,
            user_id=user_id,
            reference=f"STK-{mv.id[:8]}",
            description=f"Inventory {mtype}: {product.name} ({delta:+d} {product.unit})",
            currency=business.currency,
            lines=lines,
            entry_date=mv.movement_date,
            source_type="inventory_adjustment",
            source_id=mv.id,
            commit=False,
        )

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="inventory.movement.recorded",
        resource_type="stock_movement",
        resource_id=mv.id,
        detail=f"product={product.name}; type={mtype}; delta={delta}; balance_after={mv.balance_after}",
    )
    db.commit()
    return {
        "id": mv.id,
        "product_id": product.id,
        "product_name": product.name,
        "movement_type": mv.movement_type,
        "quantity_delta": mv.quantity_delta,
        "unit_cost_minor": mv.unit_cost_minor,
        "total_cost_minor": mv.total_cost_minor,
        "balance_after": mv.balance_after,
        "movement_date": mv.movement_date.isoformat(),
        "notes": mv.notes,
    }


def get_inventory_summary(db: Session, business_id: str, slow_days: int = 14) -> dict:
    products = (
        db.query(Product)
        .filter(Product.business_id == business_id, Product.is_active.is_(True))
        .order_by(Product.name.asc())
        .all()
    )
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=slow_days)
    recent_sales = dict(
        db.query(
            StockMovement.product_id,
            func.coalesce(func.sum(-StockMovement.quantity_delta), 0),
        )
        .filter(
            StockMovement.business_id == business_id,
            StockMovement.movement_type == "sale",
            StockMovement.movement_date >= cutoff,
        )
        .group_by(StockMovement.product_id)
        .all()
    )

    total_units = 0
    total_cost_minor = 0
    total_retail_minor = 0
    low_stock = []
    slow_moving = []
    items = []

    for p in products:
        sold_recent = int(recent_sales.get(p.id, 0))
        s = serialize_product(p)
        s["units_sold_recent"] = sold_recent
        s["is_slow_moving"] = p.quantity_on_hand > 0 and sold_recent == 0
        items.append(s)

        total_units += max(p.quantity_on_hand, 0)
        total_cost_minor += s["stock_value_minor"]
        total_retail_minor += s["retail_value_minor"]
        if s["is_low_stock"]:
            low_stock.append(s)
        if s["is_slow_moving"]:
            slow_moving.append(s)

    return {
        "valuation_method": "weighted_average",
        "product_count": len(products),
        "total_units": total_units,
        "total_cost_value_minor": total_cost_minor,
        "total_retail_value_minor": total_retail_minor,
        "potential_gross_profit_minor": total_retail_minor - total_cost_minor,
        "low_stock_count": len(low_stock),
        "slow_moving_count": len(slow_moving),
        "slow_moving_capital_minor": sum(x["stock_value_minor"] for x in slow_moving),
        "low_stock_items": low_stock,
        "slow_moving_items": slow_moving,
        "products": items,
    }
