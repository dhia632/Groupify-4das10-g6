"""Résultats du clustering : exécution, consultation, déplacement, validation et suppression."""
from typing import List

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.messaging.events import build_groups_validated_event
from app.messaging.rabbitmq_manager import rabbitmq_manager
from app.schemas.demande import DemandeOut
from app.schemas.groupe import (
    ClusterOut,
    DeplacerIn,
    EtudiantGroupeOut,
    GroupeOut,
    QualiteOut,
)
from app.schemas.problem import ProblemDetail
from app.security import require_auth
from app.services.demande_service import DemandeService

router = APIRouter(
    prefix="/api/clustering/demandes",
    tags=["Groupes et résultats"],
    dependencies=[Depends(require_auth)],
    responses={
        401: {"model": ProblemDetail, "description": "Non authentifié (si AUTH_ENABLED=true, RFC 9457)"},
        403: {"model": ProblemDetail, "description": "Rôle insuffisant (si contrôle de rôle activé, RFC 9457)"},
    },
)


@router.post(
    "/{demande_id}/executer",
    response_model=DemandeOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Exécuter le regroupement pour une demande",
    description=(
        "Récupère toutes les pages de profils réels depuis `PROFILING-SERVICE` (via Eureka + HTTPX), "
        "exécute le moteur K-Means reproductible et persiste les groupes, clusters et métriques de qualité. "
        "Aucune donnée fictive n'est générée."
    ),
    responses={
        400: {"model": ProblemDetail, "description": "Paramètres invalides (RFC 9457)"},
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
        409: {"model": ProblemDetail, "description": "Demande déjà validée ou publiée (RFC 9457)"},
        502: {"model": ProblemDetail, "description": "Réponse invalide de Profiling (RFC 9457)"},
        503: {"model": ProblemDetail, "description": "Profils réels / Profiling indisponible (RFC 9457)"},
    },
)
def executer(
    demande_id: int,
    db: Session = Depends(get_db),
):
    return DemandeService(db).executer_demande(demande_id)


@router.get(
    "/{demande_id}/groupes",
    response_model=List[GroupeOut],
    summary="Lister les groupes générés",
    description="Retourne les groupes proposés ou validés ainsi que la liste des étudiants affectés.",
    responses={
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
    },
)
def lister_groupes(demande_id: int, db: Session = Depends(get_db)):
    return DemandeService(db).lister_groupes(demande_id)


@router.get(
    "/{demande_id}/clusters",
    response_model=List[ClusterOut],
    summary="Lister les clusters de profils",
    description="Retourne les profils types (centroïdes) identifiés pour cette demande.",
    responses={
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
    },
)
def lister_clusters(demande_id: int, db: Session = Depends(get_db)):
    return DemandeService(db).lister_clusters(demande_id)


@router.get(
    "/{demande_id}/qualite",
    response_model=List[QualiteOut],
    summary="Consulter les indicateurs de qualité",
    description="Retourne les métriques globales et par groupe calculées pour cette demande.",
    responses={
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
    },
)
def lister_qualite(demande_id: int, db: Session = Depends(get_db)):
    return DemandeService(db).lister_qualite(demande_id)


@router.get(
    "/{demande_id}/etudiants/{id_etudiant}/explication",
    response_model=EtudiantGroupeOut,
    summary="Expliquer l'affectation d'un étudiant",
    description="Retourne le cluster, la distance au centroïde et l'explication pour un étudiant (`id_etudiant` au format chaîne compatible Profiling).",
    responses={
        404: {"model": ProblemDetail, "description": "Demande ou étudiant introuvable (RFC 9457)"},
    },
)
def expliquer(
    demande_id: int,
    id_etudiant: str = Path(..., min_length=1, description="Identifiant étudiant (String)"),
    db: Session = Depends(get_db),
):
    return DemandeService(db).expliquer(demande_id, id_etudiant)


@router.put(
    "/{demande_id}/deplacer",
    response_model=List[GroupeOut],
    summary="Déplacer manuellement un étudiant",
    description="Transfère un étudiant vers un autre groupe d'une demande à l'état `PROPOSE` et journalise l'action.",
    responses={
        400: {"model": ProblemDetail, "description": "Requête invalide ou même groupe (RFC 9457)"},
        404: {"model": ProblemDetail, "description": "Demande, groupe cible ou étudiant introuvable (RFC 9457)"},
        409: {"model": ProblemDetail, "description": "État de demande non modifiable (RFC 9457)"},
    },
)
def deplacer(
    demande_id: int,
    data: DeplacerIn,
    db: Session = Depends(get_db),
):
    return DemandeService(db).deplacer_etudiant(demande_id, data)


@router.post(
    "/{demande_id}/valider",
    response_model=DemandeOut,
    summary="Valider une proposition de groupes",
    description="Fait passer une demande de l'état `PROPOSE` à `VALIDE`.",
    responses={
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
        409: {"model": ProblemDetail, "description": "La demande n'est pas à l'état PROPOSE (RFC 9457)"},
    },
)
async def valider(demande_id: int, db: Session = Depends(get_db)):
    service = DemandeService(db)
    demande = service.valider_demande(demande_id)
    if rabbitmq_manager.can_publish():
        groupes = service.lister_groupes(demande_id)
        payload = build_groups_validated_event(
            event_type=config.RABBITMQ_ROUTING_KEY_VALIDATED,
            demande=demande,
            groupes=groupes,
        )
        await rabbitmq_manager.publish_event(
            routing_key=config.RABBITMQ_ROUTING_KEY_VALIDATED,
            payload=payload,
        )
    return demande


@router.delete(
    "/{demande_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer une demande et ses résultats",
    description="Supprime la demande et toutes les données associées tant qu'elle n'est pas à l'état `PUBLIE`.",
    responses={
        204: {"description": "Demande supprimée"},
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
        409: {"model": ProblemDetail, "description": "Demande publiée non supprimable (RFC 9457)"},
    },
)
def supprimer(demande_id: int, db: Session = Depends(get_db)):
    DemandeService(db).supprimer_demande(demande_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
