package tn.esprit.gamification.security;

import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Component;
import tn.esprit.gamification.exception.ApiException;
import org.springframework.http.HttpStatus;

import java.util.Set;
import java.util.stream.Collectors;

@Component
public class CurrentUserProvider {

    public CurrentUser get() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (!(auth instanceof JwtAuthenticationToken token)) {
            throw new ApiException(HttpStatus.UNAUTHORIZED, "Utilisateur non authentifié");
        }
        Jwt jwt = token.getToken();
        String name = jwt.getClaimAsString("name");
        if (name == null || name.isBlank()) {
            name = jwt.getClaimAsString("preferred_username");
        }
        Set<String> roles = auth.getAuthorities().stream()
                .map(GrantedAuthority::getAuthority)
                .collect(Collectors.toSet());
        // Numéro d'étudiant commun à tous les services (claim ajouté par Keycloak) ; sinon l'identifiant Keycloak
        String etudiantId = jwt.getClaimAsString("etudiant_id");
        String userId = (etudiantId == null || etudiantId.isBlank()) ? jwt.getSubject() : etudiantId;
        return new CurrentUser(userId, name, roles);
    }
}
