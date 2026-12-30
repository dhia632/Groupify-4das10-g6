"""DTO Pydantic aligné strictement sur le vrai ProfileResponse du service Profiling.

Champs réels exposés par tn.esprit.profiling.dto.ProfileResponse :
  id, studentId, gpa, status, completionRate, updatedAt
Aucun champ supplémentaire n'est inventé ici.
"""
from datetime import datetime
from typing import Optional

from pydantic import Field

from app.schemas.demande import CamelModel


class ProfileResponseDTO(CamelModel):
    """Contrat JSON réel d'un profil étudiant retourné par Profiling Service."""

    id: Optional[int] = Field(None, description="Identifiant interne côté Profiling")
    student_id: str = Field(..., min_length=1, description="Identifiant logique de l'étudiant")
    gpa: Optional[float] = Field(None, ge=0.0, le=20.0, description="Moyenne générale (0 à 20)")
    status: Optional[str] = Field(
        None,
        description="Statut du profil (EMPTY, IN_PROGRESS, COMPLETE)",
        examples=["COMPLETE"],
    )
    completion_rate: Optional[int] = Field(
        None, ge=0, le=100, description="Taux de complétion du profil (0 à 100)"
    )
    updated_at: Optional[datetime] = Field(None, description="Date de dernière mise à jour")
