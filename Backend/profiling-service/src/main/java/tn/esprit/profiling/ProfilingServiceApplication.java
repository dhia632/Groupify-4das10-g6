package tn.esprit.profiling;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.servers.Server;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.client.discovery.EnableDiscoveryClient;
import org.springframework.cloud.openfeign.EnableFeignClients;

@OpenAPIDefinition(
        info = @Info(title = "Profiling Service", version = "1.0", description = "Gestion des profils étudiants"),
        servers = @Server(url = "${GATEWAY_PUBLIC_URL:http://localhost:8080}", description = "API Gateway")
)
@SpringBootApplication
@EnableDiscoveryClient
@EnableFeignClients   // active les clients Feign (package tn.esprit.profiling.client)
public class ProfilingServiceApplication {

    public static void main(String[] args) {
        SpringApplication.run(ProfilingServiceApplication.class, args);
    }
}
