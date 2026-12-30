package tn.esprit.microservicecours.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import tn.esprit.microservicecours.dto.ProfilDto;
import java.util.List;

@FeignClient(name = "profiling-service")
public interface ProfilingClient {
    @GetMapping("/api/profiles")
    List<ProfilDto> findByClasse(@RequestParam("classeId") Long classeId);
}