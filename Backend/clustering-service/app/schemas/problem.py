"""Schémas Pydantic pour les réponses d'erreur au format Problem Details (RFC 9457)."""
from typing import List, Optional

from pydantic import BaseModel, Field


class ValidationFieldError(BaseModel):
    """Détail d'une erreur de validation sur un champ."""

    field: str = Field(..., examples=["gpa"])
    message: str = Field(..., examples=["Input should be greater than 0"])


class ProblemDetail(BaseModel):
    """Corps de réponse HTTP normalisé selon RFC 9457 (application/problem+json)."""

    type: str = Field(..., examples=["https://api.groupify.esprit.tn/problems/not-found"])
    title: str = Field(..., examples=["Ressource introuvable"])
    status: int = Field(..., examples=[404])
    detail: str = Field(..., examples=["Demande introuvable"])
    instance: str = Field(..., examples=["/api/clustering/demandes/99999"])
    errors: Optional[List[ValidationFieldError]] = None
