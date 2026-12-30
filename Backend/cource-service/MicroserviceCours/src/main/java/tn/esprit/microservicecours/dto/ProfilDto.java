package tn.esprit.microservicecours.dto;

import java.util.List;
import java.util.Map;

public record ProfilDto(Long etudiantId, Double gpa, Map<String, Integer> competences,
                        Map<String, Integer> stylesApprentissage, List<String> centresInteret) {}