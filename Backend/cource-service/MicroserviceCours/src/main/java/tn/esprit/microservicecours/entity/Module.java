package tn.esprit.microservicecours.entity;

import jakarta.persistence.*;
import jakarta.validation.constraints.NotBlank;
import lombok.*;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
@JsonIgnoreProperties({"hibernateLazyInitializer", "handler"})

@Entity
@Getter @Setter @NoArgsConstructor @AllArgsConstructor
public class Module {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotBlank(message = "code est obligatoire")
    @Column(nullable = false, unique = true)
    private String code;

    @NotBlank(message = "intitule est obligatoire")
    @Column(nullable = false)
    private String intitule;

    private String semestre;
}
