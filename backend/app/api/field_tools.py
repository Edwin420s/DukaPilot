from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, User
from app.schemas.contracts import (
    DailyCloseSummarySendIn,
    MpesaSmsParseIn,
    MpesaStatementIn,
    PosCheckoutIn,
)
from app.services.field_tools_service import (
    build_suggested_supplier_orders,
    build_whatsapp_customer_reminder,
    checkout_pos_basket,
    commit_mpesa_statement_csv,
    compute_kenya_tax_summary,
    dispatch_daily_close_summary,
    generate_etims_csv,
    get_daily_close_summary,
    get_multi_branch_rollup,
    get_shop_goals_and_streaks,
    get_staff_accountability,
    parse_mpesa_sms,
    preview_mpesa_statement_csv,
)
from app.services.ml_forecasting_service import (
    backtest_cash_flow_forecast,
    compute_anonymous_peer_benchmark,
)

router = APIRouter()


@router.get("/businesses/rollup")
def multi_branch_rollup(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return get_multi_branch_rollup(db, user=user)


@router.post("/businesses/{business_id}/pos/checkout", status_code=201)
def pos_checkout(
    business_id: str,
    payload: PosCheckoutIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    payload_dict = payload.model_dump(mode="json")
    cached = check_idempotency(db, business_id, "POST:/pos/checkout", idempotency_key, payload_dict)
    if cached is not None:
        return cached
    out = checkout_pos_basket(db, business=biz, user_id=user.id, user_role=membership.role, payload=payload)
    store_idempotency(db, business_id, "POST:/pos/checkout", idempotency_key, payload_dict, out, 201)
    return out


@router.post("/businesses/{business_id}/mpesa/parse-sms")
def mpesa_parse_sms(
    business_id: str,
    payload: MpesaSmsParseIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    return parse_mpesa_sms(db, business=biz, sms_text=payload.sms_text)


@router.post("/businesses/{business_id}/mpesa/statement/preview")
def mpesa_statement_preview(
    business_id: str,
    payload: MpesaStatementIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    return preview_mpesa_statement_csv(db, business=biz, csv_content=payload.csv_content)


@router.post("/businesses/{business_id}/mpesa/statement/commit", status_code=201)
def mpesa_statement_commit(
    business_id: str,
    payload: MpesaStatementIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    return commit_mpesa_statement_csv(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        csv_content=payload.csv_content,
        account_id=payload.account_id,
    )


@router.get("/businesses/{business_id}/customers/{customer_id}/whatsapp-reminder")
def customer_whatsapp_reminder(
    business_id: str,
    customer_id: str,
    language: str = Query(default="en"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.view")
    biz = db.get(Business, business_id)
    return build_whatsapp_customer_reminder(
        db,
        business=biz,
        customer_id=customer_id,
        language="sw" if language.lower() == "sw" else "en",
    )


@router.get("/businesses/{business_id}/suppliers/suggested-orders")
def supplier_suggested_orders(
    business_id: str,
    language: str = Query(default="en"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "suppliers.view")
    biz = db.get(Business, business_id)
    return build_suggested_supplier_orders(
        db,
        business=biz,
        language="sw" if language.lower() == "sw" else "en",
    )


@router.get("/businesses/{business_id}/daily-close")
def daily_close_overview(
    business_id: str,
    language: str = Query(default="en"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return get_daily_close_summary(db, business=biz, language="sw" if language.lower() == "sw" else "en")


@router.post("/businesses/{business_id}/daily-close/send-summary")
def daily_close_send_summary(
    business_id: str,
    payload: DailyCloseSummarySendIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return dispatch_daily_close_summary(db, business=biz, user_id=user.id, payload=payload)


@router.get("/businesses/{business_id}/goals")
def shop_goals_and_streaks(
    business_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return get_shop_goals_and_streaks(db, business=biz)


@router.get("/businesses/{business_id}/team/accountability")
def team_accountability(
    business_id: str,
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return get_staff_accountability(db, business=biz, days=days)


@router.get("/businesses/{business_id}/tax/kenya-summary")
def kenya_tax_summary(
    business_id: str,
    year: int | None = Query(default=None, ge=2020, le=2040),
    month: int | None = Query(default=None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reports.view")
    biz = db.get(Business, business_id)
    return compute_kenya_tax_summary(db, business=biz, year=year, month=month)


@router.get("/businesses/{business_id}/tax/etims-export")
def kenya_etims_export(
    business_id: str,
    year: int | None = Query(default=None, ge=2020, le=2040),
    month: int | None = Query(default=None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reports.export")
    biz = db.get(Business, business_id)
    filename, csv_text = generate_etims_csv(db, business=biz, year=year, month=month)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/businesses/{business_id}/intelligence/backtest")
def intelligence_backtest(
    business_id: str,
    lookback_days: int = Query(default=30, ge=14, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return backtest_cash_flow_forecast(db, biz, lookback_days=lookback_days)


@router.get("/businesses/{business_id}/intelligence/benchmarks")
def intelligence_benchmarks(
    business_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "analytics.view")
    biz = db.get(Business, business_id)
    return compute_anonymous_peer_benchmark(db, biz)
