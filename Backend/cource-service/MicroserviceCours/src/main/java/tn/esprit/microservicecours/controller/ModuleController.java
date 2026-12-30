package tn.esprit.microservicecours.controller;

import io.swagger.v3.oas.annotations.Operation;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import tn.esprit.microservicecours.entity.Module;
import tn.esprit.microservicecours.service.ModuleService;

import java.util.List;

@RestController
@RequestMapping("/api/modules")
@RequiredArgsConstructor
public class ModuleController {

    private final ModuleService service;

    @GetMapping
    public List<Module> list() {
        return service.list();
    }

    @GetMapping("/{id}")
    public Module get(@PathVariable Long id) {
        return service.get(id);
    }

    @Operation(summary = "Créer un module (409 si le code existe déjà)")
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Module create(@Valid @RequestBody Module module) {
        return service.create(module);
    }

    @PutMapping("/{id}")
    public Module update(@PathVariable Long id, @Valid @RequestBody Module module) {
        return service.update(id, module);
    }

    @Operation(summary = "Supprimer un module (409 s'il a des projets)")
    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        service.delete(id);
    }
}
