package tn.esprit.gamification.client;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/** Réponse de GET /api/projects/{id} du Course / Group Service (champs utiles seulement). */
@JsonIgnoreProperties(ignoreUnknown = true)
public record ProjectDTO(Long id, String titre, ModuleDTO module) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record ModuleDTO(Long id, String code) {
    }

    public Long moduleId() {
        return module == null ? null : module.id();
    }
}
