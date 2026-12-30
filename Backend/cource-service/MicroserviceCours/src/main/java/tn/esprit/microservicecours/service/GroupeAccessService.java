package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.entity.Groupe;
import tn.esprit.microservicecours.repository.AffectationRepository;
import tn.esprit.microservicecours.repository.GroupeRepository;

/** Vérifie qu'un étudiant agit bien pour son propre groupe. */
@Service
@RequiredArgsConstructor
public class GroupeAccessService {

    private final GroupeRepository groupes;
    private final AffectationRepository affectations;

    public Groupe trouver(Long groupeId) {
        return groupes.findById(groupeId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Groupe introuvable"));
    }

    /** Groupe publié dont l'étudiant est membre ; sinon 404, 409 ou 403. */
    public Groupe groupePublieDe(Long groupeId, Long etudiantId) {
        Groupe groupe = trouver(groupeId);
        if (!Boolean.TRUE.equals(groupe.getVersion().getPubliee())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Groupe pas encore publie");
        }
        boolean membre = affectations.findByGroupeId(groupeId).stream()
                .anyMatch(a -> etudiantId.equals(a.getEtudiantId()));
        if (!membre) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Vous n'etes pas membre de ce groupe");
        }
        return groupe;
    }

    /** Numéro d'étudiant lu dans le jeton, jamais dans le corps de la requête. */
    public static Long etudiantId(Jwt jwt) {
        String valeur = jwt.getClaimAsString("etudiant_id");
        try {
            return Long.valueOf(valeur);
        } catch (NumberFormatException e) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Ce compte n'a pas de numero d'etudiant");
        }
    }
}
