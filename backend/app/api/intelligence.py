from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, ModelRun, Recommendation, User
from app.schemas.contracts import AiAskIn, RecommendationPatch, SimulateWhatIfIn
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
from app.services.ml_forecasting_service import (
    compute_cash_flow_forecast,
    get_cached_shop_intelligence_story,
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
def analytics_credit_risk(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return get_credit_risk_analytics(db, biz)


@router.get("/businesses/{business_id}/intelligence/story")
def intelligence_story(
    business_id: str,
    language: str = Query(default="en"),
    horizon_days: int = Query(default=14, ge=7, le=30),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    lang = "sw" if language.lower() == "sw" else "en"
    return get_cached_shop_intelligence_story(db, biz, language=lang, horizon_days=horizon_days)


@router.post("/businesses/{business_id}/intelligence/simulate")
def intelligence_simulate(
    business_id: str,
    payload: SimulateWhatIfIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return compute_cash_flow_forecast(
        db,
        biz,
        horizon_days=payload.horizon_days,
        planned_spend_minor=payload.planned_stock_spend_minor,
        expected_credit_collected_minor=payload.expected_credit_collected_minor,
    )


@router.get("/businesses/{business_id}/insights")
@router.get("/businesses/{business_id}/ai/recommendations")
def list_insights_and_recommendations(
    business_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return refresh_and_list_recommendations(db, biz)


@router.patch("/businesses/{business_id}/ai/recommendations/{rec_id}")
def update_recommendation(
    business_id: str,
    rec_id: str,
    payload: RecommendationPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    rec = db.query(Recommendation).filter_by(id=rec_id, business_id=business_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    rec.status = payload.status
    db.commit()
    db.refresh(rec)
    return serialize_recommendation(rec)


@router.post("/businesses/{business_id}/ai/ask")
def ai_ask(
    business_id: str,
    payload: AiAskIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "ai.ask")
    biz = db.get(Business, business_id)
    return ask_business_assistant(
        db,
        business=biz,
        user_id=user.id,
        question=payload.question,
        language=payload.language,
    )


@router.get("/businesses/{business_id}/ai/history")
def ai_history(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "ai.ask")
    runs = (
        db.query(ModelRun)
        .filter_by(business_id=business_id)
        .order_by(ModelRun.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "question": r.question,
            "answer": r.response_summary,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]
