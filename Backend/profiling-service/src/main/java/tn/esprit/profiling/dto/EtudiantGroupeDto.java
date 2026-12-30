package tn.esprit.profiling.dto;

public record EtudiantGroupeDto(
        Integer idEtudiant,
        Integer clusterId,
        Double distanceCentre,
        String explication,
        Boolean affectationManuelle) {}
