package tn.esprit.microservicecours.dto;
import java.util.List;
public record ClusteringRequest(Integer nombreGroupes, Integer tailleMin, Integer tailleMax,
                                String poidsCriteres, List<ProfilDto> profils) {}