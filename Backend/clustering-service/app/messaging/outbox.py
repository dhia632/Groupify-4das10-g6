"""Boîte d'envoi (« outbox ») : aucun événement perdu si RabbitMQ est arrêté.

1. L'événement est écrit dans `evenements_a_publier` dans la MÊME transaction que les groupes.
2. Une tâche de fond le publie, puis note la date seulement après la confirmation de RabbitMQ.
3. En cas d'échec, l'événement reste en base et la tâche réessaie régulièrement.

L'`eventId` ne change jamais entre deux envois : le consommateur peut ignorer un doublon.
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app import config
from app.database import SessionLocal
from app.messaging.rabbitmq_manager import RabbitMQManager, rabbitmq_manager
from app.models.entities import EvenementAPublier, utcnow_naive

logger = logging.getLogger(__name__)

TAILLE_LOT = 50

_boucle: Optional[asyncio.AbstractEventLoop] = None
_reveil: Optional[asyncio.Event] = None


def ajouter_evenement(db: Session, routing_key: str, payload: Dict[str, Any]) -> None:
    """Ajoute l'événement à la transaction en cours (le commit est fait par l'appelant)."""
    db.add(EvenementAPublier(event_id=payload["eventId"], routing_key=routing_key, payload=payload))


def reveiller() -> None:
    """Demande un envoi immédiat, sans faire attendre la requête HTTP (appelable depuis un thread)."""
    if _boucle is not None and _reveil is not None and not _boucle.is_closed():
        _boucle.call_soon_threadsafe(_reveil.set)


def compter_en_attente(db: Session) -> int:
    return db.query(EvenementAPublier).filter(EvenementAPublier.date_publication.is_(None)).count()


def _lire_lot(session_factory: Callable[[], Session]) -> List[Tuple[str, str, Dict[str, Any]]]:
    db = session_factory()
    try:
        lignes = (
            db.query(EvenementAPublier)
            .filter(EvenementAPublier.date_publication.is_(None))
            .order_by(EvenementAPublier.date_creation, EvenementAPublier.event_id)
            .limit(TAILLE_LOT)
            .all()
        )
        return [(e.event_id, e.routing_key, e.payload) for e in lignes]
    finally:
        db.close()


def _noter_resultat(session_factory: Callable[[], Session], event_id: str, erreur: Optional[str]) -> None:
    db = session_factory()
    try:
        evenement = db.get(EvenementAPublier, event_id)
        if evenement is None:
            return
        evenement.tentatives = (evenement.tentatives or 0) + 1
        evenement.derniere_erreur = erreur
        if erreur is None:
            evenement.date_publication = utcnow_naive()
        db.commit()
    finally:
        db.close()


async def publier_en_attente(
    manager: RabbitMQManager = rabbitmq_manager,
    session_factory: Callable[[], Session] = SessionLocal,
) -> int:
    """Publie les événements en attente, du plus ancien au plus récent. Retourne le nombre envoyé."""
    envoyes = 0
    for event_id, routing_key, payload in await asyncio.to_thread(_lire_lot, session_factory):
        erreur = await manager.publish_confirmed(routing_key, payload)
        await asyncio.to_thread(_noter_resultat, session_factory, event_id, erreur)
        if erreur is not None:
            logger.warning("Événement %s gardé en base, nouvel essai plus tard : %s", event_id, erreur)
            break  # inutile d'essayer les suivants, et on garde l'ordre
        envoyes += 1
        logger.info("Événement confirmé par RabbitMQ (routing_key=%s, eventId=%s)", routing_key, event_id)
    return envoyes


async def boucle_publication(
    demarrer_consommateurs: Callable[[], Awaitable[None]],
    consommateurs_demarres: bool,
    manager: RabbitMQManager = rabbitmq_manager,
    session_factory: Callable[[], Session] = SessionLocal,
) -> None:
    """Tâche de fond : envoi dès qu'un groupe est créé, et nouvel essai à intervalle régulier.

    Si RabbitMQ était absent au démarrage, elle démarre aussi les consommateurs à son retour.
    """
    global _boucle, _reveil
    _boucle = asyncio.get_running_loop()
    _reveil = asyncio.Event()
    while True:
        _reveil.clear()
        try:
            if not consommateurs_demarres:
                if manager.channel is not None or await manager.connect():
                    await demarrer_consommateurs()
                    consommateurs_demarres = True
            await publier_en_attente(manager, session_factory)
        except Exception as exc:  # la tâche ne doit jamais s'arrêter
            logger.error("Erreur dans la publication des événements : %s", exc)
        try:
            await asyncio.wait_for(_reveil.wait(), timeout=config.OUTBOX_INTERVAL_SECS)
        except asyncio.TimeoutError:
            pass
