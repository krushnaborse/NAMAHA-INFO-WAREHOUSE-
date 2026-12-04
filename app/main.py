"""FastAPI application entry point for NAMAHA Smart Order Scanner."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Order, User  # noqa: F401
from app.routers import auth, export, orders, pages, reports, scanner
from app.services.security import ensure_default_seller

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("namaha.app")

APP_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize schema and ensure single default seller account exists."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_default_seller(db)
    logger.info("NAMAHA Smart Order Scanner started.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
        return response

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(_request: Request, _exc: SQLAlchemyError):
        logger.error("Database operation failed.")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database connection error. Please retry shortly."},
        )

    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

    app.include_router(auth.router)
    app.include_router(orders.router)
    app.include_router(scanner.router)
    app.include_router(reports.router)
    app.include_router(export.router)
    app.include_router(pages.router)

    @app.get("/health", tags=["Health"])
    def health_check():
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            return {"status": "ok", "database": "connected"}
        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable",
            ) from exc

    return app


app = create_app()
