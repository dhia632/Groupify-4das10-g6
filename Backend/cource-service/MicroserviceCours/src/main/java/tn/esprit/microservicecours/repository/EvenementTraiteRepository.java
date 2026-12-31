package tn.esprit.microservicecours.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.microservicecours.entity.EvenementTraite;

public interface EvenementTraiteRepository extends JpaRepository<EvenementTraite, String> {
}
