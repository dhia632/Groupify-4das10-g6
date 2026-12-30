"""Découverte dynamique des instances de microservices via Eureka."""
import random
import time

import httpx

from app import config
from app.clients.exceptions import (
    ReponseInvalide,
    ServiceIndisponible,
)
from app.observability import CORRELATION_ID_HEADER, get_correlation_id

# Cache local des adresses des microservices
_cache: dict[str, tuple[float, list[str]]] = {}


def _lire_registre(nom_service: str) -> list[str]:
    """Récupérer les instances UP disponibles depuis Eureka."""
    url = f"{config.EUREKA_SERVER.rstrip('/')}/apps/{nom_service.upper()}"

    try:
        reponse = httpx.get(
            url,
            headers={
                "Accept": "application/json",
                CORRELATION_ID_HEADER: get_correlation_id(),
            },
            timeout=config.PROFILING_TIMEOUT,
        )
    except httpx.HTTPError as e:
        raise ServiceIndisponible(
            nom_service,
            "Eureka est injoignable",
        ) from e

    if reponse.status_code == 404:
        raise ServiceIndisponible(
            nom_service,
            f"{nom_service} n'est pas enregistré dans Eureka",
        )

    if reponse.status_code != 200:
        raise ServiceIndisponible(
            nom_service,
            f"Eureka a répondu {reponse.status_code}",
        )

    try:
        instances = reponse.json()["application"]["instance"]
        if isinstance(instances, dict):
            instances = [instances]

        urls = [
            f"http://{instance['ipAddr']}:{instance['port']['$']}"
            for instance in instances
            if instance.get("status") == "UP"
        ]
    except (ValueError, KeyError, TypeError) as e:
        raise ReponseInvalide(
            "Eureka",
            "Réponse Eureka illisible",
        ) from e

    if not urls:
        raise ServiceIndisponible(
            nom_service,
            f"Aucune instance UP de {nom_service}",
        )

    return urls


def resoudre_url(nom_service: str) -> str:
    """Trouver une instance UP du microservice (avec cache TTL)."""
    cle = nom_service.upper()
    maintenant = time.time()

    if cle not in _cache or _cache[cle][0] < maintenant:
        urls = _lire_registre(nom_service)
        _cache[cle] = (maintenant + config.EUREKA_CACHE_SECONDS, urls)

    return random.choice(_cache[cle][1])


def invalider_cache(nom_service: str) -> None:
    """Supprimer le cache lorsqu'un appel échoue."""
    _cache.pop(nom_service.upper(), None)
