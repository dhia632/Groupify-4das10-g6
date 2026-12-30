package tn.esprit.gamification.client;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/**
 * Réponse de GET /api/groups/{id} du Course / Group Service.
 * Le module n'est pas directement dans le groupe : groupe -> version -> demande -> projet -> module.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record GroupDTO(Long id, String nom, VersionDTO version) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record VersionDTO(Boolean publiee, DemandeDTO demande) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record DemandeDTO(ProjectDTO projet) {
    }

    /** Identifiant du module (appelé courseId dans la gamification), ou null s'il manque dans la réponse. */
    public Long moduleId() {
        if (version == null || version.demande() == null || version.demande().projet() == null) {
            return null;
        }
        return version.demande().projet().moduleId();
    }

    /** Seuls les groupes validés par l'enseignant donnent une équipe. */
    public boolean estPublie() {
        return version != null && Boolean.TRUE.equals(version.publiee());
    }
}
