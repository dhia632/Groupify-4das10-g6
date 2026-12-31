package tn.esprit.microservicecours.dto;
import java.util.List;
/** Corps de POST /api/clustering : ML reçoit les identifiants et lit lui-même les profils. */
public record ClusteringRequest(Long idCours, Integer idEnseignant, Long demandeId, Integer nombreGroupes,
                                Integer tailleMin, Integer tailleMax, String poidsCriteres,
                                List<Long> etudiantIds) {}