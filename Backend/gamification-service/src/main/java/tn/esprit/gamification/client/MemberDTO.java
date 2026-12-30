package tn.esprit.gamification.client;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/** Un élément de GET /api/groups/{id}/members du Course / Group Service. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record MemberDTO(Long etudiantId) {
}
