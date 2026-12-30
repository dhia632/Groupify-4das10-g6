package tn.esprit.profiling.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.*;
import tn.esprit.profiling.dto.CreateDemandeDto;
import tn.esprit.profiling.dto.DemandeDto;
import tn.esprit.profiling.dto.GroupeDto;

import java.util.List;

/**
 * name = nom sous lequel ML Clustering s'enregistre dans Eureka
 * (app_name côté Python). Aucune URL ni port en dur.
 */
@FeignClient(name = "ml-clustering-engine")
public interface MlClusteringClient {

    @GetMapping("/api/clustering/demandes/{id}")
    DemandeDto findDemande(@PathVariable("id") int id);

    @PostMapping("/api/clustering/demandes")
    DemandeDto createDemande(@RequestBody CreateDemandeDto body);

    // le paramètre s'appelle nb_etudiants_test côté FastAPI
    @PostMapping("/api/clustering/demandes/{id}/executer")
    DemandeDto executer(@PathVariable("id") int id,
                        @RequestParam(value = "nb_etudiants_test", required = false) Integer nbEtudiantsTest);

    @GetMapping("/api/clustering/demandes/{id}/groupes")
    List<GroupeDto> findGroupes(@PathVariable("id") int id);
}
