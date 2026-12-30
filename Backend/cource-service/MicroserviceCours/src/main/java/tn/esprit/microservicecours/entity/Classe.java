package tn.esprit.microservicecours.entity;

import jakarta.persistence.*;
import jakarta.validation.constraints.NotBlank;
import lombok.*;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
@JsonIgnoreProperties({"hibernateLazyInitializer", "handler"})

@Entity
@Getter @Setter @NoArgsConstructor @AllArgsConstructor
public class Classe {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotBlank(message = "nom est obligatoire")
    @Column(nullable = false)
    private String nom;

    private String niveau;
    private String anneeUniversitaire;
}