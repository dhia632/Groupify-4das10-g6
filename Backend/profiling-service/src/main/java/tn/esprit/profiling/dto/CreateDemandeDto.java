package tn.esprit.profiling.dto;

import jakarta.validation.constraints.NotNull;

import java.util.List;

/** Corps envoyé à ML Clustering : POST /api/clustering/demandes */
public record CreateDemandeDto(
        @NotNull Integer idCours,
        @NotNull Integer idEnseignant,
        String algorithme,          // défaut côté ML : KMEANS
        Integer nombreGroupes,
        Integer tailleGroupe,
        Integer graineAleatoire,    // défaut côté ML : 42
        List<CritereDto> criteres) {}
