package tn.esprit.microservicecours.controller;


import tn.esprit.microservicecours.entity.*;
import tn.esprit.microservicecours.repository.*;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import java.time.LocalDateTime;
import java.util.List;
import org.springframework.beans.factory.annotation.Value;
import tn.esprit.microservicecours.service.ConstitutionService;
import tn.esprit.microservicecours.service.ProjetService;
@RestController
@RequestMapping("/api/projects")
@RequiredArgsConstructor

public class ProjetController {

    private final ProjetService service;
    private final DemandeConstitutionRepository demandes;
    private final ConstitutionService constitution;

    @Value("${app.clustering.enabled:false}")
    private boolean clusteringEnabled;

    @GetMapping
    public List<Projet> list(@RequestParam(required = false) Long classeId) {
        return service.list(classeId);
    }

    @GetMapping("/{id}")
    public Projet get(@PathVariable Long id) {
        return service.get(id);
    }

    // Corps attendu : {"titre":"...","tailleMin":3,"tailleMax":5,"module":{"id":1},"classe":{"id":1}}
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Projet create(@Valid @RequestBody Projet projet) {
        return service.create(projet);
    }

    @PutMapping("/{id}")
    public Projet update(@PathVariable Long id, @Valid @RequestBody Projet projet) {
        return service.update(id, projet);
    }

    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        service.delete(id);
    }

    // Lancer une constitution : {"nombreGroupes":4,"poidsCriteres":"{\"gpa\":0.5}"}
    @PostMapping("/{id}/grouping-requests")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public DemandeConstitution requestGrouping(@PathVariable Long id, @Valid @RequestBody DemandeConstitution demande) {
        Projet projet = service.get(id);
        demande.setId(null);
        demande.setProjet(projet);
        demande.setDateDemande(LocalDateTime.now());
        demande.setStatut("EN_ATTENTE");
        if (!clusteringEnabled) return demandes.save(demande);   // services des collègues pas encore prêts
        return constitution.lancer(demande);
    }

    @GetMapping("/{id}/grouping-requests")
    public List<DemandeConstitution> listRequests(@PathVariable Long id) {
        service.get(id);
        return demandes.findByProjetId(id);
    }
}
