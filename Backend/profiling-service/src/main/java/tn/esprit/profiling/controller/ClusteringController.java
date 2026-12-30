package tn.esprit.profiling.controller;

import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import tn.esprit.profiling.client.MlClusteringClient;
import tn.esprit.profiling.dto.CreateDemandeDto;
import tn.esprit.profiling.dto.DemandeDto;
import tn.esprit.profiling.dto.GroupeDto;

import java.util.List;

/** Passerelle profiling -> ML Clustering (appels synchrones via OpenFeign). */
@RestController
@RequestMapping("/api/profiles/clustering/demandes")
@RequiredArgsConstructor
public class ClusteringController {

    private final MlClusteringClient mlClient;

    @GetMapping("/{id}")                                   // démo : 200 ou 404
    public DemandeDto getDemande(@PathVariable int id) {
        return mlClient.findDemande(id);
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)                    // 201
    public DemandeDto create(@Valid @RequestBody CreateDemandeDto body) {
        return mlClient.createDemande(body);
    }

    @PostMapping("/{id}/executer")                         // 409 si déjà validée
    @ResponseStatus(HttpStatus.ACCEPTED)                   // 202
    public DemandeDto executer(@PathVariable int id,
                               @RequestParam(required = false) Integer nbEtudiantsTest) {
        return mlClient.executer(id, nbEtudiantsTest);
    }

    @GetMapping("/{id}/groupes")
    public List<GroupeDto> getGroupes(@PathVariable int id) {
        return mlClient.findGroupes(id);
    }
}
