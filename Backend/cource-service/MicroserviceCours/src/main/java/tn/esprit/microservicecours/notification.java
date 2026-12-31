package tn.esprit.microservicecours;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.servers.Server;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.security.SecurityRequirement;
import io.swagger.v3.oas.models.security.SecurityScheme;
import java.util.List;

@Configuration
public class notification {

    @Bean
    public OpenAPI courseOpenAPI(@Value("${GATEWAY_PUBLIC_URL:http://localhost:8080}") String gatewayUrl) {
        return new OpenAPI()
                .info(new Info()
                        .title("Course / Group Service")
                        .version("1.0")
                        .description("Bienvenue sur l'API du Course / Group Service. "
                                + "Gestion des modules, classes, projets et groupes d'apprentissage."))
                .servers(List.of(new Server()
                        .url(gatewayUrl)
                        .description("API Gateway")))
                .components(new Components().addSecuritySchemes("bearer",
                        new SecurityScheme().type(SecurityScheme.Type.HTTP)
                                .scheme("bearer").bearerFormat("JWT")))
                .addSecurityItem(new SecurityRequirement().addList("bearer"));
    }
}