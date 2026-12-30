"""Enregistrement, heartbeat et désinscription Eureka pour CLUSTERING-SERVICE."""
import asyncio
import logging

import httpx
from py_eureka_client import eureka_client

from app import config

logger = logging.getLogger(__name__)

_initialized = False
_registered = False


def is_registered() -> bool:
    """Indique si l'instance est effectivement enregistrée dans Eureka."""
    return _registered


def _on_eureka_error(err_type: str, err: Exception) -> None:
    """Met à jour l'état local si un heartbeat ou enregistrement Eureka échoue."""
    global _registered
    _registered = False
    logger.warning("Erreur Eureka (%s) : %s", err_type, err)


async def _verify_registered(eureka_url: str, instance_id: str) -> bool:
    """Vérifie réellement auprès d'Eureka que l'instance apparaît bien."""
    url = f"{eureka_url}apps/{config.EUREKA_APP_NAME.upper()}/{instance_id}"
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(url, headers={"Accept": "application/json"})
            return resp.status_code == 200
    except httpx.HTTPError:
        return False


async def register_in_eureka() -> None:
    """Enregistre le service dans Eureka sans bloquer le démarrage en cas d'indisponibilité."""
    global _initialized, _registered

    if not config.EUREKA_REGISTER_ENABLED or not config.EUREKA_SERVER:
        logger.info("Enregistrement Eureka désactivé par configuration.")
        return

    eureka_url = config.EUREKA_SERVER.rstrip("/") + "/"
    base_url = f"http://{config.EUREKA_INSTANCE_IP}:{config.APP_PORT}"
    instance_id = f"{config.EUREKA_INSTANCE_IP}:{config.EUREKA_APP_NAME}:{config.APP_PORT}"

    try:
        await asyncio.wait_for(
            eureka_client.init_async(
                eureka_server=eureka_url,
                app_name=config.EUREKA_APP_NAME,
                instance_id=instance_id,
                instance_host=config.EUREKA_INSTANCE_IP,
                instance_ip=config.EUREKA_INSTANCE_IP,
                instance_port=config.APP_PORT,
                renewal_interval_in_secs=config.EUREKA_RENEWAL_INTERVAL_SECS,
                duration_in_secs=config.EUREKA_DURATION_SECS,
                home_page_url=f"{base_url}/",
                status_page_url=f"{base_url}/info",
                health_check_url=f"{base_url}/health",
                should_register=True,
                should_discover=False,
                strict_service_error_policy=False,
                on_error=_on_eureka_error,
            ),
            timeout=5.0,
        )
        _initialized = True
        _registered = await _verify_registered(eureka_url, instance_id)
        if _registered:
            logger.info(
                "Service enregistré dans Eureka (%s sur %s, heartbeat=%ss)",
                config.EUREKA_APP_NAME,
                eureka_url,
                config.EUREKA_RENEWAL_INTERVAL_SECS,
            )
        else:
            logger.warning(
                "Eureka indisponible au démarrage (%s) — le service continue et retentera en arrière-plan.",
                eureka_url,
            )
    except Exception as exc:
        _registered = False
        logger.warning(
            "Eureka indisponible au démarrage (%s) — le service continue de démarrer : %s",
            eureka_url,
            exc,
        )


async def deregister_from_eureka() -> None:
    """Désinscrit proprement l'instance d'Eureka lors de l'arrêt du service."""
    global _initialized, _registered
    if not _initialized:
        return
    try:
        await eureka_client.stop_async()
        if _registered:
            logger.info("Service désinscrit proprement d'Eureka (%s)", config.EUREKA_APP_NAME)
    except Exception as exc:
        logger.warning("Erreur lors de la désinscription Eureka : %s", exc)
    finally:
        _initialized = False
        _registered = False
