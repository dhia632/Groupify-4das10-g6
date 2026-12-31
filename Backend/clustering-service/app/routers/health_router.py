"""Endpoints d'observabilité : /health et /info."""
import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app import config
from app.clients.eureka_registration import is_registered
from app.database import SessionLocal, engine
from app.messaging.outbox import compter_en_attente
from app.messaging.rabbitmq_manager import rabbitmq_manager
from app.services.clustering_service import MODEL_VERSION

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Observabilité"])


@router.get(
    "/health",
    summary="Vérifier l'état de santé du service",
    description=(
        "Vérifie la connexion réelle à PostgreSQL. "
        "RabbitMQ apparaît comme `not_configured` tant que le contrat d'équipe n'est pas confirmé."
    ),
)
def health(response: Response):
    db_status = "UP"
    evenements_en_attente = None
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        with SessionLocal() as db:
            evenements_en_attente = compter_en_attente(db)
    except Exception as exc:
        db_status = "DOWN"
        logger.error("Health check PostgreSQL DOWN : %s", exc)

    rabbitmq_status = rabbitmq_manager.get_status()

    global_status = "UP" if db_status == "UP" else "DOWN"
    if global_status != "UP":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": global_status,
        "service": config.EUREKA_APP_NAME,
        "checks": {
            "postgresql": {"status": db_status},
            "rabbitmq": {"status": rabbitmq_status, "evenementsEnAttente": evenements_en_attente},
            "eureka": {"registered": is_registered()},
        },
    }


@router.get(
    "/info",
    summary="Obtenir les informations du service",
    description="Retourne le nom Eureka, la version du service, le port et la version du modèle K-Means.",
)
def info():
    return {
        "service": config.EUREKA_APP_NAME,
        "version": config.APP_VERSION,
        "port": config.APP_PORT,
        "modelVersion": MODEL_VERSION,
    }
