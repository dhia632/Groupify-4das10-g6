package tn.esprit.microservicecours.service;

import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.microservicecours.entity.Module;
import tn.esprit.microservicecours.repository.ModuleRepository;
import tn.esprit.microservicecours.repository.ProjetRepository;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional
public class ModuleService {

    private final ModuleRepository modules;
    private final ProjetRepository projets;

    public List<Module> list() {
        return modules.findAll();
    }

    public Module get(Long id) {
        return modules.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Module introuvable"));
    }

    public Module create(Module module) {
        module.setId(null);
        return modules.save(module);      // code déjà utilisé : 409 (voir GlobalExceptionHandler)
    }

    public Module update(Long id, Module data) {
        Module module = get(id);
        module.setCode(data.getCode());
        module.setIntitule(data.getIntitule());
        module.setSemestre(data.getSemestre());
        return modules.save(module);
    }

    public void delete(Long id) {
        Module module = get(id);
        if (!projets.findByModuleId(id).isEmpty()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Ce module a des projets : supprimez-les d'abord");
        }
        modules.delete(module);
    }
}
