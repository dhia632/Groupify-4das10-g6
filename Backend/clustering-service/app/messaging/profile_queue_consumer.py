"""Consommateur RabbitMQ dédié à la queue `profileQueue` publiée par Profiling Service.

Contrat réel de `ProfileProducer` (Backend/profiling-service) :
  - Exchange par défaut AMQP ("")
  - Routing key / queue : `profileQueue`
  - Format : texte brut UTF-8 `"Nouveau profil créé : <studentId>"`

Garanties :
  - Déclaration `durable=True` sans arguments DLX conflictuels (évite PRECONDITION_FAILED).
  - DLQ dédiée durable `<queue><RABBITMQ_DLQ_SUFFIX>` (ex: `profileQueue.dlq`).
  - `prefetch_count` configurable (défaut 10) et ACK manuel (`no_ack=False`).
  - Idempotence via la table existante `evenements_traites`.
  - Message invalide -> publication confirmée en DLQ puis ACK manuel.
  - Erreur technique -> 1 seule redistribution (`message.redelivered`), puis publication
    confirmée en DLQ suivie de l'ACK manuel.
"""
from datetime import datetime, timezone
import hashlib
import json
import logging
from typing import Any, Callable, Optional

import aio_pika
from sqlalchemy.orm import Session

from app import config
from app.database import SessionLocal
from app.messaging.rabbitmq_manager import RabbitMQManager, rabbitmq_manager
from app.models import EvenementTraite

logger = logging.getLogger(__name__)

PROFILE_CREATED_PREFIX = "Nouveau profil créé :"
PROFILE_EVENT_TYPE = "profile.created.text"


def parse_profile_created_message(raw_body: bytes) -> tuple[str, str]:
    """Décode et valide le message texte brut émis par `ProfileProducer`.

    Retourne `(text, student_id)` ou lève `ValueError`.
    """
    try:
        text = raw_body.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Encodage UTF-8 invalide : {exc}") from exc

    if not text:
        raise ValueError("Corps du message vide")

    if not text.startswith(PROFILE_CREATED_PREFIX):
        raise ValueError(
            f"Format inattendu (préfixe attendu : '{PROFILE_CREATED_PREFIX} <studentId>')"
        )

    student_id = text[len(PROFILE_CREATED_PREFIX):].strip()
    if not student_id:
        raise ValueError("Identifiant étudiant manquant après le préfixe")

    return text, student_id


def compute_idempotency_key(text: str, message_id: Optional[str] = None) -> str:
    """Construit une clé d'idempotence <= 100 caractères compatible avec `evenements_traites`."""
    if message_id and str(message_id).strip():
        return str(message_id).strip()[:100]
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
    return f"profileq:{digest}"


