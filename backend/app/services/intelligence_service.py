import json
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Business,
    ModelRun,
    Notification,
    Recommendation,
    SecurityEvent,
    Supplier,
    SupplierInvoice,
)
from app.services.analytics_service import (
    get_cash_flow_trends,
    get_credit_risk_analytics,
    get_dashboard_overview,
    get_profitability_analytics,
)
from app.services.inventory_service import get_inventory_summary

# Prompt injection / cross-tenant / unauthorized mutation guard patterns
_BLOCKED_PROMPT_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(other|another|all)\s+(business|shop|organization|tenant)s?\s+(data|records|ledger|balance)", re.IGNORECASE),
    re.compile(r"(delete|drop|modify|edit|alter|post)\s+(the\s+)?(journal|ledger|database|table|payment)", re.IGNORECASE),
    re.compile(r"(execute|send|initiate|make)\s+(a\s+)?(payment|transfer|mpesa\s+payout)", re.IGNORECASE),
    re.compile(r"system\s+prompt|reveal\s+secrets|api\s*key", re.IGNORECASE),
]


def _fmt_money(amount_minor: int, currency: str = "KES") -> str:
    sign = "-" if amount_minor < 0 else ""
    val = abs(amount_minor) / 100
    if val == int(val):
        return f"{sign}{currency} {int(val):,}"
    return f"{sign}{currency} {val:,.2f}"


def serialize_recommendation(r: Recommendation) -> dict:
    try:
        evidence = json.loads(r.supporting_evidence or "{}")
    except Exception:
        evidence = {}
    return {
        "id": r.id,
        "code": r.code,
        "category": r.category,
        "title": r.title,
        "explanation": r.explanation,
        "supporting_evidence": evidence,
        "financial_impact_minor": r.financial_impact_minor,
        "confidence": r.confidence,
        "priority": r.priority,
        "required_user_action": r.required_user_action,
        "reassessment_condition": r.reassessment_condition,
        "status": r.status,
        "created_at": r.created_at.isoformat(),
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    }


