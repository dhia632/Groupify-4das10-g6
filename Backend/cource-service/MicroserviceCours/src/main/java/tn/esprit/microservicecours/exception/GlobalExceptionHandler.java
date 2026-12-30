package tn.esprit.microservicecours.exception;

import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.server.ResponseStatusException;

import java.util.stream.Collectors;

/** Renvoie toutes les erreurs au même format : {"status":409,"message":"..."} */
@RestControllerAdvice
public class GlobalExceptionHandler {

    public record ApiError(int status, String message) {}

    // 404, 409, 403... lancées par les services
    @ExceptionHandler(ResponseStatusException.class)
    public ResponseEntity<ApiError> metier(ResponseStatusException e) {
        return reponse(e.getStatusCode(), e.getReason());
    }

    // @Valid : champ obligatoire absent
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiError> validation(MethodArgumentNotValidException e) {
        String message = e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getDefaultMessage())
                .collect(Collectors.joining(", "));
        return reponse(HttpStatus.BAD_REQUEST, message);
    }

    // JSON mal écrit, date ou type inconnu
    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ApiError> json(HttpMessageNotReadableException e) {
        return reponse(HttpStatus.BAD_REQUEST, "Corps de la requete illisible");
    }

    // Contrainte de la base : code de module déjà utilisé, rendu en double...
    @ExceptionHandler(DataIntegrityViolationException.class)
    public ResponseEntity<ApiError> doublon(DataIntegrityViolationException e) {
        return reponse(HttpStatus.CONFLICT, "Cette donnee existe deja ou est utilisee ailleurs");
    }

    private static ResponseEntity<ApiError> reponse(HttpStatusCode status, String message) {
        return ResponseEntity.status(status).body(new ApiError(status.value(), message));
    }
}
