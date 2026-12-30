package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.dto.RenduRequest;
import tn.esprit.microservicecours.entity.Groupe;
import tn.esprit.microservicecours.entity.Livrable;
import tn.esprit.microservicecours.entity.Rendu;
import tn.esprit.microservicecours.event.PlatformEvent;
import tn.esprit.microservicecours.repository.LivrableRepository;
import tn.esprit.microservicecours.repository.RenduRepository;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional
public class LivrableService {

    // Dans Docker l'horloge est en UTC : on fixe l'heure de Tunis pour comparer avec la date limite
    static final ZoneId ZONE = ZoneId.of("Africa/Tunis");

    private final LivrableRepository livrables;
    private final RenduRepository rendus;
    private final ProjetService projets;
    private final GroupeAccessService acces;
    private final ApplicationEventPublisher events;

    // ---------------------------------------------------------------- CRUD (enseignant)

    public List<Livrable> listByProjet(Long projetId) {
        projets.get(projetId);
        return livrables.findByProjetIdOrderByDateLimiteAsc(projetId);
    }

    public Livrable get(Long id) {
        return livrables.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Livrable introuvable"));
    }

    public Livrable create(Long projetId, Livrable livrable) {
        livrable.setId(null);
        livrable.setProjet(projets.get(projetId));
        return livrables.save(livrable);
    }

    public Livrable update(Long id, Livrable data) {
        Livrable livrable = get(id);
        livrable.setTitre(data.getTitre());
        livrable.setDescription(data.getDescription());
        livrable.setDateLimite(data.getDateLimite());
        return livrables.save(livrable);
    }

    public void delete(Long id) {
        Livrable livrable = get(id);
        if (rendus.existsByLivrableId(id)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Livrable deja rendu par un groupe");
        }
        livrables.delete(livrable);
    }

    // ---------------------------------------------------------------- rendu (étudiant)

    public List<Rendu> listRendus(Long livrableId) {
        get(livrableId);
        return rendus.findByLivrableId(livrableId);
    }

    public List<Rendu> listRendusDuGroupe(Long groupeId) {
        acces.trouver(groupeId);
        return rendus.findByGroupeId(groupeId);
    }

    public Rendu rendre(Long livrableId, RenduRequest request, Long etudiantId) {
        Livrable livrable = get(livrableId);
        Groupe groupe = acces.groupePublieDe(request.groupeId(), etudiantId);

        Long projetId = livrable.getProjet().getId();
        if (!projetId.equals(groupe.getVersion().getDemande().getProjet().getId())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Ce livrable n'est pas celui de votre projet");
        }
        if (rendus.existsByLivrableIdAndGroupeId(livrableId, groupe.getId())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Livrable deja rendu");
        }

        LocalDateTime maintenant = LocalDateTime.now(ZONE);
        boolean enRetard = maintenant.isAfter(livrable.getDateLimite());   // accepté, mais signalé
        Rendu rendu = rendus.save(new Rendu(null, request.lien(), maintenant, enRetard, etudiantId, livrable, groupe));

        // Envoyé à la gamification après le commit (PlatformEventProducer)
        events.publishEvent(PlatformEvent.of(PlatformEvent.LIVRABLE_RENDU, new PlatformEvent.LivrableRendu(
                groupe.getId(), livrableId,
                livrable.getDateLimite().atZone(ZONE).toInstant(),
                maintenant.atZone(ZONE).toInstant(),
                livrables.countByProjetId(projetId))));
        return rendu;
    }
}