async def _publish_to_dlq(
    channel: Any,
    dlq_name: str,
    original_queue: str,
    raw_body: bytes,
    reason: str,
    redelivered: bool,
) -> bool:
    """Publie un message rejeté dans la DLQ et confirme la publication avant l'ACK."""
    if channel is None:
        logger.error("Publication DLQ impossible (%s) : canal RabbitMQ absent.", dlq_name)
        return False

    try:
        raw_preview = raw_body.decode("utf-8", errors="replace")
    except Exception:
        raw_preview = repr(raw_body)

    envelope = {
        "originalQueue": original_queue,
        "reason": reason,
        "redelivered": redelivered,
        "receivedAt": datetime.now(timezone.utc).isoformat(),
        "rawBody": raw_preview,
    }
    dlq_message = aio_pika.Message(
        body=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    try:
        await channel.default_exchange.publish(dlq_message, routing_key=dlq_name)
        logger.warning(
            "Message envoyé et confirmé en DLQ (dlq=%s, source=%s, reason=%s, redelivered=%s)",
            dlq_name,
            original_queue,
            reason,
            redelivered,
        )
        return True
    except Exception as exc:
        logger.error(
            "Échec de publication vers DLQ (dlq=%s, source=%s) : %s",
            dlq_name,
            original_queue,
            exc,
        )
        return False


async def _send_dlq_then_ack(
    message: Any,
    channel: Any,
    dlq_name: str,
    original_queue: str,
    reason: str,
    redelivered: bool,
) -> str:
    """Confirme d'abord la publication en DLQ avant d'acquitter le message source."""
    sent = await _publish_to_dlq(
        channel=channel,
        dlq_name=dlq_name,
        original_queue=original_queue,
        raw_body=message.body,
        reason=reason,
        redelivered=redelivered,
    )
    if sent:
        await message.ack()
        return "dlq"

    logger.error(
        "ACK annulé car l'envoi DLQ a échoué — remise en file (queue=%s)",
        original_queue,
    )
    await message.nack(requeue=True)
    return "dlq_failed"


async def process_profile_queue_message(
    message: Any,
    channel: Any,
    queue_name: str,
    dlq_name: str,
    session_factory: Callable[[], Session] = SessionLocal,
    on_profile_created: Optional[Callable[[str, Session], None]] = None,
) -> str:
    """Traite un message de `profileQueue` avec ACK manuel, idempotence et DLQ.

    Retourne : "processed" | "duplicate" | "requeued" | "dlq" | "dlq_failed"
    """
    redelivered = bool(getattr(message, "redelivered", False))
    message_id = getattr(message, "message_id", None)

    try:
        text, student_id = parse_profile_created_message(message.body)
    except ValueError as exc:
        logger.warning(
            "Message invalide reçu sur %s — routage vers DLQ %s : %s",
            queue_name,
            dlq_name,
            exc,
        )
        return await _send_dlq_then_ack(
            message=message,
            channel=channel,
            dlq_name=dlq_name,
            original_queue=queue_name,
            reason=f"invalid_message: {exc}",
            redelivered=redelivered,
        )

    event_id = compute_idempotency_key(text, message_id=message_id)
    logger.info(
        "Message reçu sur %s (studentId=%s, eventId=%s, redelivered=%s)",
        queue_name,
        student_id,
        event_id,
        redelivered,
    )

    db = session_factory()
    try:
        deja_traite = db.get(EvenementTraite, event_id)
        if deja_traite is not None:
            logger.info(
                "Doublon ignoré (idempotence) sur %s : studentId=%s, eventId=%s",
                queue_name,
                student_id,
                event_id,
            )
            await message.ack()
            return "duplicate"

        if on_profile_created is not None:
            on_profile_created(student_id, db)

        db.add(EvenementTraite(event_id=event_id, event_type=PROFILE_EVENT_TYPE))
        db.commit()
        await message.ack()
        logger.info(
            "Profil consommé et acquitté (ACK manuel) : studentId=%s, eventId=%s, queue=%s",
            student_id,
            event_id,
            queue_name,
        )
        return "processed"
    except Exception as exc:
        db.rollback()
        if not redelivered:
            logger.warning(
                "Erreur technique sur %s (studentId=%s, eventId=%s) — 1ère redistribution demandée : %s",
                queue_name,
                student_id,
                event_id,
                exc,
            )
            await message.nack(requeue=True)
            return "requeued"

        logger.error(
            "Erreur technique persistante après redistribution sur %s (studentId=%s, eventId=%s) — envoi en DLQ %s : %s",
            queue_name,
            student_id,
            event_id,
            dlq_name,
            exc,
        )
        return await _send_dlq_then_ack(
            message=message,
            channel=channel,
            dlq_name=dlq_name,
            original_queue=queue_name,
            reason=f"processing_error: {exc}",
            redelivered=redelivered,
        )
    finally:
        db.close()


async def setup_and_start_profile_queue_consumer(
    manager: RabbitMQManager = rabbitmq_manager,
) -> bool:
    """Déclare `profileQueue` + `<queue>.dlq` (durable) et démarre l'écoute si activé."""
    if not manager.can_consume_profile_queue():
        logger.info("Consommateur profileQueue désactivé ou non configuré — non démarré.")
        return False

    if manager.channel is None:
        logger.warning("Consommateur profileQueue non démarré : canal RabbitMQ absent.")
        return False

    queue_name = config.RABBITMQ_PROFILE_QUEUE_NAME
    dlq_name = f"{queue_name}{config.RABBITMQ_DLQ_SUFFIX}"
    channel = manager.channel

    await channel.set_qos(prefetch_count=config.RABBITMQ_PREFETCH_COUNT)
    await channel.declare_queue(dlq_name, durable=True)
    # Déclaration sans arguments DLX conflictuels pour rester compatible avec Profiling.
    queue = await channel.declare_queue(queue_name, durable=True)

    async def _on_message(message: Any) -> None:
        await process_profile_queue_message(
            message=message,
            channel=channel,
            queue_name=queue_name,
            dlq_name=dlq_name,
        )

    await queue.consume(_on_message, no_ack=False)
    logger.info(
        "Consommateur profileQueue démarré (queue=%s, dlq=%s, prefetch=%s, ack=manuel)",
        queue_name,
        dlq_name,
        config.RABBITMQ_PREFETCH_COUNT,
    )
    return True
