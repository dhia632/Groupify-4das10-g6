package tn.esprit.gamification.messaging.event;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

import java.util.List;

/** Message publié par le Course / Group Service sur l'exchange fanout "groupes.publies". */
@JsonIgnoreProperties(ignoreUnknown = true)
public record GroupesPubliesMessage(Long demandeId, Long projetId, Long classeId, List<GroupeInfo> groupes) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record GroupeInfo(Long groupeId, String nom, List<Long> etudiantIds) {
    }
}
