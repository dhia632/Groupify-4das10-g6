"""Point d'entrée FastAPI du ML Clustering Engine."""
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from sqlalchemy import text

from app import config
from app.clients.eureka_registration import (
    deregister_from_eureka,
    register_in_eureka,
)
from app.clients.profiling_client import tester_communication
from app.database import Base, engine
from app.exceptions import register_exception_handlers
from app.messaging.consumer import setup_and_start_consumer
from app.messaging.profile_queue_consumer import setup_and_start_profile_queue_consumer
from app.messaging.rabbitmq_manager import rabbitmq_manager
from app.models import *  # noqa: F401,F403 — enregistre tous les modèles SQLAlchemy
from app.observability import CorrelationIdMiddleware, configure_logging
from app.routers import demande_router, groupement_router, health_router
from app.schemas.problem import ProblemDetail

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Démarrage de %s (version=%s, port=%s)",
        config.EUREKA_APP_NAME,
        config.APP_VERSION,
        config.APP_PORT,
    )
    # Création des tables PostgreSQL si elles n'existent pas encore
    Base.metadata.create_all(bind=engine)
    # Enregistrement non bloquant dans Eureka
    await register_in_eureka()
    # Connexion RabbitMQ non bloquante (ignorée tant que non configurée)
    await rabbitmq_manager.connect()
    await setup_and_start_consumer(rabbitmq_manager)
    await setup_and_start_profile_queue_consumer(rabbitmq_manager)

    yield

    # Fermeture propre RabbitMQ + désinscription Eureka
    await rabbitmq_manager.close()
    await deregister_from_eureka()
    logger.info("Arrêt propre de %s", config.EUREKA_APP_NAME)


openapi_tags = [
    {
        "name": "Observabilité",
        "description": "Endpoints `/health` et `/info` pour la supervision et Eureka.",
    },
    {
        "name": "Demandes de groupement",
        "description": "Création, liste et consultation des demandes de regroupement.",
    },
    {
        "name": "Groupes et résultats",
        "description": "Exécution du clustering, consultation des groupes/clusters/qualité, explication, déplacement manuel, validation et suppression.",
    },
    {
        "name": "Diagnostic",
        "description": "Endpoints techniques de vérification de disponibilité (conservés pour compatibilité).",
    },
]

app = FastAPI(
    title="ML Clustering Engine",
    description=(
        "Microservice Python/FastAPI de regroupement des étudiants pour la plateforme Groupify (AWD - ESPRIT). "
        "Les erreurs HTTP respectent le format Problem Details (RFC 9457, `application/problem+json`)."
    ),
    version=config.APP_VERSION,
    servers=[
        {"url": config.GATEWAY_PUBLIC_URL, "description": "API Gateway (recommandé)"},
    ],
    openapi_tags=openapi_tags,
    lifespan=lifespan,
)

app.add_middleware(CorrelationIdMiddleware)
register_exception_handlers(app)

app.include_router(health_router.router)
app.include_router(demande_router.router)
app.include_router(groupement_router.router)


@app.get("/", tags=["Diagnostic"], summary="Vérifier que le service répond")
def accueil():
    return {"message": "ML Clustering Engine fonctionne !"}


@app.get(
    "/test-db",
    tags=["Diagnostic"],
    summary="Tester la connexion PostgreSQL",
    responses={500: {"model": ProblemDetail, "description": "Erreur de connexion PostgreSQL"}},
)
def test_database():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"message": "Connexion PostgreSQL réussie !"}


@app.get(
    "/test-profiling",
    tags=["Diagnostic"],
    summary="Tester la communication REST avec Profiling via Eureka",
    responses={
        502: {"model": ProblemDetail, "description": "Réponse Eureka ou Profiling invalide"},
        503: {"model": ProblemDetail, "description": "Eureka ou Profiling indisponible"},
    },
)
def test_profiling():
    return {"message": tester_communication()}
