"""Tests unitaires RabbitMQ (mocks) : résilience, publication, DLQ, prefetch=10 et idempotence."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from app import config
from app.database import Base
from app.main import app
from app.messaging.consumer import process_incoming_message, setup_and_start_consumer
from app.messaging.events import build_groups_validated_event
from app.messaging.rabbitmq_manager import RabbitMQManager
from app.models import DemandeGroupement, EtudiantGroupe, EvenementTraite, GroupeCree


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "JSON"


@pytest.fixture()
def sqlite_session_factory():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    try:
        yield factory
    finally:
        engine.dispose()


def _fake_message(body_bytes: bytes):
    msg = SimpleNamespace(body=body_bytes)
    msg.ack = AsyncMock()
    msg.nack = AsyncMock()
    return msg


def test_build_groups_validated_event():
    demande = DemandeGroupement(
        id=10,
        id_cours=55,
        id_enseignant=1,
        algorithme="KMEANS",
        etat="VALIDE",
        version_modele="kmeans-stratified-v1",
        graine_aleatoire=42,
    )
    groupe = GroupeCree(id=1, numero_groupe=1, demande_id=10)
    groupe.etudiants = [
        EtudiantGroupe(id_etudiant="STU-1", cluster_id=3, affectation_manuelle=False)
    ]

    evt = build_groups_validated_event("custom.validated", demande, [groupe])
    assert evt["eventId"]
    assert evt["eventType"] == "custom.validated"
    assert evt["occurredAt"]
    assert evt["demande"]["id"] == 10
    assert evt["cours"]["idCours"] == 55
    assert len(evt["groupes"]) == 1
    assert evt["groupes"][0]["membres"][0]["idEtudiant"] == "STU-1"
    assert evt["membres"][0]["numeroGroupe"] == 1


def test_manager_non_configure_et_non_bloquant(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_URL", "")
    monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "")
    monkeypatch.setattr(config, "RABBITMQ_ROUTING_KEY_VALIDATED", "")

    mgr = RabbitMQManager()
    assert mgr.get_status() == "not_configured"
    assert asyncio.run(mgr.connect()) is False
    assert asyncio.run(mgr.publish_event("", {"eventId": "1"})) is False

    # Même si une URL est fournie mais que le broker est down, connect() ne lève pas d'exception
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://invalid:invalid@127.0.0.1:59999/")
    monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "test.topic")
    import app.messaging.rabbitmq_manager as rm_mod

    monkeypatch.setattr(rm_mod.aio_pika, "connect_robust", AsyncMock(side_effect=OSError("broker down")))
    assert asyncio.run(mgr.connect()) is False
    assert mgr.get_status() == "DOWN"


def test_publication_persistante_mockee(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "configured.exchange")
    monkeypatch.setattr(config, "RABBITMQ_ROUTING_KEY_VALIDATED", "configured.validated")

    mgr = RabbitMQManager()
    fake_exchange = AsyncMock()
    mgr._exchange = fake_exchange

    ok = asyncio.run(mgr.publish_event("configured.validated", {"eventId": "evt-1", "eventType": "configured.validated"}))
    assert ok is True
    fake_exchange.publish.assert_awaited_once()
    sent_msg = fake_exchange.publish.call_args.args[0]
    assert sent_msg.message_id == "evt-1"
    assert sent_msg.content_type == "application/json"
    assert fake_exchange.publish.call_args.kwargs["routing_key"] == "configured.validated"


def test_consommateur_desactive_par_defaut(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_CONSUMER_ENABLED", False)
    mgr = RabbitMQManager()
    assert asyncio.run(setup_and_start_consumer(mgr)) is False


def test_consommateur_declare_dlq_prefetch_10_et_ack_manuel(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_CONSUMER_ENABLED", True)
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://localhost:5672/")
    monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "team.exchange")
    monkeypatch.setattr(config, "RABBITMQ_QUEUE_NAME", "team.ml.queue")
    monkeypatch.setattr(config, "RABBITMQ_ROUTING_KEY_PROFILE_UPDATED", "team.profile.updated")
    monkeypatch.setattr(config, "RABBITMQ_PREFETCH_COUNT", 10)
    monkeypatch.setattr(config, "RABBITMQ_DLQ_SUFFIX", ".dlq")

    fake_queue = AsyncMock()
    fake_channel = AsyncMock()
    fake_channel.declare_queue = AsyncMock(side_effect=[AsyncMock(), fake_queue])
    mgr = RabbitMQManager()
    mgr._channel = fake_channel
    mgr._exchange = MagicMock()

    started = asyncio.run(setup_and_start_consumer(mgr))
    assert started is True
    fake_channel.set_qos.assert_awaited_once_with(prefetch_count=10)
    # 1er appel : DLQ ; 2e appel : queue principale avec x-dead-letter-routing-key
    assert fake_channel.declare_queue.await_count == 2
    dlq_call = fake_channel.declare_queue.await_args_list[0]
    main_call = fake_channel.declare_queue.await_args_list[1]
    assert dlq_call.args[0] == "team.ml.queue.dlq"
    assert main_call.kwargs["arguments"]["x-dead-letter-routing-key"] == "team.ml.queue.dlq"
    fake_queue.bind.assert_awaited_once()
    assert fake_queue.consume.call_args.kwargs["no_ack"] is False


def test_idempotence_et_rejet_dlq_du_consommateur(sqlite_session_factory):
    processed = []

    def handler(payload, db):
        processed.append(payload["eventId"])

    raw = json.dumps({"eventId": "evt-abc", "eventType": "test.updated"}).encode("utf-8")

    # 1ère livraison -> traité et enregistré
    m1 = _fake_message(raw)
    assert asyncio.run(process_incoming_message(m1, sqlite_session_factory, handler)) == "processed"
    m1.ack.assert_awaited_once()
    assert processed == ["evt-abc"]

    # 2e livraison identique -> doublon ignoré (idempotence), ACK direct
    m2 = _fake_message(raw)
    assert asyncio.run(process_incoming_message(m2, sqlite_session_factory, handler)) == "duplicate"
    m2.ack.assert_awaited_once()
    assert processed == ["evt-abc"]

    # Message invalide -> NACK requeue=False (DLQ)
    m_bad = _fake_message(b"not-json")
    assert asyncio.run(process_incoming_message(m_bad, sqlite_session_factory, handler)) == "rejected"
    m_bad.nack.assert_awaited_once_with(requeue=False)

    # Message sans eventId -> NACK requeue=False (DLQ)
    m_no_id = _fake_message(json.dumps({"eventType": "x"}).encode("utf-8"))
    assert asyncio.run(process_incoming_message(m_no_id, sqlite_session_factory, handler)) == "rejected"
    m_no_id.nack.assert_awaited_once_with(requeue=False)

    # Vérifie que la table d'idempotence contient exactement 1 ligne
    db = sqlite_session_factory()
    try:
        assert db.query(EvenementTraite).count() == 1
    finally:
        db.close()


def test_valider_publie_uniquement_si_configure(monkeypatch):
    import app.routers.groupement_router as gr_mod
    import app.services.demande_service as ds_mod
    from app.schemas.profile import ProfileResponseDTO

    publish_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(gr_mod.rabbitmq_manager, "publish_event", publish_mock)
    monkeypatch.setattr(
        ds_mod,
        "recuperer_tous_les_profils",
        lambda: [
            ProfileResponseDTO(id=1, student_id="V-1", gpa=15.0, status="COMPLETE", completion_rate=100),
            ProfileResponseDTO(id=2, student_id="V-2", gpa=11.0, status="IN_PROGRESS", completion_rate=25),
        ],
    )

    client = TestClient(app)
    created_id = None
    try:
        r_create = client.post("/api/clustering/demandes", json={"idCours": 88, "idEnseignant": 1, "nombreGroupes": 2})
        created_id = r_create.json()["id"]
        assert client.post(f"/api/clustering/demandes/{created_id}/executer").status_code == 202

        # RabbitMQ configuré (simulé) -> publication déclenchée après commit
        monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://localhost:5672/")
        monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "test.topic")
        monkeypatch.setattr(config, "RABBITMQ_ROUTING_KEY_VALIDATED", "test.validated")

        r_val = client.post(f"/api/clustering/demandes/{created_id}/valider")
        assert r_val.status_code == 200 and r_val.json()["etat"] == "VALIDE"
        publish_mock.assert_awaited_once()
        assert publish_mock.call_args.kwargs["routing_key"] == "test.validated"
        assert publish_mock.call_args.kwargs["payload"]["cours"]["idCours"] == 88
    finally:
        if created_id is not None:
            client.delete(f"/api/clustering/demandes/{created_id}")
