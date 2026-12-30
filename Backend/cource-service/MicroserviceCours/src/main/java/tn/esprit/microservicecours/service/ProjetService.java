package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.entity.Projet;
import tn.esprit.microservicecours.repository.DemandeConstitutionRepository;
import tn.esprit.microservicecours.repository.LivrableRepository;
import tn.esprit.microservicecours.repository.ProjetRepository;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional
public class ProjetService {

    private final ProjetRepository projets;
    private final ModuleService modules;
    private final ClasseService classes;
    private final DemandeConstitutionRepository demandes;
    private final LivrableRepository livrables;

    public List<Projet> list(Long classeId) {
        return classeId == null ? projets.findAll() : projets.findByClasseId(classeId);
    }

    public Projet get(Long id) {
        return projets.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Projet introuvable"));
    }

    public Projet create(Projet projet) {
        verifier(projet);
        projet.setId(null);
        projet.setModule(modules.get(projet.getModule().getId()));
        projet.setClasse(classes.get(projet.getClasse().getId()));
        return projets.save(projet);
    }

    public Projet update(Long id, Projet data) {
        Projet projet = get(id);
        verifier(data);
        projet.setTitre(data.getTitre());
        projet.setDateDebut(data.getDateDebut());
        projet.setDateLimite(data.getDateLimite());
        projet.setTailleMin(data.getTailleMin());
        projet.setTailleMax(data.getTailleMax());
        projet.setModule(modules.get(data.getModule().getId()));
        projet.setClasse(classes.get(data.getClasse().getId()));
        return projets.save(projet);
    }

    public void delete(Long id) {
        Projet projet = get(id);
        if (!demandes.findByProjetId(id).isEmpty() || livrables.countByProjetId(id) > 0) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Ce projet a deja des groupes ou des livrables");
        }
        projets.delete(projet);
    }

    // Règles communes à la création et à la modification
    private void verifier(Projet p) {
        if (p.getModule() == null || p.getModule().getId() == null
                || p.getClasse() == null || p.getClasse().getId() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "module.id et classe.id sont obligatoires");
        }
        if (p.getTailleMin() != null && p.getTailleMax() != null && p.getTailleMin() > p.getTailleMax()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "tailleMin > tailleMax");
        }
        if (p.getDateDebut() != null && p.getDateLimite() != null && p.getDateDebut().isAfter(p.getDateLimite())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "dateDebut apres dateLimite");
        }
    }
}
