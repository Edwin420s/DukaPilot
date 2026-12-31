from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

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


def _apply_pg_rls_vars(connection, business_id: str | None, bypass_rls: bool) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        text("SELECT set_config('app.bypass_rls', :bypass, true)"),
        {"bypass": "true" if bypass_rls else "false"},
    )
    connection.execute(
        text("SELECT set_config('app.current_business_id', :bid, true)"),
        {"bid": business_id or ""},
    )


@event.listens_for(Session, "after_begin")
def _reapply_tenant_context_on_new_transaction(session: Session, _transaction, connection):
    """Re-establishes PostgreSQL transaction-local RLS context automatically after every commit/rollback."""
    if connection.dialect.name != "postgresql":
        return
    bid = session.info.get("tenant_business_id")
    bypass = bool(session.info.get("rls_bypass", False))
    _apply_pg_rls_vars(connection, bid, bypass)


def set_tenant_context(db: Session, business_id: str) -> None:
    """Pins tenant context on the session and applies it immediately to the active PostgreSQL transaction."""
    if not business_id:
        return
    db.info["tenant_business_id"] = business_id
    db.info["rls_bypass"] = False
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.bypass_rls', 'false', true)"))
        db.execute(
            text("SELECT set_config('app.current_business_id', :bid, true)"),
            {"bid": business_id},
        )


def clear_tenant_context(db: Session) -> None:
    """Clears tenant context on the session so subsequent queries fail closed under PostgreSQL RLS."""
    db.info.pop("tenant_business_id", None)
    db.info["rls_bypass"] = False
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.bypass_rls', 'false', true)"))
        db.execute(text("SELECT set_config('app.current_business_id', '', true)"))


@contextmanager
def system_rls_bypass(db: Session):
    """Explicit, narrowly scoped bypass for privileged platform-admin, seed, webhook-lookup, and worker jobs."""
    prev_bypass = bool(db.info.get("rls_bypass", False))
    prev_bid = db.info.get("tenant_business_id")
    db.info["rls_bypass"] = True
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.bypass_rls', 'true', true)"))
    try:
        yield
    finally:
        db.info["rls_bypass"] = prev_bypass
        if prev_bid is not None:
            db.info["tenant_business_id"] = prev_bid
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.bypass_rls', :bypass, true)"),
                {"bypass": "true" if prev_bypass else "false"},
            )
            db.execute(
                text("SELECT set_config('app.current_business_id', :bid, true)"),
                {"bid": prev_bid or ""},
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.info.clear()
        db.close()
