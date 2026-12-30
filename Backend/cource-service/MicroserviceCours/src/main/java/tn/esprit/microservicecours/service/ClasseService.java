package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.entity.Classe;
import tn.esprit.microservicecours.repository.ClasseRepository;
import tn.esprit.microservicecours.repository.ProjetRepository;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional
public class ClasseService {

    private final ClasseRepository classes;
    private final ProjetRepository projets;

    public List<Classe> list() {
        return classes.findAll();
    }

    public Classe get(Long id) {
        return classes.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Classe introuvable"));
    }

    public Classe create(Classe classe) {
        classe.setId(null);
        return classes.save(classe);
    }

    public Classe update(Long id, Classe data) {
        Classe classe = get(id);
        classe.setNom(data.getNom());
        classe.setNiveau(data.getNiveau());
        classe.setAnneeUniversitaire(data.getAnneeUniversitaire());
        return classes.save(classe);
    }

    public void delete(Long id) {
        Classe classe = get(id);
        if (!projets.findByClasseId(id).isEmpty()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Cette classe a des projets : supprimez-les d'abord");
        }
        classes.delete(classe);
    }
}
