package tn.esprit.microservicecours.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import tn.esprit.microservicecours.dto.PageEtudiants;

@FeignClient(name = "profiling-service")
public interface ProfilingClient {
    @GetMapping("/api/profiles")
    PageEtudiants findByClasse(@RequestParam("classId") Long classeId, @RequestParam("page") int page,
                               @RequestParam("size") int size, @RequestParam("sort") String sort);
}