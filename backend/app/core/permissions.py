from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import set_tenant_context
from app.models.entities import Membership, SecurityEvent, User

# Complete RBAC matrix enforced strictly on the backend
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {
        "business.view",
        "business.manage",
        "team.manage",
        "billing.manage",
        "accounts.view",
        "accounts.manage",
        "transactions.view",
        "transactions.create",
        "transactions.reverse",
        "journal.post",
        "reconciliation.manage",
        "customers.view",
        "customers.manage",
        "suppliers.view",
        "suppliers.manage",
        "inventory.view",
        "inventory.manage",
        "expenses.view",
        "expenses.manage",
        "analytics.view",
        "ai.ask",
        "reports.view",
        "reports.export",
        "imports.manage",
        "sync.execute",
        "mpesa.manage",
        "audit.view",
    },
    "manager": {
        "business.view",
        "business.manage",
        "accounts.view",
        "accounts.manage",
        "transactions.view",
        "transactions.create",
        "transactions.reverse",
        "journal.post",
        "reconciliation.manage",
        "customers.view",
        "customers.manage",
        "suppliers.view",
        "suppliers.manage",
        "inventory.view",
        "inventory.manage",
        "expenses.view",
        "expenses.manage",
        "analytics.view",
        "ai.ask",
        "reports.view",
        "reports.export",
        "imports.manage",
        "sync.execute",
        "mpesa.manage",
        "audit.view",
    },
    "cashier": {
        "business.view",
        "accounts.view",
        "transactions.view",
        "transactions.create",
        "customers.view",
        "customers.manage",
        "inventory.view",
        "expenses.view",
        "sync.execute",
    },
    "accountant": {
        "business.view",
        "accounts.view",
        "accounts.manage",
        "transactions.view",
        "transactions.reverse",
        "journal.post",
        "reconciliation.manage",
        "customers.view",
        "suppliers.view",
        "inventory.view",
        "expenses.view",
        "analytics.view",
        "ai.ask",
        "reports.view",
        "reports.export",
        "imports.manage",
        "audit.view",
    },
    "viewer": {
        "business.view",
        "accounts.view",
        "transactions.view",
        "customers.view",
        "suppliers.view",
        "inventory.view",
        "expenses.view",
        "analytics.view",
        "reports.view",
    },
}

CASHIER_ALLOWED_TX_TYPES = {"cash_sale", "credit_sale", "customer_payment", "expense"}


def require_permission(
    db: Session,
    user: User,
    business_id: str,
    permission: str,
) -> Membership:
    membership = (
        db.query(Membership)
        .filter(
            Membership.user_id == user.id,
            Membership.business_id == business_id,
            Membership.status == "active",
        )
        .first()
    )
    if not membership:
        db.add(
            SecurityEvent(
                user_id=user.id,
                event_type="cross_tenant_denied",
                detail=f"Attempted access to business_id={business_id} permission={permission}",
            )
        )
        db.commit()
        raise HTTPException(status_code=404, detail="Business not found")

    allowed = ROLE_PERMISSIONS.get(membership.role, set())
    if permission not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Your role ({membership.role}) does not have permission for this action.",
        )

    set_tenant_context(db, business_id)
    return membership


def require_platform_admin(user: User) -> User:
    if not user.is_platform_admin:
        raise HTTPException(status_code=403, detail="Platform administrator access required.")
    return user
