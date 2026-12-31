from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, ReportExport, User
from app.schemas.contracts import CsvImportCommitIn, ReportRequestIn
from app.services.import_service import CSV_TEMPLATES, commit_csv_import, preview_csv_import
from app.services.report_service import create_and_store_report_export, generate_report_data

router = APIRouter()

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
}


@router.get("/businesses/{business_id}/reports/live/{report_type}")
def get_live_report(
    business_id: str,
    report_type: str,
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reports.view")
    valid = {
        "daily_cash", "income_statement", "cash_flow", "balance_sheet", "trial_balance",
        "customer_debt", "supplier_payable", "inventory_valuation", "expense_report",
        "product_profitability", "reconciliation_report",
    }
    if report_type not in valid:
        raise HTTPException(status_code=404, detail="Unknown report type.")
    biz = db.get(Business, business_id)
    return generate_report_data(db, business=biz, report_type=report_type, period_start=period_start, period_end=period_end)


@router.post("/businesses/{business_id}/reports", status_code=201)
def request_report(
    business_id: str,
    payload: ReportRequestIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "reports.export")
    biz = db.get(Business, business_id)
    exp, report_data = create_and_store_report_export(
        db,
        business=biz,
        user_id=user.id,
        report_type=payload.report_type,
        export_format=payload.export_format,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    return {
        "id": exp.id,
        "report_type": exp.report_type,
        "export_format": exp.export_format,
        "period_start": exp.period_start.isoformat(),
        "period_end": exp.period_end.isoformat(),
        "status": exp.status,
        "download_url": f"/api/v1/businesses/{business_id}/reports/{exp.id}/download",
        "created_at": exp.created_at.isoformat(),
        "title": report_data["title"],
    }


@router.get("/businesses/{business_id}/reports")
def list_reports(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "reports.view")
    rows = (
        db.query(ReportExport)
        .filter_by(business_id=business_id)
        .order_by(ReportExport.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "export_format": r.export_format,
            "period_start": r.period_start.isoformat(),
            "period_end": r.period_end.isoformat(),
            "status": r.status,
            "download_url": f"/api/v1/businesses/{business_id}/reports/{r.id}/download",
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/businesses/{business_id}/reports/{report_id}")
def get_report_status(business_id: str, report_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "reports.view")
    r = db.query(ReportExport).filter_by(id=report_id, business_id=business_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report export not found.")
    return {
        "id": r.id,
        "report_type": r.report_type,
        "export_format": r.export_format,
        "status": r.status,
        "download_url": f"/api/v1/businesses/{business_id}/reports/{r.id}/download",
        "created_at": r.created_at.isoformat(),
    }


@router.get("/businesses/{business_id}/reports/{report_id}/download")
def download_report(business_id: str, report_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "reports.export")
    r = db.query(ReportExport).filter_by(id=report_id, business_id=business_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report export not found.")
    full_path = settings.storage_path / r.storage_key
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Export file is no longer available.")
    filename = f"dukapilot_{r.report_type}_{r.period_end}.{r.export_format}"
    return FileResponse(
        path=str(full_path),
        media_type=MEDIA_TYPES.get(r.export_format, "application/octet-stream"),
        filename=filename,
    )


@router.get("/imports/csv/templates/{import_type}")
def get_csv_template(import_type: str):
    if import_type not in CSV_TEMPLATES:
        raise HTTPException(status_code=404, detail="Template not found.")
    return Response(
        content=CSV_TEMPLATES[import_type],
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="dukapilot_{import_type}_template.csv"'},
    )


@router.post("/businesses/{business_id}/imports/csv/preview")
def csv_preview(
    business_id: str,
    payload: CsvImportCommitIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "imports.manage")
    return preview_csv_import(payload.import_type, payload.csv_content)


@router.post("/businesses/{business_id}/imports/csv/commit")
def csv_commit(
    business_id: str,
    payload: CsvImportCommitIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "imports.manage")
    biz = db.get(Business, business_id)
    return commit_csv_import(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        import_type=payload.import_type,
        csv_content=payload.csv_content,
        default_account_id=payload.default_account_id,
    )
