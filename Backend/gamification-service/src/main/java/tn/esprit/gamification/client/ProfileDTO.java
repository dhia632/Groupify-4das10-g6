package tn.esprit.gamification.client;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/** Réponse de GET /api/profiles/{studentId} du Profiling Service (champs utiles seulement). */
@JsonIgnoreProperties(ignoreUnknown = true)
public record ProfileDTO(String studentId, String status, int completionRate) {
}
