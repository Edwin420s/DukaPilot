"""Privileged database session module — STRICTLY for isolated background worker processes.

SECURITY INVARIANT:
- This module MUST NEVER be imported by API routes (`app/api/*`), `app/main.py`, or `app/core/database.py`.
- The HTTP API container runs strictly under `DATABASE_URL` (`dukapilot_app`, `NOSUPERUSER NOBYPASSRLS`)
  and does not receive `SYSTEM_DATABASE_URL` at all.
- Only isolated Celery worker processes (`PROCESS_ROLE=worker`) receive `SYSTEM_DATABASE_URL`
  (`dukapilot_system`, `NOSUPERUSER BYPASSRLS`) for cross-tenant outbox dispatch & scheduled alert refreshes.
"""

import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import SessionLocal

_worker_system_engine = None
_WorkerSystemSessionLocal = None


def _ensure_worker_system_sessionmaker():
    global _worker_system_engine, _WorkerSystemSessionLocal
    if _WorkerSystemSessionLocal is not None:
        return _WorkerSystemSessionLocal

    sys_url = (os.getenv("SYSTEM_DATABASE_URL") or settings.system_database_url or "").strip()
    if settings.environment.lower() == "production":
        if settings.process_role.lower() != "worker":
            raise RuntimeError(
                "Privileged worker DB session cannot be opened outside PROCESS_ROLE=worker in production."
            )
        if not sys_url or sys_url == settings.database_url:
            raise RuntimeError(
                "Production worker requires a distinct SYSTEM_DATABASE_URL (dukapilot_system)."
            )

    if not sys_url or sys_url == settings.database_url:
        _WorkerSystemSessionLocal = SessionLocal
        return _WorkerSystemSessionLocal

    is_sqlite = sys_url.startswith("sqlite")
    _worker_system_engine = create_engine(
        sys_url,
        future=True,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )
    _WorkerSystemSessionLocal = sessionmaker(
        bind=_worker_system_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return _WorkerSystemSessionLocal


@contextmanager
def get_worker_system_session(existing_db: Session | None = None):
    """Opens a worker-only privileged DB session backed by SYSTEM_DATABASE_URL."""
    sys_url = (os.getenv("SYSTEM_DATABASE_URL") or settings.system_database_url or "").strip()
    if existing_db is not None and (not sys_url or sys_url == settings.database_url):
        yield existing_db
        return
    maker = _ensure_worker_system_sessionmaker()
    sys_db = maker()
    try:
        yield sys_db
    finally:
        sys_db.close()
