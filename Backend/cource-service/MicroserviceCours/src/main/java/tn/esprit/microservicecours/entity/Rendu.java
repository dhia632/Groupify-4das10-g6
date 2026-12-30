package tn.esprit.microservicecours.entity;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.persistence.*;
import lombok.*;

import java.time.LocalDateTime;

/** Livrable rendu par un groupe : un seul rendu par groupe et par livrable. */
@Entity
@Table(uniqueConstraints = @UniqueConstraint(columnNames = {"livrable_id", "groupe_id"}))
@Getter @Setter @NoArgsConstructor @AllArgsConstructor
@JsonIgnoreProperties({"hibernateLazyInitializer", "handler"})
public class Rendu {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String lien;            // par exemple l'adresse du dépôt Git
    private LocalDateTime dateRendu;
    private Boolean enRetard;
    private Long renduPar;          // etudiantId de celui qui a cliqué

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "livrable_id")
    private Livrable livrable;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "groupe_id")
    private Groupe groupe;
}
