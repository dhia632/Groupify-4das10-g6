package tn.esprit.microservicecours.service;

import feign.FeignException;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.client.MlClient;
import tn.esprit.microservicecours.client.ProfilingClient;
import tn.esprit.microservicecours.dto.ClusteringRequest;
import tn.esprit.microservicecours.dto.ClusteringResponse;
import tn.esprit.microservicecours.dto.PageEtudiants;
import tn.esprit.microservicecours.entity.DemandeConstitution;
import tn.esprit.microservicecours.entity.Projet;
import tn.esprit.microservicecours.repository.DemandeConstitutionRepository;

import java.util.ArrayList;
import java.util.List;

/**
 * Course -> Profiling (étudiants de la classe) -> ML (groupes), avec OpenFeign.
 * Pas de @Transactional ici : la demande doit être en base AVANT l'appel à ML, car l'événement
 * "groups.created" peut arriver avant la réponse HTTP.
 */
@Service
@RequiredArgsConstructor
public class ConstitutionService {
    private static final int TAILLE_PAGE = 100;

    private final DemandeConstitutionRepository demandes;
    private final ProfilingClient profilingClient;
    private final MlClient mlClient;
    private final GroupesProposesService groupesProposes;

    public DemandeConstitution lancer(DemandeConstitution demande) {
        if (demande.getIdEnseignant() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "idEnseignant est obligatoire");
        }
        Projet projet = demande.getProjet();
        List<Long> etudiantIds = etudiantsDeLaClasse(projet.getClasse().getId());
        if (etudiantIds.size() < 2) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "Il faut au moins 2 etudiants dans la classe (trouves : " + etudiantIds.size() + ")");
        }

        demandes.save(demande);
        ClusteringResponse reponse;
        try {
            reponse = mlClient.cluster(new ClusteringRequest(projet.getModule().getId(), demande.getIdEnseignant(),
                    demande.getId(), demande.getNombreGroupes(), projet.getTailleMin(), projet.getTailleMax(),
                    demande.getPoidsCriteres(), etudiantIds));
        } catch (FeignException e) {
            // Refus clair (4xx, 5xx) : aucun groupe chez ML, on ne garde pas la demande.
            // Réponse perdue (délai dépassé) : la demande reste EN_ATTENTE et l'événement la complétera.
            if (e.status() >= 400) {
                demandes.delete(demande);
            }
            throw e;
        }
        groupesProposes.enregistrer(demande.getId(), reponse.groupes());
        return demandes.findById(demande.getId()).orElseThrow();
    }

    private List<Long> etudiantsDeLaClasse(Long classeId) {
        List<Long> ids = new ArrayList<>();
        int page = 0;
        PageEtudiants resultat;
        do {
            resultat = profilingClient.findByClasse(classeId, page++, TAILLE_PAGE, "id");
            for (PageEtudiants.Etudiant etudiant : resultat.content()) {
                // Une ancienne version de Profiling ignore le filtre et renvoie tout le monde
                if (!classeId.equals(etudiant.classId())) {
                    throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,
                            "Profiling n'a pas filtre les etudiants par classe");
                }
                ids.add(numero(etudiant.studentId()));
            }
        } while (page < resultat.totalPages());
        return ids;
    }

    private static Long numero(String studentId) {
        try {
            return Long.valueOf(studentId);
        } catch (NumberFormatException e) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,
                    "Identifiant etudiant non numerique dans Profiling : " + studentId);
        }
    }
}
