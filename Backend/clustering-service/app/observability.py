"""Observabilité du ML Clustering Engine : logs structurés JSON et X-Correlation-Id."""
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import sys
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app import config

CORRELATION_ID_HEADER = "X-Correlation-Id"
_correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")


def get_correlation_id() -> str:
    """Retourne l'identifiant de corrélation courant pour les appels sortants."""
    return _correlation_id_ctx.get()


class JsonLogFormatter(logging.Formatter):
    """Formateur de logs JSON lisible par tout outil de supervision (ELK, Loki, etc.)."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": config.EUREKA_APP_NAME,
            "logger": record.name,
            "correlationId": get_correlation_id(),
            "message": record.getMessage(),
        }
        for extra_key in ("method", "path", "statusCode", "durationMs"):
            if hasattr(record, extra_key):
                payload[extra_key] = getattr(record, extra_key)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure les logs applicatifs en JSON sur stdout (sans dupliquer les handlers)."""
    root = logging.getLogger()
    root.setLevel(level)

    # Évite de dupliquer les logs si l'application est rechargée
    if any(getattr(h, "_ml_json_handler", False) for h in root.handlers):
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    handler._ml_json_handler = True  # type: ignore[attr-defined]
    root.handlers.clear()
    root.addHandler(handler)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Propage ou génère X-Correlation-Id et journalise chaque requête HTTP en JSON."""

    async def dispatch(self, request: Request, call_next) -> Response:
        correlation_id = request.headers.get(CORRELATION_ID_HEADER) or str(uuid.uuid4())
        token = _correlation_id_ctx.set(correlation_id)
        start = time.perf_counter()
        logger = logging.getLogger("app.http")
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers[CORRELATION_ID_HEADER] = correlation_id
            logger.info(
                "HTTP request processed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "statusCode": response.status_code,
                    "durationMs": duration_ms,
                },
            )
            return response
        finally:
            _correlation_id_ctx.reset(token)
