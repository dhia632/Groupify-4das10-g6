package tn.esprit.microservicecours.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.LocalDateTime;

/** Événements RabbitMQ déjà traités : un message reçu deux fois est ignoré. */
@Entity
@Getter @Setter @NoArgsConstructor @AllArgsConstructor
public class EvenementTraite {
    @Id
    @Column(length = 100)
    private String eventId;
    private String eventType;
    private LocalDateTime dateTraitement;
}
