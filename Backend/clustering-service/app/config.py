"""Configuration centralisée du ML Clustering Engine par variables d'environnement.

Règles :
  - Aucun secret ni mot de passe n'est codé en dur.
  - Les paramètres RabbitMQ et Keycloak restent vides par défaut tant que
    les contrats définitifs ne sont pas confirmés avec l'équipe.
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _get_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"La variable d'environnement {name} doit être un entier.") from exc
    if value < minimum:
        raise RuntimeError(f"La variable d'environnement {name} doit être >= {minimum}.")
    return value


def _get_float(name: str, default: float, minimum: float = 0.1) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"La variable d'environnement {name} doit être un nombre.") from exc
    if value < minimum:
        raise RuntimeError(f"La variable d'environnement {name} doit être >= {minimum}.")
    return value


# Base de données privée PostgreSQL (obligatoire, aucun défaut contenant un secret)
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Application & découverte Eureka
APP_VERSION = "1.0.0"
APP_PORT = _get_int("APP_PORT", 8086, minimum=1)
GATEWAY_PUBLIC_URL = os.getenv("GATEWAY_PUBLIC_URL", "http://localhost:8093").strip().rstrip("/")
EUREKA_SERVER = os.getenv("EUREKA_SERVER", "http://localhost:8761/eureka").strip()
EUREKA_APP_NAME = os.getenv("EUREKA_APP_NAME", "CLUSTERING-SERVICE").strip()
EUREKA_REGISTER_ENABLED = (
    os.getenv("EUREKA_REGISTER_ENABLED", "true").strip().lower() == "true"
)
EUREKA_INSTANCE_IP = os.getenv("EUREKA_INSTANCE_IP", "127.0.0.1").strip()
EUREKA_RENEWAL_INTERVAL_SECS = _get_int("EUREKA_RENEWAL_INTERVAL_SECS", 10, minimum=1)
EUREKA_DURATION_SECS = _get_int("EUREKA_DURATION_SECS", 30, minimum=5)
EUREKA_CACHE_SECONDS = _get_int("EUREKA_CACHE_SECONDS", 30, minimum=0)

# Communication REST avec Profiling Service
PROFILING_SERVICE_NAME = os.getenv("PROFILING_SERVICE_NAME", "PROFILING-SERVICE").strip()
PROFILING_TIMEOUT = _get_float("PROFILING_TIMEOUT", 3.0, minimum=0.1)
PROFILING_MAX_RETRIES = _get_int("PROFILING_MAX_RETRIES", 2, minimum=0)
PROFILING_PAGE_SIZE = _get_int("PROFILING_PAGE_SIZE", 50, minimum=1)
CB_FAILURE_THRESHOLD = _get_int("CB_FAILURE_THRESHOLD", 3, minimum=1)
CB_RECOVERY_TIMEOUT = _get_float("CB_RECOVERY_TIMEOUT", 15.0, minimum=0.1)

# RabbitMQ — EN ATTENTE DE CONFIRMATION D'ÉQUIPE (aucune valeur métier figée)
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "").strip()
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "").strip()
RABBITMQ_ROUTING_KEY_VALIDATED = os.getenv("RABBITMQ_ROUTING_KEY_VALIDATED", "").strip()
RABBITMQ_ROUTING_KEY_CREATED = os.getenv("RABBITMQ_ROUTING_KEY_CREATED", "").strip()
RABBITMQ_PUBLISH_TIMEOUT = _get_float("RABBITMQ_PUBLISH_TIMEOUT", 5.0, minimum=0.1)
OUTBOX_INTERVAL_SECS = _get_float("OUTBOX_INTERVAL_SECS", 10.0, minimum=0.1)
RABBITMQ_ROUTING_KEY_PROFILE_UPDATED = os.getenv("RABBITMQ_ROUTING_KEY_PROFILE_UPDATED", "").strip()
RABBITMQ_QUEUE_NAME = os.getenv("RABBITMQ_QUEUE_NAME", "").strip()
RABBITMQ_PROFILE_QUEUE_NAME = os.getenv("RABBITMQ_PROFILE_QUEUE_NAME", "").strip()
RABBITMQ_PREFETCH_COUNT = _get_int("RABBITMQ_PREFETCH_COUNT", 10, minimum=1)
RABBITMQ_DLQ_SUFFIX = os.getenv("RABBITMQ_DLQ_SUFFIX", ".dlq").strip() or ".dlq"
RABBITMQ_CONSUMER_ENABLED = (
    os.getenv("RABBITMQ_CONSUMER_ENABLED", "false").strip().lower() == "true"
)
RABBITMQ_PROFILE_CONSUMER_ENABLED = (
    os.getenv("RABBITMQ_PROFILE_CONSUMER_ENABLED", "false").strip().lower() == "true"
)

# Keycloak / Sécurité JWT — EN ATTENTE DE CONFIRMATION D'ÉQUIPE (aucun realm figé)
KEYCLOAK_ISSUER_URL = os.getenv("KEYCLOAK_ISSUER_URL", "").strip()
KEYCLOAK_JWKS_URL = os.getenv("KEYCLOAK_JWKS_URL", "").strip()
KEYCLOAK_AUDIENCE = os.getenv("KEYCLOAK_AUDIENCE", "").strip()
KEYCLOAK_ROLES_CLAIM = os.getenv("KEYCLOAK_ROLES_CLAIM", "").strip()
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "false").strip().lower() == "true"
