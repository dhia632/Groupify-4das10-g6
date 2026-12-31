"""Construction des enveloppes d'événements publiés après validation."""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence
import uuid

from app.models import DemandeGroupement, GroupeCree
from app.services.clustering_service import GroupeResume


def build_groups_created_event(
    event_type: str,
    demande: DemandeGroupement,
    groupes: Sequence[GroupeResume],
    demande_course_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Événement `groups.created`, dans l'enveloppe commune de l'exchange `platform.events`.

    `groupingRequestId` est vide si la demande ne vient pas de Course : Course l'ignore alors.
    """
    return {
        "eventId": str(uuid.uuid4()),
        "eventType": event_type,
        "occurredAt": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "groupingRequestId": demande_course_id,
            "clusteringRequestId": demande.id,
            "courseId": demande.id_cours,
            "groups": [
                {
                    "defaultName": g.nom,
                    "memberIds": g.etudiant_ids,
                    "gpaStdDev": g.ecart_type_gpa,
                    "diversityIndex": g.indice_diversite,
                }
                for g in groupes
            ],
        },
    }


def build_groups_validated_event(
    event_type: str,
    demande: DemandeGroupement,
    groupes: Sequence[GroupeCree],
) -> Dict[str, Any]:
    """Construit le payload JSON de l'événement de validation (format documenté dans CONTRATS.md)."""
    groupes_payload = []
    membres_payload = []
    for groupe in groupes:
        membres_groupe = [
            {
                "idEtudiant": e.id_etudiant,
                "clusterId": e.cluster_id,
                "affectationManuelle": bool(e.affectation_manuelle),
            }
            for e in groupe.etudiants
        ]
        groupes_payload.append(
            {
                "id": groupe.id,
                "numeroGroupe": groupe.numero_groupe,
                "nombreMembres": len(membres_groupe),
                "membres": membres_groupe,
            }
        )
        for m in membres_groupe:
            membres_payload.append({**m, "groupeId": groupe.id, "numeroGroupe": groupe.numero_groupe})

    return {
        "eventId": str(uuid.uuid4()),
        "eventType": event_type,
        "occurredAt": datetime.now(timezone.utc).isoformat(),
        "demande": {
            "id": demande.id,
            "algorithme": demande.algorithme,
            "etat": demande.etat,
            "versionModele": demande.version_modele,
            "graineAleatoire": demande.graine_aleatoire,
        },
        "cours": {
            "idCours": demande.id_cours,
        },
        "groupes": groupes_payload,
        "membres": membres_payload,
    }
