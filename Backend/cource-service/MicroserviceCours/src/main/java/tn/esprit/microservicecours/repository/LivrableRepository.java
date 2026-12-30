package tn.esprit.microservicecours.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.microservicecours.entity.Livrable;

import java.util.List;

public interface LivrableRepository extends JpaRepository<Livrable, Long> {
    List<Livrable> findByProjetIdOrderByDateLimiteAsc(Long projetId);
    int countByProjetId(Long projetId);
}
