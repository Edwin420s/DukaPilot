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


def set_tenant_context(db: Session, business_id: str) -> None:
    """Set PostgreSQL session variable for Row-Level Security when running on PostgreSQL."""
    if not is_sqlite and business_id:
        db.execute(
            text("SELECT set_config('app.current_business_id', :bid, true)"),
            {"bid": business_id},
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
