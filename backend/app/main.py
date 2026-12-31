from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import logger
from app.core.middleware import RequestContextAndSecurityMiddleware
from app.models import entities  # noqa: F401
from app.services.demo_seed import ensure_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment in ("development", "test"):
        Base.metadata.create_all(bind=engine)
    if settings.seed_demo_on_startup and settings.environment == "development":
        db = SessionLocal()
        try:
            res = ensure_demo_data(db)
            logger.info("demo_seed_checked seeded=%s business_id=%s", res.get("seeded"), res.get("business_id"))
        except Exception as exc:
            logger.warning("demo_seed_skipped error=%s", exc)
        finally:
            db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="DukaPilot Business Financial Intelligence & Control Platform",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.add_middleware(RequestContextAndSecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-CSRF-Token", "X-Request-ID"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health/live")
def health_live():
    return {"status": "alive", "version": settings.app_version}


@app.get("/health/ready")
def health_ready():
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    return {"status": "ready"}
