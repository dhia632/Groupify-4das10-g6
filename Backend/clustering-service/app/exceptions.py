"""Exceptions métier et gestionnaires d'erreurs au format Problem Details (RFC 9457)."""
import logging
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.clients.exceptions import ServiceDistantErreur

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_BASE_URI = "https://api.groupify.esprit.tn/problems"

_HTTP_TITLES: Dict[int, tuple[str, str]] = {
    400: ("bad-request", "Requête invalide"),
    401: ("unauthorized", "Non authentifié"),
    403: ("forbidden", "Accès interdit"),
    404: ("not-found", "Ressource introuvable"),
    405: ("method-not-allowed", "Méthode non autorisée"),
    409: ("conflict", "Conflit métier"),
    422: ("validation-error", "Erreur de validation"),
    500: ("internal-error", "Erreur interne du serveur"),
    502: ("bad-gateway", "Réponse invalide d'un service distant"),
    503: ("service-unavailable", "Service indisponible"),
}


class AppError(Exception):
    """Erreur métier générique convertie en réponse RFC 9457."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        title: Optional[str] = None,
        error_type: Optional[str] = None,
    ):
        self.status_code = status_code
        self.detail = detail
        default_slug, default_title = _HTTP_TITLES.get(
            status_code, ("error", "Erreur HTTP")
        )
        self.title = title or default_title
        self.error_type = error_type or f"{PROBLEM_BASE_URI}/{default_slug}"
        super().__init__(detail)


class RequeteInvalide(AppError):
    """Erreur 400 — paramètres ou état de requête invalides."""

    def __init__(self, detail: str):
        super().__init__(400, detail)


class RessourceNonTrouvee(AppError):
    """Erreur 404 — ressource demandée introuvable."""

    def __init__(self, detail: str):
        super().__init__(404, detail)


class ConflitMetier(AppError):
    """Erreur 409 — transition d'état ou opération impossible."""

    def __init__(self, detail: str):
        super().__init__(409, detail)


def build_problem_response(
    request: Request,
    status_code: int,
    detail: str,
    title: Optional[str] = None,
    error_type: Optional[str] = None,
    errors: Optional[List[Dict[str, Any]]] = None,
) -> JSONResponse:
    """Construit une réponse JSON conforme à RFC 9457."""
    default_slug, default_title = _HTTP_TITLES.get(
        status_code, ("error", "Erreur HTTP")
    )
    payload: Dict[str, Any] = {
        "type": error_type or f"{PROBLEM_BASE_URI}/{default_slug}",
        "title": title or default_title,
        "status": status_code,
        "detail": detail,
        "instance": request.url.path,
    }
    if errors:
        payload["errors"] = errors
    return JSONResponse(
        status_code=status_code,
        content=payload,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Enregistre tous les gestionnaires d'exceptions RFC 9457 sur l'application FastAPI."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return build_problem_response(
            request=request,
            status_code=exc.status_code,
            detail=exc.detail,
            title=exc.title,
            error_type=exc.error_type,
        )

    @app.exception_handler(ServiceDistantErreur)
    async def handle_remote_service_error(
        request: Request, exc: ServiceDistantErreur
    ) -> JSONResponse:
        logger.warning("Erreur service distant %s : %s", exc.service, exc.message)
        return build_problem_response(
            request=request,
            status_code=exc.status_code,
            detail=exc.message,
            title=_HTTP_TITLES.get(exc.status_code, ("", f"Erreur {exc.service}"))[1],
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = str(exc.detail) if exc.detail else "Une erreur HTTP est survenue."
        return build_problem_response(
            request=request,
            status_code=exc.status_code,
            detail=detail,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        field_errors = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            field_errors.append(
                {
                    "field": loc or "request",
                    "message": err.get("msg", "Valeur invalide"),
                }
            )
        return build_problem_response(
            request=request,
            status_code=400,
            detail="La requête contient des champs invalides ou manquants.",
            title="Requête invalide",
            error_type=f"{PROBLEM_BASE_URI}/bad-request",
            errors=field_errors,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Erreur interne non gérée sur %s", request.url.path)
        return build_problem_response(
            request=request,
            status_code=500,
            detail="Une erreur interne inattendue est survenue.",
        )
