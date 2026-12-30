package tn.esprit.microservicecours.dto;

import jakarta.validation.constraints.NotNull;
import tn.esprit.microservicecours.entity.TypeContribution;

/** Corps de POST /api/groups/{id}/contributions */
public record ContributionRequest(@NotNull(message = "type est obligatoire") TypeContribution type, String description) {}
