package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tn.esprit.microservicecours.dto.ContributionRequest;
import tn.esprit.microservicecours.entity.Contribution;
import tn.esprit.microservicecours.entity.Groupe;
import tn.esprit.microservicecours.event.PlatformEvent;
import tn.esprit.microservicecours.repository.ContributionRepository;

import java.time.LocalDateTime;
import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional
public class ContributionService {

    private final ContributionRepository contributions;
    private final GroupeAccessService acces;
    private final ApplicationEventPublisher events;

    public List<Contribution> list(Long groupeId) {
        acces.trouver(groupeId);
        return contributions.findByGroupeIdOrderByDateContributionDesc(groupeId);
    }

    public Contribution ajouter(Long groupeId, ContributionRequest request, Long etudiantId) {
        Groupe groupe = acces.groupePublieDe(groupeId, etudiantId);
        LocalDateTime maintenant = LocalDateTime.now(LivrableService.ZONE);
        Contribution contribution = contributions.save(new Contribution(null, etudiantId, request.type(),
                request.description(), maintenant, groupe));

        // Envoyé à la gamification après le commit (PlatformEventProducer)
        events.publishEvent(PlatformEvent.of(PlatformEvent.CONTRIBUTION, new PlatformEvent.ContributionEnregistree(
                groupeId, String.valueOf(etudiantId), request.type().name(),
                maintenant.atZone(LivrableService.ZONE).toInstant())));
        return contribution;
    }
}
