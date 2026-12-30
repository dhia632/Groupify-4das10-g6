package tn.esprit.microservicecours.event;

import java.time.Instant;
import java.util.UUID;

/**
 * Enveloppe commune des événements envoyés sur l'exchange "platform.events".
 * eventId permet au consommateur d'ignorer un message reçu deux fois.
 */
public record PlatformEvent(String eventId, String eventType, Instant occurredAt, Object payload) {

    public static final String LIVRABLE_RENDU = "deliverable.submitted";
    public static final String CONTRIBUTION = "contribution.recorded";

    public static PlatformEvent of(String eventType, Object payload) {
        return new PlatformEvent(UUID.randomUUID().toString(), eventType, Instant.now(), payload);
    }

    /** Contenu de deliverable.submitted. Noms en anglais : c'est le contrat commun de l'équipe. */
    public record LivrableRendu(Long groupId, Long deliverableId, Instant dueDate, Instant submittedAt,
                                Integer deliverablesTotal) {}

    /** Contenu de contribution.recorded */
    public record ContributionEnregistree(Long groupId, String studentId, String type, Instant recordedAt) {}
}
