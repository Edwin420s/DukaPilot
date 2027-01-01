from fastapi import APIRouter

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.businesses import router as businesses_router
from app.api.customers import router as customers_router
from app.api.field_tools import router as field_tools_router
from app.api.finance import router as finance_router
from app.api.intelligence import router as intelligence_router
from app.api.inventory import router as inventory_router
from app.api.operations import router as operations_router
from app.api.reports import router as reports_router
from app.api.suppliers import router as suppliers_router

api_router = APIRouter()
api_router.include_router(auth_router, tags=["Identity & Public"])
api_router.include_router(field_tools_router, tags=["POS, Daily Close, Tax & Field Tools"])
api_router.include_router(businesses_router, tags=["Businesses & Team"])
api_router.include_router(finance_router, tags=["Finance & Ledger"])
api_router.include_router(customers_router, tags=["Customers & Credit"])
api_router.include_router(suppliers_router, tags=["Suppliers & Payables"])
api_router.include_router(inventory_router, tags=["Inventory & Expenses"])
api_router.include_router(intelligence_router, tags=["Analytics & Intelligence"])
api_router.include_router(reports_router, tags=["Reports & Imports"])
api_router.include_router(operations_router, tags=["Sync, M-Pesa, Billing & Audit"])
api_router.include_router(admin_router, tags=["Platform Admin"])
