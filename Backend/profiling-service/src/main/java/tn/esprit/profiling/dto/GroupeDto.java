package tn.esprit.profiling.dto;

import java.util.List;

public record GroupeDto(Long id, Integer numeroGroupe, List<EtudiantGroupeDto> etudiants) {}
