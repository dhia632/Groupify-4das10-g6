package tn.esprit.microservicecours.exception;

import feign.FeignException;
import feign.codec.DecodeException;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class FeignErrorHandler {
    @ExceptionHandler(FeignException.NotFound.class)
    public ResponseEntity<String> notFound() {
        return ResponseEntity.status(404).body("Ressource distante introuvable");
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