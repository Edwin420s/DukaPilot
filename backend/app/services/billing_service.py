import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import BillingInvoice, Business, Membership, Product, Subscription
from app.services.audit_service import record_audit

PLANS = {
    "free": {
        "code": "free",
        "name": "Free",
        "price_minor_monthly": 0,
        "currency": "KES",
        "tagline": "Essential daily money visibility for solo shopkeepers",
        "max_members": 1,
        "max_products": 50,
        "features": [
            "Daily cash & M-Pesa money summary",
            "Personal withdrawal separation",
            "Up to 50 products",
            "Basic reports & CSV export",
        ],
    },
    "starter": {
        "code": "starter",
        "name": "Starter",
        "price_minor_monthly": 19900,  # KES 199/month
        "currency": "KES",
        "tagline": "Complete cash tracking, shop expenses & customer credit book",
        "max_members": 2,
        "max_products": 300,
        "features": [
            "Everything in Free",
            "Full customer credit & repayment ledger",
            "Supplier payables & invoice tracking",
            "Daily cash reconciliation",
            "Up to 2 staff accounts",
        ],
    },
    "growth": {
        "code": "growth",
        "name": "Growth",
        "price_minor_monthly": 39900,  # KES 399/month
        "currency": "KES",
        "tagline": "Smart working-capital protection, advisor insights & reminders",
        "max_members": 5,
        "max_products": 2000,
        "features": [
            "Everything in Starter",
            "Working-capital safe restock engine",
            "Business Advisor insights & action plans",
            "PDF & Excel financial statements",
            "Customer debt reminders & offline sync",
            "Up to 5 team members with roles",
        ],
    },
    "business": {
        "code": "business",
        "name": "Business",
        "price_minor_monthly": 79900,  # KES 799/month
        "currency": "KES",
        "tagline": "Multi-shop controls, accountant access & full audit governance",
        "max_members": 25,
        "max_products": 10000,
        "features": [
            "Everything in Growth",
            "Unlimited shops under one owner account",
            "Dedicated Accountant & Manager permissions",
            "M-Pesa Daraja verification & CSV bulk imports",
            "Full audit history & priority support",
            "Up to 25 team members",
        ],
    },
}


