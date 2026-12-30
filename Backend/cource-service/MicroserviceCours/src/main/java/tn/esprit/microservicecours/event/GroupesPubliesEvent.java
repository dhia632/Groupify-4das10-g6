package tn.esprit.microservicecours.event;

import java.util.List;

public record GroupesPubliesEvent(Long demandeId, Long projetId, Long classeId,
                                  List<GroupeInfo> groupes) {
    public record GroupeInfo(Long groupeId, String nom, List<Long> etudiantIds) {}
}
