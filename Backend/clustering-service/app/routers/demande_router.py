"""Routes REST pour la création et la consultation des demandes de groupement."""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.demande import DemandeCreate, DemandeOut, DemandeUpdate
from app.schemas.problem import ProblemDetail
from app.security import require_auth
from app.services.demande_service import DemandeService

router = APIRouter(
    prefix="/api/clustering/demandes",
    tags=["Demandes de groupement"],
    dependencies=[Depends(require_auth)],
    responses={
        401: {"model": ProblemDetail, "description": "Non authentifié (si AUTH_ENABLED=true, RFC 9457)"},
        403: {"model": ProblemDetail, "description": "Rôle insuffisant (si contrôle de rôle activé, RFC 9457)"},
    },
)


@router.post(
    "",
    response_model=DemandeOut,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une demande de groupement",
    description=(
        "Crée une nouvelle demande de clustering à l'état `EN_ATTENTE` et renvoie "
        "l'en-tête HTTP `Location` pointant vers la ressource créée."
    ),
    responses={
        201: {
            "description": "Demande créée",
            "headers": {
                "Location": {
                    "description": "URI de la demande nouvellement créée",
                    "schema": {"type": "string", "example": "/api/clustering/demandes/8"},
                }
            },
        },
        400: {"model": ProblemDetail, "description": "Requête invalide (RFC 9457)"},
        401: {"model": ProblemDetail, "description": "Non authentifié (si AUTH_ENABLED=true, RFC 9457)"},
        500: {"model": ProblemDetail, "description": "Erreur interne (RFC 9457)"},
    },
)
def creer_demande(
    data: DemandeCreate,
    response: Response,
    db: Session = Depends(get_db),
):
    demande = DemandeService(db).creer_demande(data)
    response.headers["Location"] = f"/api/clustering/demandes/{demande.id}"
    return demande


@router.get(
    "",
    response_model=List[DemandeOut],
    summary="Lister les demandes de groupement",
    description="Retourne toutes les demandes ordonnées par identifiant, filtrables par `id_cours`.",
    responses={
        400: {"model": ProblemDetail, "description": "Paramètre invalide (RFC 9457)"},
    },
)
def lister_demandes(
    id_cours: Optional[int] = Query(None, gt=0, description="Filtrer par identifiant de cours"),
    db: Session = Depends(get_db),
):
    return DemandeService(db).lister_demandes(id_cours=id_cours)


@router.get(
    "/{demande_id}",
    response_model=DemandeOut,
    summary="Consulter une demande de groupement",
    description="Retourne le détail d'une demande existante et ses critères.",
    responses={
        400: {"model": ProblemDetail, "description": "Identifiant invalide (RFC 9457)"},
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
    },
)
def obtenir_demande(demande_id: int, db: Session = Depends(get_db)):
    return DemandeService(db).obtenir_demande(demande_id)


@router.put(
    "/{demande_id}",
    response_model=DemandeOut,
    summary="Modifier une demande de groupement",
    description=(
        "Met à jour les paramètres ou les critères d'une demande tant qu'elle est à l'état `EN_ATTENTE`. "
        "Retourne `409 Conflict` si le clustering a déjà été lancé ou validé."
    ),
    responses={
        400: {"model": ProblemDetail, "description": "Données invalides (RFC 9457)"},
        404: {"model": ProblemDetail, "description": "Demande introuvable (RFC 9457)"},
        409: {"model": ProblemDetail, "description": "Demande non modifiable (état != EN_ATTENTE, RFC 9457)"},
    },
)
def modifier_demande(
    demande_id: int,
    data: DemandeUpdate,
    db: Session = Depends(get_db),
):
    return DemandeService(db).modifier_demande(demande_id, data)
