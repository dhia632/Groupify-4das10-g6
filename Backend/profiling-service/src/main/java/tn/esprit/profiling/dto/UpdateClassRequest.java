package tn.esprit.profiling.dto;

import jakarta.validation.constraints.Positive;

/** classId = numéro de la classe dans Course ; null = retirer l'étudiant de sa classe. */
public record UpdateClassRequest(@Positive Long classId) {
}
