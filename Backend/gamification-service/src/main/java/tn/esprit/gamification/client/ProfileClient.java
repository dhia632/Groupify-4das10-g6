package tn.esprit.gamification.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

/** Appel synchrone vers le Profiling Service, trouvé par son nom dans Eureka. */
@FeignClient(name = "profiling-service", fallbackFactory = ProfileClientFallbackFactory.class)
public interface ProfileClient {

    @GetMapping("/api/profiles/{studentId}")
    ProfileDTO getProfile(@PathVariable("studentId") String studentId);
}
