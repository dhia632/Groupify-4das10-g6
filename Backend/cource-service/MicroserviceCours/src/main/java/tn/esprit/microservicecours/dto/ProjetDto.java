package tn.esprit.microservicecours.dto;

import java.time.LocalDate;

public record ProjetDto(Long id, String titre, LocalDate dateDebut, LocalDate dateLimite,
                        Integer tailleMin, Integer tailleMax,
                        ModuleDto module, ClasseDto classe) {}