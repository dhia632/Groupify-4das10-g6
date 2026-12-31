"""Client REST HTTPX vers PROFILING-SERVICE via Eureka.

Garanties :
  - Découverte dynamique par nom Eureka (PROFILING-SERVICE).
  - Propagation de l'en-tête X-Correlation-Id.
  - Timeout configurable sur chaque appel.
  - Retries UNIQUEMENT sur les requêtes GET lors d'erreurs transitoires
    (timeout, erreur réseau, 500/502/503/504). Jamais sur POST/PUT/DELETE ou 404.
  - Circuit breaker en mémoire (CLOSED -> OPEN -> HALF_OPEN).
  - Validation stricte avec ProfileResponseDTO (aucun champ inventé).
  - Lecture complète de toutes les pages de GET /api/profiles.
"""
import logging
import time
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from app import config
from app.clients.circuit_breaker import CircuitBreaker
from app.clients.eureka_discovery import invalider_cache, resoudre_url
from app.clients.exceptions import (
    ReponseInvalide,
    RessourceIntrouvable,
    ServiceIndisponible,
)
from app.observability import CORRELATION_ID_HEADER, get_correlation_id
from app.schemas.profile import ProfileResponseDTO

logger = logging.getLogger(__name__)

MAX_PAGES_SAFETY_LIMIT = 200
_RETRYABLE_STATUS_CODES = {500, 502, 503, 504}

profiling_breaker = CircuitBreaker(
    name=config.PROFILING_SERVICE_NAME,
    failure_threshold=config.CB_FAILURE_THRESHOLD,
    recovery_timeout=config.CB_RECOVERY_TIMEOUT,
)


def _headers() -> Dict[str, str]:
    return {
        "Accept": "application/json",
        CORRELATION_ID_HEADER: get_correlation_id(),
    }


def _attendre_retry(path: str, raison: str, tentative: int, nb_tentatives: int) -> bool:
    """Applique le backoff exponentiel si une nouvelle tentative GET est autorisée."""
    if tentative >= nb_tentatives:
        return False
    logger.warning("%s (%s), tentative %s/%s", raison, path, tentative, nb_tentatives)
    time.sleep(0.15 * (2 ** (tentative - 1)))
    return True


def _get_avec_retry(
    path: str,
    params: Optional[Dict[str, Any]] = None,
) -> httpx.Response:
    """Exécute un GET idempotent avec timeout, retry contrôlé et circuit breaker."""
    service = config.PROFILING_SERVICE_NAME

    if not profiling_breaker.allow_request():
        raise ServiceIndisponible(
            service,
            f"Circuit breaker ouvert pour {service} : service temporairement indisponible.",
        )

    derniere_erreur: Optional[str] = None
    nb_tentatives = config.PROFILING_MAX_RETRIES + 1

    for tentative in range(1, nb_tentatives + 1):
        try:
            service_url = resoudre_url(service)
            url = f"{service_url.rstrip('/')}/{path.lstrip('/')}"
            response = httpx.get(
                url,
                params=params,
                headers=_headers(),
                timeout=config.PROFILING_TIMEOUT,
            )
        except ServiceIndisponible as exc:
            derniere_erreur = exc.message
            if _attendre_retry(path, exc.message, tentative, nb_tentatives):
                continue
            profiling_breaker.record_failure()
            raise
        except httpx.TimeoutException:
            derniere_erreur = "Délai de réponse dépassé"
            if _attendre_retry(path, "Timeout Profiling", tentative, nb_tentatives):
                continue
            profiling_breaker.record_failure()
            raise ServiceIndisponible(service, derniere_erreur)
        except httpx.RequestError:
            invalider_cache(service)
            derniere_erreur = "Impossible de contacter le service Profiling"
            if _attendre_retry(path, "Erreur réseau Profiling", tentative, nb_tentatives):
                continue
            profiling_breaker.record_failure()
            raise ServiceIndisponible(service, derniere_erreur)

        if response.status_code == 404:
            # Le service répond correctement : la ressource est simplement absente.
            profiling_breaker.record_success()
            raise RessourceIntrouvable(service, f"Ressource introuvable sur {path}")

        if response.status_code in _RETRYABLE_STATUS_CODES:
            derniere_erreur = f"Le service Profiling a répondu {response.status_code}"
            if _attendre_retry(
                path,
                f"Erreur transitoire Profiling ({response.status_code})",
                tentative,
                nb_tentatives,
            ):
                continue
            profiling_breaker.record_failure()
            raise ServiceIndisponible(service, derniere_erreur)

        if response.status_code != 200:
            raise ReponseInvalide(
                service,
                f"Réponse HTTP inattendue : {response.status_code}",
            )

        profiling_breaker.record_success()
        return response

    profiling_breaker.record_failure()
    raise ServiceIndisponible(service, derniere_erreur or "Profiling indisponible")


