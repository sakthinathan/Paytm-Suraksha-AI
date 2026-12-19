import hmac
import json
import logging
import time
import uuid

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.admin import router as admin_router
from app.api.ai import router as ai_router
from app.api.auth_roles import router as auth_roles_router
from app.api.consents import router as consents_router
from app.api.consumer import router as consumer_router
from app.api.events import router as events_router
from app.api.insurance import router as insurance_router
from app.api.invoices import router as invoices_router
from app.api.merchants import router as merchants_router
from app.api.simulations import router as simulations_router
from app.core.config import get_settings
from app.core.database import engine
from app.core.observability import RequestMetrics
from app.core.rate_limit import FixedWindowLimiter

settings = get_settings()


_SAFE_LOG_FIELDS = (
    "request_id",
    "method",
    "path",
    "status_code",
    "duration_ms",
    "error_type",
    "error_code",
    "http_status",
    "response_id",
    "model",
    "response_status",
    "output_item_types",
    "refusal",
    "incomplete_reason",
    "failure_category",
    "validation_error_fields",
    "schema_name",
    "exception_class",
    "safe_error",
    "provider",
    "fallback_used",
    "fallback_decision",
    "attempt_number",
    "validation_status",
    "consent_version",
)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                **{
                    key: getattr(record, key)
                    for key in _SAFE_LOG_FIELDS
                    if hasattr(record, key)
                },
            },
            ensure_ascii=False,
        )


handler = logging.StreamHandler()
handler.setFormatter(JsonLogFormatter())
root_logger = logging.getLogger()
root_logger.handlers = [handler]
root_logger.setLevel(settings.log_level.upper())
logger = logging.getLogger(__name__)
rate_limiter = FixedWindowLimiter()
request_metrics = RequestMetrics()
app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Hackathon prototype API; simulated flows only.",
    docs_url=None if settings.app_env.lower() == "production" else "/docs",
    redoc_url=None if settings.app_env.lower() == "production" else "/redoc",
    openapi_url=None if settings.app_env.lower() == "production" else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
app.include_router(auth_roles_router)
app.include_router(merchants_router)
app.include_router(consents_router)
app.include_router(events_router)
app.include_router(invoices_router)
app.include_router(insurance_router)
app.include_router(simulations_router)
app.include_router(ai_router)
app.include_router(consumer_router)
app.include_router(admin_router)


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unavailable")
    logger.error(
        "unhandled_application_error",
        extra={"request_id": request_id, "error_type": type(exc).__name__},
    )
    return JSONResponse(
        {"detail": "Internal server error"},
        status_code=500,
        headers={"X-Request-ID": request_id},
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", "")
    try:
        request_id = str(uuid.UUID(request_id))
    except (ValueError, AttributeError):
        request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    path = request.url.path
    if path.startswith("/api/v1/"):
        bucket = "auth" if path == "/api/v1/auth/profile" else "api"
        client = request.client.host if request.client else "unknown"
        limit = (
            settings.auth_rate_limit_per_minute
            if bucket == "auth"
            else settings.api_rate_limit_per_minute
        )
        allowed, retry_after = rate_limiter.allow(
            bucket, client, limit, settings.rate_limit_window_seconds
        )
        response = (
            await call_next(request)
            if allowed
            else JSONResponse(
                {"detail": "Too many requests. Try again later."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        )
    else:
        response = await call_next(request)
    duration = time.perf_counter() - started
    route = getattr(request.scope.get("route"), "path", "unmatched")
    status_code = response.status_code
    request_metrics.increment("requests", f"{request.method.lower()}_{status_code // 100}xx")
    request_metrics.observe_latency(route, duration)
    if status_code == 401 and path.startswith("/api/v1/"):
        request_metrics.increment("authentication_failures")
    if status_code >= 500 and path.startswith("/api/v1/"):
        request_metrics.increment("api_failures")
        if any(segment in path for segment in ("/invoices/", "/insurance/", "/simulations/")):
            request_metrics.increment("processing_failures")
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.app_env.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    logger.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": path,
            "status_code": status_code,
            "duration_ms": round(duration * 1000, 2),
        },
    )
    return response


@app.get("/internal/metrics", include_in_schema=False)
def metrics(authorization: str | None = Header(default=None)) -> Response:
    if not settings.metrics_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    expected = f"Bearer {settings.metrics_bearer_token}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Metrics authentication required")
    return Response(
        content=request_metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error("database_readiness_failed", extra={"error_type": type(exc).__name__})
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "connected"}
