"""POST /api/clustering : crée et exécute un regroupement limité aux étudiants reçus."""
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.problem import ProblemDetail
from app.schemas.regroupement import RegroupementIn, RegroupementOut
from app.security import require_auth
from app.services.demande_service import DemandeService

router = APIRouter(
    prefix="/api/clustering",
    tags=["Regroupement d'une classe"],
    dependencies=[Depends(require_auth)],
)


@router.post(
    "",
    response_model=RegroupementOut,
    status_code=status.HTTP_201_CREATED,
    summary="Regrouper les étudiants d'une classe",
    description=(
        "Appelé par Course / Group Service. Lit chez Profiling **uniquement** les profils de `etudiantIds`, "
        "crée les groupes, puis annonce l'événement `groups.created`. "
        "Si un seul identifiant est inconnu, tout est refusé et aucun groupe n'est créé."
    ),
    responses={
        400: {"model": ProblemDetail, "description": "Moins de 2 étudiants, tailles impossibles ou critère inconnu"},
        401: {"model": ProblemDetail, "description": "Non authentifié (si AUTH_ENABLED=true)"},
        403: {"model": ProblemDetail, "description": "Rôle insuffisant (si contrôle de rôle activé)"},
        404: {"model": ProblemDetail, "description": "Au moins un étudiant inconnu de Profiling"},
        502: {"model": ProblemDetail, "description": "Réponse invalide de Profiling"},
        503: {"model": ProblemDetail, "description": "Profiling indisponible"},
    },
)
def regrouper(data: RegroupementIn, response: Response, db: Session = Depends(get_db)):
    resultat = DemandeService(db).regrouper(data)
    response.headers["Location"] = f"/api/clustering/demandes/{resultat.id_demande_ml}"
    return resultat
