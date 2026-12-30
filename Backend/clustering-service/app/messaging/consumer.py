"""Consommateur RabbitMQ optionnel : ACK manuel, DLQ, prefetch=10 et idempotence.

IMPORTANT : ce consommateur reste DÉSACTIVÉ tant que `RABBITMQ_CONSUMER_ENABLED=false`
ou que les variables de contrat (exchange, queue, routing key) ne sont pas confirmées.
"""
import json
import logging
from typing import Any, Callable, Dict, Optional

from sqlalchemy.orm import Session

from app import config
from app.database import SessionLocal
from app.messaging.rabbitmq_manager import RabbitMQManager, rabbitmq_manager
from app.models import EvenementTraite

logger = logging.getLogger(__name__)

EventHandler = Callable[[Dict[str, Any], Session], None]


def _default_handler(payload: Dict[str, Any], db: Session) -> None:
    """Traitement par défaut (journalisation) tant que le contrat métier n'est pas figé."""
    logger.info("Événement consommé (eventId=%s, type=%s)", payload.get("eventId"), payload.get("eventType"))


async def process_incoming_message(
    message: Any,
    session_factory: Callable[[], Session] = SessionLocal,
    handler: Optional[EventHandler] = None,
) -> str:
    """Traite un message entrant avec ACK manuel et idempotence via `evenements_traites`.

    Retourne : "processed" | "duplicate" | "rejected"
    """
    action = handler or _default_handler

    try:
        payload = json.loads(message.body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Payload JSON attendu sous forme d'objet")
        event_id = str(payload.get("eventId", "")).strip()
        event_type = str(payload.get("eventType", "unknown")).strip() or "unknown"
        if not event_id:
            raise ValueError("Champ 'eventId' obligatoire manquant")
    except Exception as exc:
        logger.warning("Message RabbitMQ invalide envoyé en DLQ : %s", exc)
        await message.nack(requeue=False)
        return "rejected"

    db = session_factory()
    try:
        deja_traite = db.get(EvenementTraite, event_id)
        if deja_traite is not None:
            logger.info("Événement déjà traité (idempotence), ACK direct : %s", event_id)
            await message.ack()
            return "duplicate"

        action(payload, db)
        db.add(EvenementTraite(event_id=event_id, event_type=event_type))
        db.commit()
        await message.ack()
        return "processed"
    except Exception as exc:
        db.rollback()
        logger.error("Erreur lors du traitement de %s, envoi en DLQ : %s", event_id, exc)
        await message.nack(requeue=False)
        return "rejected"
    finally:
        db.close()


async def setup_and_start_consumer(
    manager: RabbitMQManager = rabbitmq_manager,
    handler: Optional[EventHandler] = None,
) -> bool:
    """Déclare la queue durable + DLQ et démarre l'écoute uniquement si activé & configuré."""
    if not manager.can_consume():
        logger.info("Consommateur RabbitMQ désactivé ou contrat incomplet — non démarré.")
        return False

    if manager.channel is None or manager.exchange is None:
        logger.warning("Consommateur RabbitMQ non démarré : connexion/exchange absent.")
        return False

    queue_name = config.RABBITMQ_QUEUE_NAME
    dlq_name = f"{queue_name}{config.RABBITMQ_DLQ_SUFFIX}"
    routing_key = config.RABBITMQ_ROUTING_KEY_PROFILE_UPDATED

    await manager.channel.set_qos(prefetch_count=config.RABBITMQ_PREFETCH_COUNT)
    await manager.channel.declare_queue(dlq_name, durable=True)
    queue = await manager.channel.declare_queue(
        queue_name,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": dlq_name,
        },
    )
    await queue.bind(manager.exchange, routing_key=routing_key)

    async def _on_message(message: Any) -> None:
        await process_incoming_message(message, handler=handler)

    await queue.consume(_on_message, no_ack=False)
    logger.info(
        "Consommateur RabbitMQ démarré (queue=%s, dlq=%s, routing_key=%s, prefetch=%s)",
        queue_name,
        dlq_name,
        routing_key,
        config.RABBITMQ_PREFETCH_COUNT,
    )
    return True
