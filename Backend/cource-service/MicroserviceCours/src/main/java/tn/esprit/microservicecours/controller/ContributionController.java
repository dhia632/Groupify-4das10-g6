package tn.esprit.microservicecours.controller;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import tn.esprit.microservicecours.dto.ContributionRequest;
import tn.esprit.microservicecours.entity.Contribution;
import tn.esprit.microservicecours.service.ContributionService;
import tn.esprit.microservicecours.service.GroupeAccessService;

import java.util.List;

@Tag(name = "Contributions", description = "Travail déclaré par les étudiants")
@RestController
@RequestMapping("/api/groups/{groupeId}/contributions")
@RequiredArgsConstructor
public class ContributionController {

    private final ContributionService service;

    @GetMapping
    public List<Contribution> list(@PathVariable Long groupeId) {
        return service.list(groupeId);
    }

    // Corps attendu : {"type":"COMMIT","description":"Page de connexion"}
    @Operation(summary = "Déclarer une contribution (étudiant membre du groupe ; publie contribution.recorded)")
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Contribution ajouter(@PathVariable Long groupeId, @Valid @RequestBody ContributionRequest request,
                                @AuthenticationPrincipal Jwt jwt) {
        return service.ajouter(groupeId, request, GroupeAccessService.etudiantId(jwt));
    }
}
