from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, ModelRun, Recommendation, User
from app.schemas.contracts import AiAskIn, RecommendationPatch
from app.services.analytics_service import (
    compute_working_capital,
    get_cash_flow_trends,
    get_credit_risk_analytics,
    get_dashboard_overview,
    get_profitability_analytics,
)
from app.services.intelligence_service import (
    ask_business_assistant,
    refresh_and_list_recommendations,
    serialize_recommendation,
)

router = APIRouter()


@router.get("/businesses/{business_id}/analytics/dashboard")
def analytics_dashboard(
    business_id: str,
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return get_dashboard_overview(db, biz, period_start=period_start, period_end=period_end)


@router.get("/businesses/{business_id}/analytics/cash-flow")
def analytics_cash_flow(
    business_id: str,
    days: int = Query(default=14, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return get_cash_flow_trends(db, biz, days=days)


@router.get("/businesses/{business_id}/analytics/profitability")
def analytics_profitability(
    business_id: str,
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return get_profitability_analytics(db, biz, period_start=period_start, period_end=period_end)


@router.get("/businesses/{business_id}/analytics/working-capital")
def analytics_working_capital(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return compute_working_capital(db, biz)


@router.get("/businesses/{business_id}/analytics/credit-risk")
