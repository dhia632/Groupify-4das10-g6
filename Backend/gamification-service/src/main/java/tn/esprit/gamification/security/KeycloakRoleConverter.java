package tn.esprit.gamification.security;

import org.springframework.core.convert.converter.Converter;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.jwt.Jwt;

import java.util.*;

/**
 * Convertit les rôles Keycloak du JWT en autorités Spring Security.
 * Deux emplacements sont lus : les rôles du client "apiGateway" (resource_access.apiGateway.roles)
 * et les rôles de realm (realm_access.roles). STUDENT -> ROLE_STUDENT.
 */
public class KeycloakRoleConverter implements Converter<Jwt, Collection<GrantedAuthority>> {

    private static final String CLIENT_ID = "apiGateway";

    @Override
    public Collection<GrantedAuthority> convert(Jwt jwt) {
        Set<GrantedAuthority> authorities = new HashSet<>();
        addRoles(jwt.getClaimAsMap("realm_access"), authorities);
        Map<String, Object> resourceAccess = jwt.getClaimAsMap("resource_access");
        if (resourceAccess != null) {
            addRoles(resourceAccess.get(CLIENT_ID), authorities);
        }
        return authorities;
    }

    private static void addRoles(Object access, Set<GrantedAuthority> authorities) {
        if (access instanceof Map<?, ?> map && map.get("roles") instanceof Collection<?> roles) {
            for (Object role : roles) {
                authorities.add(new SimpleGrantedAuthority("ROLE_" + role.toString().toUpperCase(Locale.ROOT)));
            }
        }
    }
}
