package tn.esprit.microservicecours.dto;

import jakarta.validation.constraints.NotNull;

/** Corps de POST /api/deliverables/{id}/submissions */
public record RenduRequest(@NotNull(message = "groupeId est obligatoire") Long groupeId, String lien) {}
