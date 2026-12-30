package tn.esprit.gamification.repository;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import tn.esprit.gamification.entity.PlayerProfile;

import java.util.Optional;

public interface PlayerProfileRepository extends JpaRepository<PlayerProfile, Long> {

    Optional<PlayerProfile> findByStudentId(String studentId);

    /**
     * Crée le profil s'il n'existe pas, sans erreur si une autre requête vient de le créer.
     * Nécessaire car le tableau de bord Angular envoie plusieurs appels en même temps à la première connexion.
     */
    @Modifying
    @Query(value = """
            insert into player_profile (student_id, display_name, total_points, current_streak_days, version, created_at)
            values (:studentId, :displayName, 0, 0, 0, current_timestamp)
            on duplicate key update student_id = student_id
            """, nativeQuery = true)
    void insertIfAbsent(@Param("studentId") String studentId, @Param("displayName") String displayName);

    /** Lecture verrouillante : voit aussi un profil validé par une autre transaction après le début de la nôtre. */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from PlayerProfile p where p.studentId = :studentId")
    Optional<PlayerProfile> findByStudentIdForUpdate(@Param("studentId") String studentId);
}
