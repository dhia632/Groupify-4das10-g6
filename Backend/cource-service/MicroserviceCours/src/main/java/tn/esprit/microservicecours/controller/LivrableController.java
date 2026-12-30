package tn.esprit.microservicecours.controller;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import tn.esprit.microservicecours.dto.RenduRequest;
import tn.esprit.microservicecours.entity.Livrable;
import tn.esprit.microservicecours.entity.Rendu;
import tn.esprit.microservicecours.service.GroupeAccessService;
import tn.esprit.microservicecours.service.LivrableService;

import java.util.List;

@Tag(name = "Livrables", description = "Livrables d'un projet et rendus des groupes")
@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class LivrableController {

    private final LivrableService service;

    @GetMapping("/projects/{projetId}/deliverables")
    public List<Livrable> list(@PathVariable Long projetId) {
        return service.listByProjet(projetId);
    }

    // Corps attendu : {"titre":"Rapport","dateLimite":"2027-01-10T23:59:00"}
    @PostMapping("/projects/{projetId}/deliverables")
    @ResponseStatus(HttpStatus.CREATED)
    public Livrable create(@PathVariable Long projetId, @Valid @RequestBody Livrable livrable) {
        return service.create(projetId, livrable);
    }

    @GetMapping("/deliverables/{id}")
    public Livrable get(@PathVariable Long id) {
        return service.get(id);
    }

    @PutMapping("/deliverables/{id}")
    public Livrable update(@PathVariable Long id, @Valid @RequestBody Livrable livrable) {
        return service.update(id, livrable);
    }

    @Operation(summary = "Supprimer un livrable (409 s'il est déjà rendu)")
    @DeleteMapping("/deliverables/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        service.delete(id);
    }

    @Operation(summary = "Rendre un livrable (étudiant membre du groupe ; publie deliverable.submitted)")
    @PostMapping("/deliverables/{id}/submissions")
    @ResponseStatus(HttpStatus.CREATED)
    public Rendu rendre(@PathVariable Long id, @Valid @RequestBody RenduRequest request,
                        @AuthenticationPrincipal Jwt jwt) {
        return service.rendre(id, request, GroupeAccessService.etudiantId(jwt));
    }

    @GetMapping("/deliverables/{id}/submissions")
    public List<Rendu> rendus(@PathVariable Long id) {
        return service.listRendus(id);
    }

    @GetMapping("/groups/{groupeId}/submissions")
    public List<Rendu> rendusDuGroupe(@PathVariable Long groupeId) {
        return service.listRendusDuGroupe(groupeId);
    }
}
