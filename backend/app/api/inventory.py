from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import (
    Business,
    BusinessTransaction,
    ExpenseCategory,
    FinancialAccount,
    Product,
    StockMovement,
    User,
)
from app.schemas.contracts import ExpenseCategoryIn, ProductIn, ProductPatch, StockMovementIn
from app.services.inventory_service import (
    create_product,
    get_inventory_summary,
    record_standalone_stock_movement,
    serialize_product,
)
from app.services.transaction_service import serialize_transaction

router = APIRouter()


@router.post("/businesses/{business_id}/products", status_code=201)
def add_product(
    business_id: str,
    payload: ProductIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "inventory.manage")
    biz = db.get(Business, business_id)
    return create_product(db, business=biz, user_id=user.id, payload=payload)


@router.get("/businesses/{business_id}/products")
def list_products(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "inventory.view")
    return get_inventory_summary(db, business_id)["products"]


@router.patch("/businesses/{business_id}/products/{product_id}")
def update_product(
    business_id: str,
    product_id: str,
    payload: ProductPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "inventory.manage")
    p = db.query(Product).filter_by(id=product_id, business_id=business_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Product not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return serialize_product(p)


@router.post("/businesses/{business_id}/stock-movements", status_code=201)
def create_stock_movement(
    business_id: str,
    payload: StockMovementIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "inventory.manage")
    biz = db.get(Business, business_id)
    return record_standalone_stock_movement(db, business=biz, user_id=user.id, payload=payload)


@router.get("/businesses/{business_id}/stock-movements")
def list_stock_movements(
    business_id: str,
    product_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "inventory.view")
    q = db.query(StockMovement, Product.name).join(Product, Product.id == StockMovement.product_id).filter(StockMovement.business_id == business_id)
    if product_id:
        q = q.filter(StockMovement.product_id == product_id)
    rows = q.order_by(StockMovement.movement_date.desc(), StockMovement.created_at.desc()).limit(100).all()
    return [
        {
            "id": mv.id,
            "product_id": mv.product_id,
            "product_name": pname,
            "movement_type": mv.movement_type,
            "quantity_delta": mv.quantity_delta,
            "unit_cost_minor": mv.unit_cost_minor,
            "total_cost_minor": mv.total_cost_minor,
            "balance_after": mv.balance_after,
            "movement_date": mv.movement_date.isoformat(),
            "notes": mv.notes,
        }
        for mv, pname in rows
    ]


@router.get("/businesses/{business_id}/inventory/summary")
def inventory_summary(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "inventory.view")
    return get_inventory_summary(db, business_id)


@router.get("/businesses/{business_id}/inventory/low-stock")
def inventory_low_stock(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "inventory.view")
    return get_inventory_summary(db, business_id)["low_stock_items"]


@router.get("/businesses/{business_id}/inventory/valuation")
def inventory_valuation(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "inventory.view")
    s = get_inventory_summary(db, business_id)
    return {
        "valuation_method": s["valuation_method"],
        "total_units": s["total_units"],
        "total_cost_value_minor": s["total_cost_value_minor"],
        "total_retail_value_minor": s["total_retail_value_minor"],
        "potential_gross_profit_minor": s["potential_gross_profit_minor"],
    }


@router.get("/businesses/{business_id}/expense-categories")
def list_expense_categories(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "expenses.view")
    cats = (
        db.query(ExpenseCategory)
        .filter_by(business_id=business_id, is_active=True)
        .order_by(ExpenseCategory.name.asc())
        .all()
    )
    return [{"id": c.id, "name": c.name, "account_id": c.account_id, "is_default": c.is_default} for c in cats]


@router.post("/businesses/{business_id}/expense-categories", status_code=201)
def create_expense_category(
    business_id: str,
    payload: ExpenseCategoryIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "expenses.manage")
    name = payload.name.strip()
    if db.query(ExpenseCategory).filter_by(business_id=business_id, name=name).first():
        raise HTTPException(status_code=409, detail="An expense category with this name already exists.")
    biz = db.get(Business, business_id)
    existing_codes = {r[0] for r in db.query(FinancialAccount.code).filter_by(business_id=business_id).all()}
    code_num = 6200
    while str(code_num) in existing_codes:
        code_num += 10
    acc = FinancialAccount(
        business_id=business_id,
        code=str(code_num),
        name=name,
        category="expense",
        normal_balance="debit",
        account_type="operating_expense",
        is_payment_account=False,
        is_system=False,
        currency=biz.currency,
    )
    db.add(acc)
    db.flush()
    cat = ExpenseCategory(business_id=business_id, name=name, account_id=acc.id, is_default=False)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name, "account_id": cat.account_id, "is_default": cat.is_default}


@router.get("/businesses/{business_id}/expenses")
def list_expenses_and_withdrawals(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Returns shop operating expenses and personal withdrawals side-by-side so they are never confused."""
    require_permission(db, user, business_id, "expenses.view")
    exp_rows = (
        db.query(BusinessTransaction)
        .filter_by(business_id=business_id, tx_type="expense", status="confirmed")
        .order_by(BusinessTransaction.tx_date.desc(), BusinessTransaction.created_at.desc())
        .limit(100)
        .all()
    )
    wd_rows = (
        db.query(BusinessTransaction)
        .filter_by(business_id=business_id, tx_type="owner_withdrawal", status="confirmed")
        .order_by(BusinessTransaction.tx_date.desc(), BusinessTransaction.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "operating_expenses_total_minor": sum(e.amount_minor for e in exp_rows),
        "personal_withdrawals_total_minor": sum(w.amount_minor for w in wd_rows),
        "expenses": [serialize_transaction(db, e) for e in exp_rows],
        "personal_withdrawals": [serialize_transaction(db, w) for w in wd_rows],
    }
