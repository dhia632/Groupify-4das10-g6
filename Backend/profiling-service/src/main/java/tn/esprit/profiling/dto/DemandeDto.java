package tn.esprit.profiling.dto;

import java.time.LocalDateTime;
import java.util.List;

/** Réponse JSON de ML Clustering : GET /api/clustering/demandes/{id} */
public record DemandeDto(
        Long id,
        Integer idCours,
        Integer idEnseignant,
        String algorithme,
        Integer nombreGroupes,
        Integer tailleGroupe,
        Integer graineAleatoire,
        String etat,
        LocalDateTime dateCreation,
        List<CritereDto> criteres) {}
