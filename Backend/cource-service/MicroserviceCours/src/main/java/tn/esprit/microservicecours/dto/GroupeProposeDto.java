package tn.esprit.microservicecours.dto;
import java.util.List;
public record GroupeProposeDto(String nom, Double ecartTypeGpa, Double indiceDiversite,
                               List<Long> etudiantIds) {}