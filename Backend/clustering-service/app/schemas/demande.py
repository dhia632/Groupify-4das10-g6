from datetime import datetime
from typing import Annotated, Any, List, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """JSON en camelCase (idCours) <-> attributs Python en snake_case (id_cours)."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


def normaliser_ids_etudiants(v: Any) -> Any:
    """Accepte 3001 ou "3001" (Long côté Course, String côté Profiling) et retire les doublons."""
    if not isinstance(v, (list, tuple)):
        raise ValueError("etudiantIds doit être une liste")
    ids = {}
    for brut in v:
        if isinstance(brut, bool) or not isinstance(brut, (int, str)):
            raise ValueError("Chaque identifiant étudiant doit être un entier ou un texte")
        ident = str(brut).strip()
        if not ident or len(ident) > 100:
            raise ValueError("Identifiant étudiant vide ou trop long")
        ids[ident] = None
    if len(ids) < 2:
        raise ValueError("Au moins 2 étudiants différents sont nécessaires pour former des groupes")
    return list(ids)


IdsEtudiants = Annotated[List[str], BeforeValidator(normaliser_ids_etudiants)]


class CritereCreate(CamelModel):
    nom_critere: str = Field(..., examples=["gpa"])
    poids: float = Field(1.0, gt=0, examples=[0.4])
    type_critere: str = Field("NUMERIQUE", examples=["NUMERIQUE"])

    @field_validator("poids", mode="before")
    @classmethod
    def _default_poids(cls, v):
        return 1.0 if v is None else v

    @field_validator("type_critere", mode="before")
    @classmethod
    def _default_type_critere(cls, v):
        return "NUMERIQUE" if v is None else v


class CritereOut(CritereCreate):
    id: int


class DemandeCreate(CamelModel):
    id_cours: int = Field(..., gt=0, description="Identifiant logique du cours (Course Service)", examples=[12])
    id_enseignant: int = Field(..., gt=0, description="Identifiant logique de l'enseignant (temporaire : viendra du JWT Keycloak)", examples=[1])
    algorithme: str = Field("KMEANS", description="Algorithme de clustering demandé (ex: KMEANS)", examples=["KMEANS"])
    nombre_groupes: Optional[int] = Field(None, ge=1, description="Nombre souhaité de groupes (optionnel si tailleGroupe est fourni)", examples=[5])
    taille_groupe: Optional[int] = Field(None, ge=1, description="Taille cible d'un groupe (optionnel si nombreGroupes est fourni)", examples=[4])
    graine_aleatoire: int = Field(42, ge=0, description="Graine aléatoire pour la reproductibilité", examples=[42])
    criteres: List[CritereCreate] = Field(default_factory=list, description="Liste des critères pondérés utilisés par le clustering")
    etudiant_ids: Optional[IdsEtudiants] = Field(None, description="Limite le regroupement à ces étudiants (absent = tous les profils)", examples=[["3001", "3002", "3003"]])

    @field_validator("algorithme", mode="before")
    @classmethod
    def _default_algorithme(cls, v):
        return "KMEANS" if v is None else v

    @field_validator("graine_aleatoire", mode="before")
    @classmethod
    def _default_graine(cls, v):
        return 42 if v is None else v

    @field_validator("criteres", mode="before")
    @classmethod
    def _default_criteres(cls, v):
        return [] if v is None else v


class DemandeUpdate(CamelModel):
    """Champs modifiables tant que la demande est à l'état EN_ATTENTE."""
    algorithme: Optional[str] = Field(None, min_length=1, max_length=50, description="Algorithme demandé", examples=["KMEANS"])
    nombre_groupes: Optional[int] = Field(None, ge=1, description="Nombre souhaité de groupes", examples=[3])
    taille_groupe: Optional[int] = Field(None, ge=1, description="Taille cible d'un groupe", examples=[4])
    graine_aleatoire: Optional[int] = Field(None, ge=0, description="Graine aléatoire pour la reproductibilité", examples=[42])
    criteres: Optional[List[CritereCreate]] = Field(None, description="Remplace les critères pondérés si fourni")


class DemandeOut(CamelModel):
    id: int
    id_cours: int
    id_enseignant: int
    algorithme: str
    nombre_groupes: Optional[int]
    taille_groupe: Optional[int]
    graine_aleatoire: Optional[int]
    etat: str
    date_creation: Optional[datetime]
    criteres: List[CritereOut] = []
    etudiant_ids: Optional[List[str]] = Field(None, description="Étudiants demandés (null = tous les profils)")
