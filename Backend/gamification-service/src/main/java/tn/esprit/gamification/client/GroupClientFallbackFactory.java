package tn.esprit.gamification.client;

import feign.FeignException;
import feign.codec.DecodeException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.cloud.openfeign.FallbackFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import tn.esprit.gamification.exception.ApiException;

import java.util.List;

/**
 * Comportement si le Course / Group Service est indisponible (circuit ouvert, timeout, erreur) :
 * on lève une exception récupérable. Côté RabbitMQ, le message est retenté puis envoyé en DLQ,
 * il n'est donc jamais perdu.
 */
@Slf4j
@Component
public class GroupClientFallbackFactory implements FallbackFactory<GroupClient> {

    @Override
    public GroupClient create(Throwable cause) {
        return new GroupClient() {
            @Override
            public GroupDTO getGroup(Long groupId) {
                throw translate(cause, "Groupe " + groupId);
            }

            @Override
            public List<MemberDTO> getMembers(Long groupId) {
                throw translate(cause, "Membres du groupe " + groupId);
            }

            @Override
            public ProjectDTO getProject(Long projectId) {
                throw translate(cause, "Projet " + projectId);
            }
        };
    }

    /** 404 si la ressource n'existe pas, 502 si la réponse est illisible, 503 si le service est arrêté ou trop lent. */
    private static ApiException translate(Throwable cause, String resource) {
        for (Throwable t = cause; t != null; t = t.getCause()) {
            if (t instanceof FeignException.NotFound) {
                return ApiException.notFound(resource + " : introuvable dans le Course / Group Service");
            }
            if (t instanceof DecodeException) {
                return new ApiException(HttpStatus.BAD_GATEWAY, "Réponse illisible du Course / Group Service");
            }
        }
        log.warn("course-group-service indisponible ({}) : {}", resource, cause.toString());
        return ApiException.unavailable("Course / Group Service indisponible, réessayez plus tard");
    }
}
