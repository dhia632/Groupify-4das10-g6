package tn.esprit.microservicecours.controller;

import io.swagger.v3.oas.annotations.Operation;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import tn.esprit.microservicecours.entity.Classe;
import tn.esprit.microservicecours.service.ClasseService;

import java.util.List;

@RestController
@RequestMapping("/api/classes")
@RequiredArgsConstructor
public class ClasseController {

    private final ClasseService service;

    @GetMapping
    public List<Classe> list() {
        return service.list();
    }

    @GetMapping("/{id}")
    public Classe get(@PathVariable Long id) {
        return service.get(id);
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Classe create(@Valid @RequestBody Classe classe) {
        return service.create(classe);
    }

    @PutMapping("/{id}")
    public Classe update(@PathVariable Long id, @Valid @RequestBody Classe classe) {
        return service.update(id, classe);
    }

    @Operation(summary = "Supprimer une classe (409 si elle a des projets)")
    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        service.delete(id);
    }
}
