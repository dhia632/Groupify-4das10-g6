"""Base SQLite jetable : les tests ne touchent jamais PostgreSQL ni RabbitMQ.

Les variables sont fixées avant l'import de `app` (un éventuel `.env` ne les remplace pas).
"""
import os
import tempfile

_dossier = tempfile.TemporaryDirectory(prefix="ml-tests-", ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_dossier.name}/tests.db".replace("\\", "/")
os.environ["GATEWAY_PUBLIC_URL"] = "http://localhost:8093"
os.environ["EUREKA_REGISTER_ENABLED"] = "false"
os.environ["AUTH_ENABLED"] = "false"
for _nom in (
    "RABBITMQ_URL",
    "RABBITMQ_EXCHANGE",
    "RABBITMQ_ROUTING_KEY_VALIDATED",
    "RABBITMQ_ROUTING_KEY_CREATED",
    "RABBITMQ_PROFILE_QUEUE_NAME",
    "RABBITMQ_CONSUMER_ENABLED",
    "RABBITMQ_PROFILE_CONSUMER_ENABLED",
):
    os.environ[_nom] = ""

import pytest  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(element, compiler, **kw):
    return "JSON"


@pytest.fixture(scope="session", autouse=True)
def _base_de_test():
    from app.database import Base, SessionLocal, engine
    from app.models import DemandeGroupement

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:  # test_security lit la demande n° 1
        db.add(DemandeGroupement(id=1, id_cours=1, id_enseignant=1, algorithme="KMEANS", etat="EN_ATTENTE"))
        db.commit()
    yield
    engine.dispose()
