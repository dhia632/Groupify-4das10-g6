package tn.esprit.microservicecours.exception;

import feign.FeignException;
import feign.codec.DecodeException;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class FeignErrorHandler {
    @ExceptionHandler(FeignException.NotFound.class)
    public ResponseEntity<String> notFound(FeignException.NotFound e) {
        return relayer(e, "Ressource distante introuvable");
    }

    // Exemple : tailles de groupe impossibles, critere inconnu de ML
    @ExceptionHandler(FeignException.BadRequest.class)
    public ResponseEntity<String> badRequest(FeignException.BadRequest e) {
        return relayer(e, "Demande refusee par le service distant");
    }

    // Garde l'explication du service distant (exemple : quel etudiant est inconnu)
    private static ResponseEntity<String> relayer(FeignException e, String parDefaut) {
        String corps = e.contentUTF8();
        if (corps == null || corps.isBlank()) {
            return ResponseEntity.status(e.status()).body(parDefaut);
        }
        return ResponseEntity.status(e.status()).contentType(MediaType.APPLICATION_PROBLEM_JSON).body(corps);
    }
    @ExceptionHandler(DecodeException.class)
    public ResponseEntity<String> badResponse() {
        return ResponseEntity.status(502).body("Réponse distante illisible");
    }
    @ExceptionHandler(FeignException.class)
    public ResponseEntity<String> unavailable() {
        return ResponseEntity.status(503).body("Service indisponible");
    }
}