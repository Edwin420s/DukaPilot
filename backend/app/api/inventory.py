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
