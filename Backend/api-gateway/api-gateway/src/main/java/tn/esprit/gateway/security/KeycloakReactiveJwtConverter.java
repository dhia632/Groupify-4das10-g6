package tn.esprit.gateway.security;

import org.springframework.core.convert.converter.Converter;
import org.springframework.security.authentication.AbstractAuthenticationToken;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import reactor.core.publisher.Mono;

import java.util.*;

/**
 * Rôles Keycloak -> autorités ROLE_xxx. Spring ne lit pas ces claims tout seul.
 * Deux emplacements : rôles du client "apiGateway" (resource_access.apiGateway.roles) et rôles de realm (realm_access.roles).
 */
public class KeycloakReactiveJwtConverter implements Converter<Jwt, Mono<AbstractAuthenticationToken>> {

    private static final String CLIENT_ID = "apiGateway";

    @Override
    public Mono<AbstractAuthenticationToken> convert(Jwt jwt) {
        Set<GrantedAuthority> authorities = new HashSet<>();
        addRoles(jwt.getClaimAsMap("realm_access"), authorities);
        Map<String, Object> resourceAccess = jwt.getClaimAsMap("resource_access");
        if (resourceAccess != null) {
            addRoles(resourceAccess.get(CLIENT_ID), authorities);
        }
        return Mono.just(new JwtAuthenticationToken(jwt, authorities, jwt.getClaimAsString("preferred_username")));
    }

    private static void addRoles(Object access, Set<GrantedAuthority> authorities) {
        if (access instanceof Map<?, ?> map && map.get("roles") instanceof Collection<?> roles) {
            roles.forEach(r -> authorities.add(new SimpleGrantedAuthority("ROLE_" + r.toString().toUpperCase(Locale.ROOT))));
        }
    }
}
