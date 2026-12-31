"""Contrat de POST /api/clustering : appel synchrone (OpenFeign) de Course / Group Service."""
import json
from typing import Dict, List, Optional

from pydantic import Field, field_validator, model_validator

from app.schemas.demande import CamelModel, IdsEtudiants


class RegroupementIn(CamelModel):
    """Course envoie uniquement les identifiants : ML lit lui-même les profils chez Profiling."""

    id_cours: int = Field(..., gt=0, description="Module du projet (Course Service)", examples=[12])
    id_enseignant: int = Field(..., gt=0, description="Enseignant qui lance le regroupement", examples=[1])
    demande_id: Optional[int] = Field(
        None, gt=0, description="Numéro de la demande côté Course, renvoyé dans l'événement `groups.created`", examples=[5]
    )
    etudiant_ids: IdsEtudiants = Field(..., description="Étudiants de la classe (au moins 2)", examples=[[3001, 3002, 3003]])
    nombre_groupes: Optional[int] = Field(None, ge=1, examples=[2])
    taille_min: Optional[int] = Field(None, ge=1, examples=[2])
    taille_max: Optional[int] = Field(None, ge=1, examples=[4])
    poids_criteres: Optional[Dict[str, float]] = Field(
        None, description="Objet JSON, ou le même objet écrit en texte", examples=['{"gpa": 1.0}']
    )
    graine_aleatoire: int = Field(42, ge=0, examples=[42])

    @field_validator("poids_criteres", mode="before")
    @classmethod
    def _lire_poids(cls, v):
        """Course stocke les poids en texte JSON : on accepte le texte ou l'objet."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError as exc:
                raise ValueError("poidsCriteres n'est pas un JSON valide") from exc
        if not isinstance(v, dict):
            raise ValueError("poidsCriteres doit être un objet JSON, par exemple {\"gpa\": 1.0}")
        return v

    @field_validator("graine_aleatoire", mode="before")
    @classmethod
    def _graine_par_defaut(cls, v):
        return 42 if v is None else v

    @model_validator(mode="after")
    def _verifier_tailles(self):
        if self.taille_min and self.taille_max and self.taille_min > self.taille_max:
            raise ValueError("tailleMin est supérieur à tailleMax")
        return self


class GroupeProposeOut(CamelModel):
    nom: str
    ecart_type_gpa: float = Field(..., description="Écart-type des GPA à l'intérieur du groupe")
    indice_diversite: float = Field(..., description="Part des profils types représentés dans le groupe (0 à 1)")
    etudiant_ids: List[str]


class RegroupementOut(CamelModel):
    id_demande_ml: int = Field(..., description="Demande créée côté ML (/api/clustering/demandes/{id})")
    groupes: List[GroupeProposeOut]
