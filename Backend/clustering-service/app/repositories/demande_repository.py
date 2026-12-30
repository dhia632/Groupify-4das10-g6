"""Couche Repository : accès aux données PostgreSQL pour le ML Clustering Engine."""
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models import (
    ClusterProfil,
    DemandeGroupement,
    EtudiantGroupe,
    GroupeCree,
    HistoriqueModification,
    QualiteGroupement,
)


class DemandeRepository:
    """Encapsule les requêtes SQLAlchemy liées aux demandes et à leurs résultats."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, demande_id: int) -> Optional[DemandeGroupement]:
        return self.db.get(DemandeGroupement, demande_id)

    def list_all(self, id_cours: Optional[int] = None) -> List[DemandeGroupement]:
        query = self.db.query(DemandeGroupement)
        if id_cours is not None:
            query = query.filter(DemandeGroupement.id_cours == id_cours)
        return query.order_by(DemandeGroupement.id).all()

    def add(self, demande: DemandeGroupement) -> DemandeGroupement:
        self.db.add(demande)
        self.db.commit()
        self.db.refresh(demande)
        return demande

    def list_groupes(self, demande_id: int) -> List[GroupeCree]:
        return (
            self.db.query(GroupeCree)
            .filter_by(demande_id=demande_id)
            .order_by(GroupeCree.numero_groupe)
            .all()
        )

    def get_groupe(self, groupe_id: int) -> Optional[GroupeCree]:
        return self.db.get(GroupeCree, groupe_id)

    def list_clusters(self, demande_id: int) -> List[ClusterProfil]:
        return (
            self.db.query(ClusterProfil)
            .filter_by(demande_id=demande_id)
            .order_by(ClusterProfil.numero_cluster)
            .all()
        )

    def list_qualites(self, demande_id: int) -> List[QualiteGroupement]:
        return (
            self.db.query(QualiteGroupement)
            .filter_by(demande_id=demande_id)
            .order_by(QualiteGroupement.id)
            .all()
        )

    def get_affectation(
        self, demande_id: int, id_etudiant: str
    ) -> Optional[EtudiantGroupe]:
        return (
            self.db.query(EtudiantGroupe)
            .join(GroupeCree)
            .filter(
                GroupeCree.demande_id == demande_id,
                EtudiantGroupe.id_etudiant == id_etudiant,
            )
            .first()
        )

    def clear_results(self, demande_id: int) -> None:
        """Supprime tous les résultats associés à une demande sans supprimer la demande."""
        groupe_ids = [
            g.id
            for g in self.db.query(GroupeCree.id).filter_by(demande_id=demande_id).all()
        ]
        self.db.query(HistoriqueModification).filter_by(
            demande_id=demande_id
        ).delete(synchronize_session=False)
        self.db.query(QualiteGroupement).filter_by(
            demande_id=demande_id
        ).delete(synchronize_session=False)
        if groupe_ids:
            self.db.query(EtudiantGroupe).filter(
                EtudiantGroupe.groupe_id.in_(groupe_ids)
            ).delete(synchronize_session=False)
        self.db.query(GroupeCree).filter_by(
            demande_id=demande_id
        ).delete(synchronize_session=False)
        self.db.query(ClusterProfil).filter_by(
            demande_id=demande_id
        ).delete(synchronize_session=False)

    def delete(self, demande: DemandeGroupement) -> None:
        self.clear_results(demande.id)
        self.db.delete(demande)
        self.db.commit()
