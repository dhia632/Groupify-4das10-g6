package tn.esprit.profiling.exception;

import feign.FeignException;
import feign.RetryableException;
import feign.codec.DecodeException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.Map;

@RestControllerAdvice
public class GlobalExceptionHandler {

    // ---------- erreurs locales ----------

    @ExceptionHandler(ProfileNotFoundException.class)
    public ResponseEntity<Map<String, Object>> notFound(ProfileNotFoundException e) {
        return build(HttpStatus.NOT_FOUND, e.getMessage());
    }

    @ExceptionHandler(ProfileAlreadyExistsException.class)
    public ResponseEntity<Map<String, Object>> conflict(ProfileAlreadyExistsException e) {
        return build(HttpStatus.CONFLICT, e.getMessage());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Map<String, Object>> invalid(MethodArgumentNotValidException e) {
        return build(HttpStatus.BAD_REQUEST, "Requête invalide : vérifiez les champs obligatoires et les bornes");
    }

    // ---------- erreurs de communication distante (ML Clustering) ----------

    /** 404 renvoyé par ML (demande introuvable) -> 404 */
    @ExceptionHandler(FeignException.NotFound.class)
    public ResponseEntity<Map<String, Object>> remoteNotFound(FeignException.NotFound e) {
        return build(HttpStatus.NOT_FOUND, "Ressource introuvable dans ML Clustering");
    }

    /** 409 renvoyé par ML (ex. demande déjà validée) -> 409 */
    @ExceptionHandler(FeignException.Conflict.class)
    public ResponseEntity<Map<String, Object>> remoteConflict(FeignException.Conflict e) {
        return build(HttpStatus.CONFLICT, "Conflit signalé par ML Clustering : " + detail(e));
    }

    /** Service arrêté (connexion refusée) -> 503 */
    @ExceptionHandler(RetryableException.class)
    public ResponseEntity<Map<String, Object>> unreachable(RetryableException e) {
        return build(HttpStatus.SERVICE_UNAVAILABLE, "ML Clustering est injoignable");
    }

    /** Service absent d'Eureka : le LoadBalancer renvoie lui-même un 503 -> 503 */
    @ExceptionHandler(FeignException.ServiceUnavailable.class)
    public ResponseEntity<Map<String, Object>> absentFromEureka(FeignException.ServiceUnavailable e) {
        return build(HttpStatus.SERVICE_UNAVAILABLE, "ML Clustering est indisponible (absent d'Eureka ?)");
    }

    /** JSON illisible pour le DTO -> 502 */
    @ExceptionHandler(DecodeException.class)
    public ResponseEntity<Map<String, Object>> badPayload(DecodeException e) {
        return build(HttpStatus.BAD_GATEWAY, "Réponse de ML Clustering illisible");
    }

    /** Toute autre erreur Feign : 4xx relayé tel quel, sinon 502 */
    @ExceptionHandler(FeignException.class)
    public ResponseEntity<Map<String, Object>> otherFeign(FeignException e) {
        int s = e.status();
        HttpStatus status = (s >= 400 && s < 500) ? HttpStatus.valueOf(s) : HttpStatus.BAD_GATEWAY;
        return build(status, "Erreur lors de l'appel à ML Clustering : " + detail(e));
    }

    private String detail(FeignException e) {
        return e.contentUTF8() == null || e.contentUTF8().isBlank() ? e.getMessage() : e.contentUTF8();
    }

    private ResponseEntity<Map<String, Object>> build(HttpStatus status, String message) {
        return ResponseEntity.status(status)
                .body(Map.of("status", status.value(), "message", message));
    }
}
