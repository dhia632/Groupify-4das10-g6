package tn.esprit.gamification.client;

import feign.FeignException;
import org.springframework.cloud.openfeign.FallbackFactory;
import org.springframework.stereotype.Component;
import tn.esprit.gamification.exception.ApiException;

/** Profiling arrêté ou trop lent : 503. Profil inconnu : 404. */
@Component
public class ProfileClientFallbackFactory implements FallbackFactory<ProfileClient> {

    @Override
    public ProfileClient create(Throwable cause) {
        return studentId -> {
            for (Throwable t = cause; t != null; t = t.getCause()) {
                if (t instanceof FeignException.NotFound) {
                    throw ApiException.notFound("Profil introuvable dans le Profiling Service : " + studentId);
                }
            }
            throw ApiException.unavailable("Profiling Service indisponible, réessayez plus tard");
        };
    }
}