def _extraire_meta_pagination(payload: Any) -> tuple[list[Any], Optional[int], Optional[bool]]:
    """Supporte le format Spring Data Page classique et le format VIA_DTO (`page`)."""
    if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
        raise ReponseInvalide(
            config.PROFILING_SERVICE_NAME,
            "Réponse paginée invalide : champ 'content' manquant ou incorrect.",
        )

    content = payload["content"]
    total_pages: Optional[int] = None
    last: Optional[bool] = None

    if isinstance(payload.get("totalPages"), int):
        total_pages = payload["totalPages"]
    elif isinstance(payload.get("page"), dict) and isinstance(
        payload["page"].get("totalPages"), int
    ):
        total_pages = payload["page"]["totalPages"]

    if isinstance(payload.get("last"), bool):
        last = payload["last"]

    return content, total_pages, last


def recuperer_profil(student_id: str) -> ProfileResponseDTO:
    """Récupère et valide le profil d'un étudiant depuis PROFILING-SERVICE."""
    response = _get_avec_retry(f"/api/profiles/{student_id}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ReponseInvalide(
            config.PROFILING_SERVICE_NAME,
            "Le service Profiling a retourné un JSON invalide.",
        ) from exc

    try:
        return ProfileResponseDTO.model_validate(payload)
    except ValidationError as exc:
        raise ReponseInvalide(
            config.PROFILING_SERVICE_NAME,
            f"Le profil reçu ne respecte pas le contrat ProfileResponse : {exc.errors()}",
        ) from exc


def recuperer_profils_par_ids(student_ids: Sequence[str]) -> List[ProfileResponseDTO]:
    """Lit uniquement les profils demandés. Un seul identifiant inconnu -> 404 qui les cite tous."""
    profils: List[ProfileResponseDTO] = []
    inconnus: List[str] = []
    for student_id in student_ids:
        try:
            profil = recuperer_profil(quote(student_id, safe=""))
        except RessourceIntrouvable:
            inconnus.append(student_id)
            continue
        if profil.student_id != student_id:
            raise ReponseInvalide(
                config.PROFILING_SERVICE_NAME,
                f"Profil reçu '{profil.student_id}' au lieu de '{student_id}'.",
            )
        profils.append(profil)

    if inconnus:
        raise RessourceIntrouvable(
            config.PROFILING_SERVICE_NAME,
            f"Étudiant(s) inconnu(s) de Profiling : {', '.join(inconnus)}. Aucun groupe créé.",
        )
    return profils


def recuperer_tous_les_profils(page_size: Optional[int] = None) -> List[ProfileResponseDTO]:
    """Parcourt toutes les pages de GET /api/profiles et valide chaque profil."""
    size = page_size or config.PROFILING_PAGE_SIZE
    profils: List[ProfileResponseDTO] = []

    for page in range(MAX_PAGES_SAFETY_LIMIT):
        response = _get_avec_retry(
            "/api/profiles",
            params={"page": page, "size": size},
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise ReponseInvalide(
                config.PROFILING_SERVICE_NAME,
                "Le service Profiling a retourné un JSON invalide.",
            ) from exc

        content, total_pages, last = _extraire_meta_pagination(payload)
        for item in content:
            try:
                profils.append(ProfileResponseDTO.model_validate(item))
            except ValidationError as exc:
                raise ReponseInvalide(
                    config.PROFILING_SERVICE_NAME,
                    f"Profil invalide sur la page {page} : {exc.errors()}",
                ) from exc

        if last is True:
            break
        if total_pages is not None and page + 1 >= total_pages:
            break
        if not content:
            break
    else:
        raise ReponseInvalide(
            config.PROFILING_SERVICE_NAME,
            "Nombre maximal de pages dépassé lors de la lecture de /api/profiles.",
        )

    return profils


def tester_communication() -> str:
    """Vérifie la communication REST réelle vers /api/hello."""
    response = _get_avec_retry("/api/hello")
    return response.text
