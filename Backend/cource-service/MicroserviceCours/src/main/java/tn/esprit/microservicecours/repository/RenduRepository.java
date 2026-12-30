package tn.esprit.microservicecours.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.microservicecours.entity.Rendu;

import java.util.List;

public interface RenduRepository extends JpaRepository<Rendu, Long> {
    List<Rendu> findByLivrableId(Long livrableId);
    List<Rendu> findByGroupeId(Long groupeId);
    boolean existsByLivrableId(Long livrableId);
    boolean existsByLivrableIdAndGroupeId(Long livrableId, Long groupeId);
}
