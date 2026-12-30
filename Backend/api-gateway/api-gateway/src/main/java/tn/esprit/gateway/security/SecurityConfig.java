package tn.esprit.gateway.security;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.reactive.EnableWebFluxSecurity;
import org.springframework.security.config.web.server.ServerHttpSecurity;
import org.springframework.security.web.server.SecurityWebFilterChain;

/**
 * Première barrière de sécurité : toute requête /api/** doit porter un JWT Keycloak valide.
 * Le jeton est transmis tel quel (en-tête Authorization) au Gamification Service,
 * qui vérifie lui-même les rôles (défense en profondeur).
 * Désactivée uniquement avec le profil "local" (voir LocalSecurityConfig).
 */
@Configuration
@Profile("!local")
@EnableWebFluxSecurity
public class SecurityConfig {

    @Bean
    public SecurityWebFilterChain securityWebFilterChain(ServerHttpSecurity http) {
        return http
                .csrf(ServerHttpSecurity.CsrfSpec::disable)
                .cors(Customizer.withDefaults())
                .authorizeExchange(ex -> ex
                        .pathMatchers(HttpMethod.OPTIONS, "/**").permitAll()
                        .pathMatchers("/actuator/health/**", "/actuator/info", "/fallback/**").permitAll()
                        .pathMatchers("/swagger-ui.html", "/swagger-ui/**", "/v3/api-docs/**",
                                "/webjars/**", "/docs/**").permitAll()
                        .pathMatchers("/actuator/gateway/**").hasRole("ADMIN")
                        // 1er contrôle des rôles, par URL (le microservice refait le contrôle avec @PreAuthorize).
                        // L'ordre compte : la première règle qui correspond s'applique.
                        .pathMatchers(HttpMethod.POST, "/api/gamification/avatars/**").hasRole("ADMIN")
                        .pathMatchers(HttpMethod.DELETE, "/api/gamification/avatars/**").hasRole("ADMIN")
                        .pathMatchers(HttpMethod.POST, "/api/gamification/badges/**",
                                "/api/gamification/players/*/badges/*",
                                "/api/gamification/teams/sync/**").hasAnyRole("TEACHER", "ADMIN")
                        .pathMatchers(HttpMethod.PUT, "/api/gamification/badges/**").hasAnyRole("TEACHER", "ADMIN")
                        .pathMatchers(HttpMethod.DELETE, "/api/gamification/badges/**").hasAnyRole("TEACHER", "ADMIN")
                        .pathMatchers("/api/gamification/dev/**").hasAnyRole("TEACHER", "ADMIN")
                        .anyExchange().authenticated())
                .oauth2ResourceServer(oauth -> oauth.jwt(jwt ->
                        jwt.jwtAuthenticationConverter(new KeycloakReactiveJwtConverter())))
                .build();
    }
}
