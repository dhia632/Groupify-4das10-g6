package tn.esprit.microservicecours.controller;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@OpenAPIDefinition(
        info = @Info(
                title = "Course / Group Service",
                version = "1.0",
                description = "Bienvenue sur l'API du Course / Group Service. "
                        + "Gestion des modules, classes, projets et groupes d'apprentissage."
        )
)
@RestController
@RequestMapping("/api/modules")
@Tag(name = "Message", description = "Endpoint de test")
public class MessageController {

    @GetMapping("/message")
    @Operation(summary = "Afficher un message de test")
    public Map<String, String> message() {
        return Map.of("message", "Course / Group Service fonctionne correctement");
    }
}