package tn.esprit.microservicecours.config;

import io.swagger.v3.oas.models.responses.ApiResponse;
import org.springdoc.core.customizers.OperationCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.bind.annotation.GetMapping;

/** Ajoute les codes d'erreur communs à chaque endpoint dans Swagger. */
@Configuration
public class OpenApiErreursConfig {

    @Bean
    public OperationCustomizer codesErreur() {
        return (operation, methode) -> {
            var reponses = operation.getResponses();
            if (reponses == null) {
                return operation;
            }
            reponses.putIfAbsent("401", new ApiResponse().description("Jeton absent, invalide ou expiré"));
            if (!methode.hasMethodAnnotation(GetMapping.class)) {
                reponses.putIfAbsent("403", new ApiResponse().description("Rôle insuffisant"));
                reponses.putIfAbsent("400", new ApiResponse().description("Requête invalide"));
                reponses.putIfAbsent("409", new ApiResponse().description("Conflit avec l'état actuel"));
            }
            if (methode.getMethodParameters().length > 0) {
                reponses.putIfAbsent("404", new ApiResponse().description("Ressource introuvable"));
            }
            return operation;
        };
    }
}
