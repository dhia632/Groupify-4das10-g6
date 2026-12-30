"""Construction des enveloppes d'événements publiés après validation."""
from datetime import datetime, timezone
from typing import Any, Dict, Sequence
import uuid

from app.models import DemandeGroupement, GroupeCree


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
