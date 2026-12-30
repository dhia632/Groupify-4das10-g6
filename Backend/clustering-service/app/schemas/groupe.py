from typing import Any, Dict, List, Optional

from pydantic import Field

from app.schemas.demande import CamelModel


class EtudiantGroupeOut(CamelModel):
    id_etudiant: str = Field(..., description="Identifiant étudiant (compatible String studentId de Profiling)", examples=["1000"])
    cluster_id: Optional[int]
    distance_centre: Optional[float]
    explication: Optional[str]
    affectation_manuelle: bool


class GroupeOut(CamelModel):
    id: int
    numero_groupe: int
    etudiants: List[EtudiantGroupeOut] = []


class ClusterOut(CamelModel):
    id: int
    numero_cluster: int
    description: Optional[str]
    centre_profil: Optional[Dict[str, Any]]
    nombre_etudiants: int


class QualiteOut(CamelModel):
    id: int
    nom_indicateur: str
    valeur: float
    methode: str
    groupe_id: Optional[int]


class DeplacerIn(CamelModel):
    id_etudiant: str = Field(..., min_length=1, description="Identifiant étudiant à déplacer", examples=["1000"])
    groupe_cible_id: int = Field(..., gt=0, description="Identifiant du groupe de destination", examples=[2])
    id_enseignant: int = Field(..., gt=0, description="Identifiant de l'enseignant effectuant l'action (temporaire : JWT Keycloak)", examples=[1])