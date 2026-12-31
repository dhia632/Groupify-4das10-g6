"""Gestionnaire RabbitMQ (aio-pika) résilient et entièrement piloté par variables d'environnement.

Règles :
  - Aucun nom d'exchange, de queue ou de routing key n'est codé en dur.
  - Si RabbitMQ n'est pas configuré ou est indisponible, le service démarre normalement.
"""
import asyncio
import json
import logging
from typing import Any, Dict, Optional

import aio_pika

from app import config
from app.observability import get_correlation_id

logger = logging.getLogger(__name__)


class RabbitMQManager:
    """Encapsule la connexion robuste, la déclaration d'exchange topic durable et la publication."""

    def __init__(self) -> None:
        self._connection: Optional[aio_pika.abc.AbstractRobustConnection] = None
        self._channel: Optional[aio_pika.abc.AbstractChannel] = None
        self._exchange: Optional[aio_pika.abc.AbstractExchange] = None

    def is_url_configured(self) -> bool:
        return bool(config.RABBITMQ_URL)

    def can_publish(self) -> bool:
        return bool(
            config.RABBITMQ_URL
            and config.RABBITMQ_EXCHANGE
            and config.RABBITMQ_ROUTING_KEY_VALIDATED
        )

    def can_publish_created(self) -> bool:
        return bool(
            config.RABBITMQ_URL
            and config.RABBITMQ_EXCHANGE
            and config.RABBITMQ_ROUTING_KEY_CREATED
        )

    def can_consume(self) -> bool:
        return bool(
            config.RABBITMQ_CONSUMER_ENABLED
            and config.RABBITMQ_URL
            and config.RABBITMQ_EXCHANGE
            and config.RABBITMQ_QUEUE_NAME
            and config.RABBITMQ_ROUTING_KEY_PROFILE_UPDATED
        )

    def can_consume_profile_queue(self) -> bool:
        return bool(
            config.RABBITMQ_PROFILE_CONSUMER_ENABLED
            and config.RABBITMQ_URL
            and config.RABBITMQ_PROFILE_QUEUE_NAME
        )

    def get_status(self) -> str:
        """Retourne l'état destiné à /health : not_configured | UP | DOWN."""
        if not self.is_url_configured():
            return "not_configured"
        if self._connection is None or self._connection.is_closed:
            return "DOWN"
        # La connexion robuste reste « ouverte » pendant une panne : on regarde si elle est établie.
        etablie = getattr(self._connection, "connected", None)
        return "DOWN" if isinstance(etablie, asyncio.Event) and not etablie.is_set() else "UP"

    @property
    def channel(self) -> Optional[aio_pika.abc.AbstractChannel]:
        return self._channel

    @property
    def exchange(self) -> Optional[aio_pika.abc.AbstractExchange]:
        return self._exchange

    async def connect(self) -> bool:
        """Établit la connexion RabbitMQ sans jamais bloquer le démarrage en cas d'échec."""
        if not self.is_url_configured():
            logger.info("RabbitMQ non configuré (RABBITMQ_URL vide) — messagerie en veille.")
            return False

        try:
            self._connection = await asyncio.wait_for(
                aio_pika.connect_robust(config.RABBITMQ_URL),
                timeout=5.0,
            )
            self._channel = await self._connection.channel()
            await self._channel.set_qos(prefetch_count=config.RABBITMQ_PREFETCH_COUNT)

            if config.RABBITMQ_EXCHANGE:
                self._exchange = await self._channel.declare_exchange(
                    config.RABBITMQ_EXCHANGE,
                    type=aio_pika.ExchangeType.TOPIC,
                    durable=True,
                )
            logger.info("Connexion RabbitMQ établie (prefetch=%s)", config.RABBITMQ_PREFETCH_COUNT)
            return True
        except Exception as exc:
            logger.warning(
                "RabbitMQ indisponible au démarrage — le service continue sans messagerie : %s",
                exc,
            )
            self._connection = None
            self._channel = None
            self._exchange = None
            return False

    async def publish_confirmed(self, routing_key: str, payload: Dict[str, Any]) -> Optional[str]:
        """Publie et attend la confirmation de RabbitMQ. Retourne None si confirmé, sinon la raison."""
        if self._exchange is None:
            await self.connect()
            if self._exchange is None:
                return "RabbitMQ indisponible"

        message = aio_pika.Message(
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(payload["eventId"]),
            type=str(payload["eventType"]),
        )
        try:
            # Sans délai, l'envoi attendrait indéfiniment le retour de RabbitMQ.
            confirmation = await asyncio.wait_for(
                self._exchange.publish(message, routing_key=routing_key, mandatory=True),
                timeout=config.RABBITMQ_PUBLISH_TIMEOUT,
            )
        except asyncio.TimeoutError:
            return "Pas de confirmation de RabbitMQ dans le délai"
        except Exception as exc:
            return f"{type(exc).__name__} : {exc}"
        if hasattr(confirmation, "body"):  # message retourné par RabbitMQ : il n'a pas été livré
            return f"Aucune file n'est liée à la clé '{routing_key}'"
        return None

    async def publish_event(self, routing_key: str, payload: Dict[str, Any]) -> bool:
        """Publie un événement JSON persistant si RabbitMQ et le contrat sont configurés."""
        if not config.RABBITMQ_URL or not config.RABBITMQ_EXCHANGE or not routing_key:
            logger.info("Publication RabbitMQ ignorée : contrat ou URL non configuré.")
            return False

        if self._exchange is None:
            connected = await self.connect()
            if not connected or self._exchange is None:
                logger.warning("Publication RabbitMQ impossible : broker indisponible.")
                return False

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        message = aio_pika.Message(
            body=body,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(payload.get("eventId", "")),
            correlation_id=get_correlation_id(),
            type=str(payload.get("eventType", routing_key)),
        )
        try:
            await asyncio.wait_for(
                self._exchange.publish(message, routing_key=routing_key),
                timeout=config.RABBITMQ_PUBLISH_TIMEOUT,
            )
            logger.info(
                "Événement RabbitMQ publié (routing_key=%s, eventId=%s)",
                routing_key,
                payload.get("eventId"),
            )
            return True
        except Exception as exc:
            logger.warning(
                "Échec de publication RabbitMQ (routing_key=%s) : %s",
                routing_key,
                exc,
            )
            return False

    async def close(self) -> None:
        """Ferme proprement le canal et la connexion RabbitMQ."""
        try:
            if self._channel is not None and not self._channel.is_closed:
                await self._channel.close()
            if self._connection is not None and not self._connection.is_closed:
                await self._connection.close()
        except Exception as exc:
            logger.warning("Erreur à la fermeture RabbitMQ : %s", exc)
        finally:
            self._channel = None
            self._connection = None
            self._exchange = None


rabbitmq_manager = RabbitMQManager()
