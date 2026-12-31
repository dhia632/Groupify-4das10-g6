"""Tests unitaires du consommateur RabbitMQ `profileQueue` (mocks)."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from app import config
from app.database import Base
from app.messaging.profile_queue_consumer import (
    compute_idempotency_key,
    parse_profile_created_message,
    process_profile_queue_message,
    setup_and_start_profile_queue_consumer,
)
from app.messaging.rabbitmq_manager import RabbitMQManager
from app.models import EvenementTraite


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


def _fake_message(body_bytes: bytes, redelivered: bool = False, message_id: str | None = None):
    msg = SimpleNamespace(
        body=body_bytes,
        redelivered=redelivered,
        message_id=message_id,
    )
    msg.ack = AsyncMock()
    msg.nack = AsyncMock()
    return msg


def _fake_channel():
    ch = AsyncMock()
    ch.default_exchange = AsyncMock()
    ch.default_exchange.publish = AsyncMock()
    return ch


def test_parse_profile_created_message_valide_et_invalide():
    text, student_id = parse_profile_created_message("Nouveau profil créé : 2001".encode("utf-8"))
    assert text == "Nouveau profil créé : 2001"
    assert student_id == "2001"

    with pytest.raises(ValueError):
        parse_profile_created_message(b"")
    with pytest.raises(ValueError):
        parse_profile_created_message(b"\xff\xfe")
    with pytest.raises(ValueError):
        parse_profile_created_message("Message quelconque".encode("utf-8"))
    with pytest.raises(ValueError):
        parse_profile_created_message("Nouveau profil créé :   ".encode("utf-8"))


def test_consommateur_profile_queue_desactive_par_defaut(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_PROFILE_CONSUMER_ENABLED", False)
    mgr = RabbitMQManager()
    assert mgr.can_consume_profile_queue() is False
    assert asyncio.run(setup_and_start_profile_queue_consumer(mgr)) is False


def test_setup_declare_queue_durable_sans_arguments_conflictuels(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_PROFILE_CONSUMER_ENABLED", True)
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://localhost:5672/")
    monkeypatch.setattr(config, "RABBITMQ_PROFILE_QUEUE_NAME", "profileQueue")
    monkeypatch.setattr(config, "RABBITMQ_DLQ_SUFFIX", ".dlq")
    monkeypatch.setattr(config, "RABBITMQ_PREFETCH_COUNT", 10)

    fake_queue = AsyncMock()
    fake_channel = _fake_channel()
    fake_channel.declare_queue = AsyncMock(side_effect=[AsyncMock(), fake_queue])

    mgr = RabbitMQManager()
    mgr._channel = fake_channel

    assert asyncio.run(setup_and_start_profile_queue_consumer(mgr)) is True
    fake_channel.set_qos.assert_awaited_once_with(prefetch_count=10)
    assert fake_channel.declare_queue.await_count == 2
    assert fake_channel.declare_queue.await_args_list[0].args == ("profileQueue.dlq",)
    assert fake_channel.declare_queue.await_args_list[0].kwargs == {"durable": True}
    assert fake_channel.declare_queue.await_args_list[1].args == ("profileQueue",)
    assert fake_channel.declare_queue.await_args_list[1].kwargs == {"durable": True}
    assert fake_queue.consume.call_args.kwargs["no_ack"] is False


def test_message_valide_et_idempotence(sqlite_session_factory):
    channel = _fake_channel()
    raw = "Nouveau profil créé : 2001".encode("utf-8")

    m1 = _fake_message(raw)
    res1 = asyncio.run(
        process_profile_queue_message(m1, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory)
    )
    assert res1 == "processed"
    m1.ack.assert_awaited_once()
    channel.default_exchange.publish.assert_not_awaited()

    # Doublon -> ACK direct, aucune deuxième insertion
    m2 = _fake_message(raw)
    res2 = asyncio.run(
        process_profile_queue_message(m2, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory)
    )
    assert res2 == "duplicate"
    m2.ack.assert_awaited_once()

    db = sqlite_session_factory()
    try:
        rows = db.query(EvenementTraite).all()
        assert len(rows) == 1
        assert rows[0].event_id == compute_idempotency_key("Nouveau profil créé : 2001")
        assert rows[0].event_type == "profile.created.text"
    finally:
        db.close()


def test_message_invalide_confirme_en_dlq_avant_ack(sqlite_session_factory):
    channel = _fake_channel()
    bad = _fake_message(b"payload-invalide-sans-prefixe")

    res = asyncio.run(
        process_profile_queue_message(bad, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory)
    )
    assert res == "dlq"
    channel.default_exchange.publish.assert_awaited_once()
    assert channel.default_exchange.publish.call_args.kwargs["routing_key"] == "profileQueue.dlq"
    envelope = json.loads(channel.default_exchange.publish.call_args.args[0].body.decode("utf-8"))
    assert envelope["originalQueue"] == "profileQueue"
    assert envelope["rawBody"] == "payload-invalide-sans-prefixe"
    bad.ack.assert_awaited_once()
    bad.nack.assert_not_awaited()


def test_erreur_technique_une_redistribution_puis_dlq(sqlite_session_factory):
    channel = _fake_channel()
    raw = "Nouveau profil créé : 2002".encode("utf-8")

    def boom(student_id, db):
        raise RuntimeError("DB temporairement indisponible")

    # 1er essai (redelivered=False) -> requeue=True
    m1 = _fake_message(raw, redelivered=False)
    res1 = asyncio.run(
        process_profile_queue_message(
            m1, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory, on_profile_created=boom
        )
    )
    assert res1 == "requeued"
    m1.nack.assert_awaited_once_with(requeue=True)
    m1.ack.assert_not_awaited()
    channel.default_exchange.publish.assert_not_awaited()

    # 2e essai (redelivered=True) -> envoi DLQ confirmé puis ACK
    m2 = _fake_message(raw, redelivered=True)
    res2 = asyncio.run(
        process_profile_queue_message(
            m2, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory, on_profile_created=boom
        )
    )
    assert res2 == "dlq"
    channel.default_exchange.publish.assert_awaited_once()
    m2.ack.assert_awaited_once()
    m2.nack.assert_not_awaited()


def test_echec_publication_dlq_annule_ack(sqlite_session_factory):
    channel = _fake_channel()
    channel.default_exchange.publish = AsyncMock(side_effect=OSError("broker write failed"))
    bad = _fake_message(b"message-invalide")

    res = asyncio.run(
        process_profile_queue_message(bad, channel, "profileQueue", "profileQueue.dlq", sqlite_session_factory)
    )
    assert res == "dlq_failed"
    bad.ack.assert_not_awaited()
    bad.nack.assert_awaited_once_with(requeue=True)
