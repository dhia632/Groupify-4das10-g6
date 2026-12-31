package tn.esprit.microservicecours.service;

import jakarta.persistence.EntityManager;
import jakarta.persistence.LockModeType;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tn.esprit.microservicecours.dto.GroupeProposeDto;
import tn.esprit.microservicecours.entity.Affectation;
import tn.esprit.microservicecours.entity.DemandeConstitution;
import tn.esprit.microservicecours.entity.EvenementTraite;
import tn.esprit.microservicecours.entity.Groupe;
import tn.esprit.microservicecours.entity.VersionGroupes;
import tn.esprit.microservicecours.event.GroupesCreesMessage;
import tn.esprit.microservicecours.repository.AffectationRepository;
import tn.esprit.microservicecours.repository.DemandeConstitutionRepository;
import tn.esprit.microservicecours.repository.EvenementTraiteRepository;
import tn.esprit.microservicecours.repository.GroupeRepository;
import tn.esprit.microservicecours.repository.VersionGroupesRepository;

import java.time.LocalDateTime;
import java.util.List;

/** Enregistre les groupes de ML une seule fois, qu'ils arrivent par HTTP ou par RabbitMQ. */
@Service
@RequiredArgsConstructor
@Transactional
public class GroupesProposesService {
    private final DemandeConstitutionRepository demandes;
    private final VersionGroupesRepository versions;
    private final GroupeRepository groupes;
    private final AffectationRepository affectations;
    private final EvenementTraiteRepository evenements;
    private final EntityManager entityManager;

    /** @return false si les groupes de cette demande sont déjà enregistrés. */
    public boolean enregistrer(Long demandeId, List<GroupeProposeDto> proposes) {
        DemandeConstitution demande = demandes.findById(demandeId)
                .orElseThrow(() -> new IllegalStateException("Demande inconnue : " + demandeId));
        // Verrou : la réponse HTTP et l'événement peuvent arriver en même temps
        entityManager.refresh(demande, LockModeType.PESSIMISTIC_WRITE);
        if (!"EN_ATTENTE".equals(demande.getStatut())) {
            return false;
        }
        VersionGroupes version = versions.save(
                new VersionGroupes(null, 1, LocalDateTime.now(), "ALGORITHME", false, demande));
        for (GroupeProposeDto g : proposes) {
            Groupe groupe = groupes.save(
                    new Groupe(null, g.nom(), "PROPOSE", g.ecartTypeGpa(), g.indiceDiversite(), version));
            for (Long etudiantId : g.etudiantIds()) {
                affectations.save(new Affectation(null, etudiantId, "ALGORITHME", LocalDateTime.now(), groupe));
            }
        }
        demande.setStatut("PROPOSEE");
        return true;
    }

    /** Traitement idempotent : l'eventId et les groupes sont enregistrés dans la même transaction. */
    public String traiter(GroupesCreesMessage message) {
        if (evenements.existsById(message.eventId())) {
            return "doublon ignore";
        }
        evenements.save(new EvenementTraite(message.eventId(), message.eventType(), LocalDateTime.now()));
        return enregistrer(message.payload().groupingRequestId(), message.payload().versDto())
                ? "groupes enregistres" : "groupes deja recus par HTTP";
    }
}
