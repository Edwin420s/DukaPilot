import json

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# API / tenant-scoped engine ONLY.
# In PostgreSQL production, DATABASE_URL connects strictly as `dukapilot_app` (NOSUPERUSER NOBYPASSRLS).
# Privileged worker database access is structurally isolated in `app/workers/system_db.py`
# and never constructed inside `app/core/database.py` or exposed to API routes.
is_sqlite = settings.database_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine = create_engine(
    settings.database_url,
    future=True,
    pool_pre_ping=True,
    connect_args=connect_args,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def _apply_pg_tenant_var(connection, business_id: str | None) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        text("SELECT set_config('app.current_business_id', :bid, true)"),
        {"bid": business_id or ""},
    )


@event.listens_for(Session, "after_begin")
def _reapply_tenant_context_on_new_transaction(session: Session, _transaction, connection):
    """Re-establishes PostgreSQL transaction-local tenant context automatically after every commit/rollback."""
    if connection.dialect.name != "postgresql":
        return
    bid = session.info.get("tenant_business_id")
    _apply_pg_tenant_var(connection, bid)


def set_tenant_context(db: Session, business_id: str) -> None:
    """Pins tenant context on the session and applies it immediately to the active PostgreSQL transaction."""
    if not business_id:
        return
    db.info["tenant_business_id"] = business_id
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_business_id', :bid, true)"),
            {"bid": business_id},
        )


def clear_tenant_context(db: Session) -> None:
    """Clears tenant context on the session so subsequent queries fail closed under PostgreSQL RLS."""
    db.info.pop("tenant_business_id", None)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.current_business_id', '', true)"))


def resolve_billing_invoice_business_id(db: Session, invoice_number: str) -> str | None:
    """Narrowly resolves ONLY the owning business_id for an invoice number via SECURITY DEFINER function."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return db.execute(
            text("SELECT dukapilot_resolve_billing_invoice_business(:inv)"),
            {"inv": invoice_number},
        ).scalar()
    from app.models.entities import BillingInvoice

    row = db.query(BillingInvoice.business_id).filter_by(invoice_number=invoice_number).first()
    return row[0] if row else None


def resolve_billing_invoice_business_id_by_id(db: Session, invoice_id: str) -> str | None:
    """Narrowly resolves ONLY the owning business_id for an invoice UUID via SECURITY DEFINER function."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return db.execute(
            text("SELECT dukapilot_resolve_billing_invoice_business_by_id(:iid)"),
            {"iid": invoice_id},
        ).scalar()
    from app.models.entities import BillingInvoice

    row = db.query(BillingInvoice.business_id).filter_by(id=invoice_id).first()
    return row[0] if row else None


def resolve_mpesa_conversation_business_id(db: Session, conversation_id: str) -> str | None:
    """Narrowly resolves ONLY the owning business_id for a Daraja ConversationID via SECURITY DEFINER function."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return db.execute(
            text("SELECT dukapilot_resolve_mpesa_conversation_business(:cid)"),
            {"cid": conversation_id},
        ).scalar()
    from app.models.entities import MpesaTransaction

    row = (
        db.query(MpesaTransaction.business_id)
        .filter(
            (MpesaTransaction.conversation_id == conversation_id)
            | (MpesaTransaction.originator_conversation_id == conversation_id)
        )
        .first()
    )
    return row[0] if row else None


def fetch_platform_admin_metrics(db: Session) -> dict | None:
    """On PostgreSQL, reads strictly operational aggregate counts (zero ledger/customer data) via SECURITY DEFINER."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return None
    raw = db.execute(text("SELECT dukapilot_platform_admin_metrics()")).scalar()
    if isinstance(raw, str):
        return json.loads(raw)
    return raw if isinstance(raw, dict) else {}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.info.clear()
        db.close()
