package tn.esprit.microservicecours.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.microservicecours.entity.Contribution;

import java.util.List;

public interface ContributionRepository extends JpaRepository<Contribution, Long> {
    List<Contribution> findByGroupeIdOrderByDateContributionDesc(Long groupeId);
}
