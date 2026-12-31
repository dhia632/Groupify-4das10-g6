package tn.esprit.microservicecours.dto;

import java.util.List;

/** Page renvoyée par Profiling : GET /api/profiles?classId= (seuls les champs utiles). */
public record PageEtudiants(List<Etudiant> content, int totalPages) {
    public record Etudiant(String studentId, Long classId) {}
}
