"""Couche Service : règles métier du ML Clustering Engine."""
from typing import List, Optional, Sequence

from sqlalchemy.orm import Session

from app.clients.profiling_client import recuperer_tous_les_profils
from app.exceptions import ConflitMetier, RequeteInvalide, RessourceNonTrouvee
from app.models import (
    ClusterProfil,
    CritereGroupement,
    DemandeGroupement,
    EtudiantGroupe,
    GroupeCree,
    HistoriqueModification,
    QualiteGroupement,
)
from app.models.entities import utcnow_naive
from app.repositories.demande_repository import DemandeRepository
from app.schemas.demande import DemandeCreate, DemandeUpdate
from app.schemas.groupe import DeplacerIn
from app.schemas.profile import ProfileResponseDTO
from app.services.clustering_service import (
    CritereConfig,
    calculer_metriques_partition,
    executer_clustering,
)


class DemandeService:
    """Orchestre les opérations CRUD, l'exécution, l'ajustement manuel et la validation."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = DemandeRepository(db)

    def _get_demande_or_raise(self, demande_id: int) -> DemandeGroupement:
        demande = self.repo.get_by_id(demande_id)
        if demande is None:
            raise RessourceNonTrouvee(f"Demande {demande_id} introuvable")
        return demande

    def creer_demande(self, data: DemandeCreate) -> DemandeGroupement:
        demande = DemandeGroupement(
            id_cours=data.id_cours,
            id_enseignant=data.id_enseignant,
            algorithme=data.algorithme,
            nombre_groupes=data.nombre_groupes,
            taille_groupe=data.taille_groupe,
            graine_aleatoire=data.graine_aleatoire,
            etat="EN_ATTENTE",
        )
        for critere in data.criteres:
            demande.criteres.append(
                CritereGroupement(
                    nom_critere=critere.nom_critere,
                    poids=critere.poids,
                    type_critere=critere.type_critere,
                )
            )
        return self.repo.add(demande)

    def lister_demandes(self, id_cours: Optional[int] = None) -> List[DemandeGroupement]:
        return self.repo.list_all(id_cours=id_cours)

    def obtenir_demande(self, demande_id: int) -> DemandeGroupement:
        return self._get_demande_or_raise(demande_id)

    def modifier_demande(self, demande_id: int, data: DemandeUpdate) -> DemandeGroupement:
        """Met à jour une demande uniquement lorsqu'elle est encore à l'état EN_ATTENTE."""
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat != "EN_ATTENTE":
            raise ConflitMetier(
                f"Modification impossible : la demande {demande_id} est à l'état {demande.etat} "
                f"(seul EN_ATTENTE est modifiable)."
            )

        champs = data.model_dump(exclude_unset=True)
        if "algorithme" in champs and champs["algorithme"] is not None:
            demande.algorithme = champs["algorithme"]
        if "nombre_groupes" in champs:
            demande.nombre_groupes = champs["nombre_groupes"]
        if "taille_groupe" in champs:
            demande.taille_groupe = champs["taille_groupe"]
        if "graine_aleatoire" in champs and champs["graine_aleatoire"] is not None:
            demande.graine_aleatoire = champs["graine_aleatoire"]
        if "criteres" in champs and data.criteres is not None:
            demande.criteres.clear()
            for critere in data.criteres:
                demande.criteres.append(
                    CritereGroupement(
                        nom_critere=critere.nom_critere,
                        poids=critere.poids,
                        type_critere=critere.type_critere,
                    )
                )

        self.db.commit()
        self.db.refresh(demande)
        return demande

    def executer_demande(self, demande_id: int) -> DemandeGroupement:
        """Récupère tous les vrais profils depuis PROFILING-SERVICE et exécute K-Means."""
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat in ("VALIDE", "PUBLIE"):
            raise ConflitMetier("Demande déjà validée : calcul impossible")

        profils = recuperer_tous_les_profils()
        return self.executer_avec_profils(demande_id, profils)

    def executer_avec_profils(
        self,
        demande_id: int,
        profils: Sequence[ProfileResponseDTO],
    ) -> DemandeGroupement:
        """Exécute le vrai moteur K-Means sur une liste de vrais ProfileResponse et persiste le résultat."""
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat in ("VALIDE", "PUBLIE"):
            raise ConflitMetier("Demande déjà validée : calcul impossible")

        criteres = [
            CritereConfig(
                nom_critere=c.nom_critere,
                poids=c.poids,
                type_critere=c.type_critere or "NUMERIQUE",
            )
            for c in demande.criteres
        ]

        resultat = executer_clustering(
            profils=profils,
            nombre_groupes=demande.nombre_groupes,
            taille_groupe=demande.taille_groupe,
            graine_aleatoire=demande.graine_aleatoire if demande.graine_aleatoire is not None else 42,
            criteres=criteres or None,
        )

        debut = utcnow_naive()
        try:
            self.repo.clear_results(demande_id)

            clusters_map = {}
            for c_res in resultat.clusters:
                entity = ClusterProfil(
                    numero_cluster=c_res.numero_cluster,
                    description=c_res.description,
                    centre_profil=c_res.centre_profil,
                    nombre_etudiants=c_res.nombre_etudiants,
                    demande_id=demande_id,
                )
                self.db.add(entity)
                clusters_map[c_res.numero_cluster] = entity

            groupes_map = {}
            for numero in range(1, resultat.nombre_groupes + 1):
                entity = GroupeCree(numero_groupe=numero, demande_id=demande_id)
                self.db.add(entity)
                groupes_map[numero] = entity

            self.db.flush()

            for aff in resultat.affectations:
                self.db.add(
                    EtudiantGroupe(
                        id_etudiant=aff.student_id,
                        groupe_id=groupes_map[aff.numero_groupe].id,
                        cluster_id=clusters_map[aff.numero_cluster].id,
                        distance_centre=aff.distance_centre,
                        explication=aff.explication,
                        affectation_manuelle=False,
                    )
                )

            for q in resultat.qualites:
                groupe_id = (
                    groupes_map[q.numero_groupe].id
                    if q.numero_groupe is not None
                    else None
                )
                self.db.add(
                    QualiteGroupement(
                        nom_indicateur=q.nom_indicateur,
                        valeur=q.valeur,
                        methode=q.methode,
                        demande_id=demande_id,
                        groupe_id=groupe_id,
                    )
                )

            demande.version_modele = resultat.version_modele
            demande.etat = "PROPOSE"
            demande.message_erreur = None
            demande.date_debut = debut
            demande.date_fin = utcnow_naive()

            self.db.commit()
            self.db.refresh(demande)
            return demande
        except Exception:
            self.db.rollback()
            raise

    def _recalculer_qualite_ml(self, demande_id: int) -> None:
        """Recalcule les métriques de partition ML après déplacement manuel.

        Conserve le score silhouette (qui ne dépend que des clusters K-Means)
        et la référence ALEATOIRE initiale.
        """
        groupes = self.repo.list_groupes(demande_id)
        clusters = self.repo.list_clusters(demande_id)
        gpa_par_cluster = {}
        has_gpa = False
        for c in clusters:
            centre = c.centre_profil or {}
            if "gpa" in centre and centre["gpa"] is not None:
                gpa_par_cluster[c.id] = float(centre["gpa"])
                has_gpa = True
            else:
                gpa_par_cluster[c.id] = 0.0

        partition = []
        for g in groupes:
            for e in g.etudiants:
                partition.append(
                    (g.numero_groupe, e.cluster_id, gpa_par_cluster.get(e.cluster_id, 0.0))
                )

        if not partition:
            return

        # Supprime uniquement les anciennes métriques recalculables côté ML
        noms_recalculables = (
            "equilibre_tailles",
            "ecart_type_gpa_groupes",
            "ecart_type_gpa_estime_groupes",
            "diversite_clusters_moyenne",
        )
        self.db.query(QualiteGroupement).filter(
            QualiteGroupement.demande_id == demande_id,
            QualiteGroupement.methode == "ML",
            QualiteGroupement.nom_indicateur.in_(noms_recalculables),
        ).delete(synchronize_session=False)

        nouvelles = calculer_metriques_partition(
            partition,
            nb_clusters_total=len(clusters),
            methode="ML",
        )
        for q in nouvelles:
            if q.nom_indicateur == "ecart_type_gpa_groupes":
                if not has_gpa:
                    continue
                nom = "ecart_type_gpa_estime_groupes"
            else:
                nom = q.nom_indicateur
            self.db.add(
                QualiteGroupement(
                    nom_indicateur=nom,
                    valeur=q.valeur,
                    methode="ML",
                    demande_id=demande_id,
                    groupe_id=None,
                )
            )

    def lister_groupes(self, demande_id: int) -> List[GroupeCree]:
        self._get_demande_or_raise(demande_id)
        return self.repo.list_groupes(demande_id)

    def lister_clusters(self, demande_id: int) -> List[ClusterProfil]:
        self._get_demande_or_raise(demande_id)
        return self.repo.list_clusters(demande_id)

    def lister_qualite(self, demande_id: int) -> List[QualiteGroupement]:
        self._get_demande_or_raise(demande_id)
        return self.repo.list_qualites(demande_id)

    def expliquer(self, demande_id: int, id_etudiant: str) -> EtudiantGroupe:
        self._get_demande_or_raise(demande_id)
        affectation = self.repo.get_affectation(demande_id, id_etudiant)
        if affectation is None:
            raise RessourceNonTrouvee(
                f"Étudiant '{id_etudiant}' absent de la demande {demande_id}"
            )
        return affectation

    def deplacer_etudiant(self, demande_id: int, data: DeplacerIn) -> List[GroupeCree]:
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat != "PROPOSE":
            raise ConflitMetier("Déplacement possible seulement en état PROPOSE")

        cible = self.repo.get_groupe(data.groupe_cible_id)
        if cible is None or cible.demande_id != demande_id:
            raise RessourceNonTrouvee(
                f"Groupe cible {data.groupe_cible_id} introuvable dans cette demande"
            )

        affectation = self.repo.get_affectation(demande_id, data.id_etudiant)
        if affectation is None:
            raise RessourceNonTrouvee(
                f"Étudiant '{data.id_etudiant}' absent de la demande {demande_id}"
            )

        if affectation.groupe_id == cible.id:
            raise RequeteInvalide("L'étudiant appartient déjà à ce groupe")

        try:
            self.db.add(
                HistoriqueModification(
                    id_etudiant=data.id_etudiant,
                    id_enseignant=data.id_enseignant,
                    groupe_source_id=affectation.groupe_id,
                    groupe_cible_id=cible.id,
                    date_modification=utcnow_naive(),
                    demande_id=demande_id,
                )
            )
            affectation.groupe_id = cible.id
            affectation.affectation_manuelle = True
            affectation.explication = "Déplacé manuellement par l'enseignant"

            self.db.flush()
            self.db.expire_all()
            self._recalculer_qualite_ml(demande_id)
            self.db.commit()
            return self.repo.list_groupes(demande_id)
        except Exception:
            self.db.rollback()
            raise

    def valider_demande(self, demande_id: int) -> DemandeGroupement:
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat != "PROPOSE":
            raise ConflitMetier("Seule une proposition PROPOSE peut être validée")

        demande.etat = "VALIDE"
        self.db.commit()
        self.db.refresh(demande)
        return demande

    def supprimer_demande(self, demande_id: int) -> None:
        demande = self._get_demande_or_raise(demande_id)
        if demande.etat == "PUBLIE":
            raise ConflitMetier("Impossible de supprimer une demande publiée")
        try:
            self.repo.delete(demande)
        except Exception:
            self.db.rollback()
            raise
