package tn.esprit.microservicecours.entity;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.persistence.*;
import lombok.*;

import java.time.LocalDateTime;

/** Travail déclaré par un étudiant pour son groupe. */
@Entity
@Getter @Setter @NoArgsConstructor @AllArgsConstructor
@JsonIgnoreProperties({"hibernateLazyInitializer", "handler"})
public class Contribution {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long etudiantId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private TypeContribution type;

    private String description;
    private LocalDateTime dateContribution;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "groupe_id")
    private Groupe groupe;
}
