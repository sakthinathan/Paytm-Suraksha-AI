import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.consents import router as consents_router
from app.api.events import router as events_router
from app.api.insurance import router as insurance_router
from app.api.invoices import router as invoices_router
from app.api.merchants import router as merchants_router
from app.api.simulations import router as simulations_router
from app.core.config import get_settings
from app.core.database import engine

settings = get_settings()
logging.basicConfig(
    level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
logger = logging.getLogger(__name__)
app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Hackathon prototype API; simulated flows only.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
app.include_router(merchants_router)
app.include_router(consents_router)
app.include_router(events_router)
app.include_router(invoices_router)
app.include_router(insurance_router)
app.include_router(simulations_router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "connected"}
