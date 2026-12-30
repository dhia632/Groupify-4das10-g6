# Ce qui a été ajouté au Course / Group Service

## 1. CRUD complet

Modules, classes et projets ont maintenant `GET /{id}`, `PUT /{id}` et `DELETE /{id}`.
La suppression renvoie 409 si l'élément est utilisé (un module qui a des projets, par exemple).
La logique est dans `ModuleService`, `ClasseService` et `ProjetService` : le contrôleur ne fait qu'appeler le service.

## 2. Livrables et rendus

| Requête | Qui | Résultat |
|---|---|---|
| `POST /api/projects/{id}/deliverables` | Enseignant | 201 |
| `GET /api/projects/{id}/deliverables` | Tous | 200 |
| `GET`, `PUT`, `DELETE /api/deliverables/{id}` | Tous pour lire, enseignant pour modifier | 200 ou 204 |
| `POST /api/deliverables/{id}/submissions` | Étudiant membre du groupe | 201, 403 autre groupe, 409 déjà rendu |
| `GET /api/groups/{id}/submissions` | Tous | 200 |

Un rendu après la date limite est accepté, avec `enRetard = true`.

## 3. Contributions

`POST /api/groups/{id}/contributions` avec `{"type":"COMMIT","description":"..."}`.
Types possibles : COMMIT, DOCUMENT, MEETING, REVIEW.

## 4. RabbitMQ

Exchange topic `platform.events`, en plus de `groupes.publies` qui n'a pas changé.

| Routing key | Envoyé quand |
|---|---|
| `deliverable.submitted` | un groupe rend un livrable |
| `contribution.recorded` | un étudiant déclare une contribution |

`PlatformEventProducer` suit le même principe que `GroupeProducer` : envoi après le commit en base.

## 5. Le reste

- `GlobalExceptionHandler` : toutes les erreurs au format `{"status":409,"message":"..."}`.
- `SecurityConfig` : un étudiant (rôle STUDENT ou ETUDIANT) peut rendre un livrable et déclarer une contribution, rien d'autre.
- Le numéro d'étudiant est lu dans le jeton (claim `etudiant_id`), jamais dans la requête : on ne peut pas agir à la place d'un autre.
- `application.properties` : délais OpenFeign.
- `OpenApiErreursConfig` : codes d'erreur dans Swagger.

Fichiers existants modifiés : `ModuleController`, `ClasseController`, `ProjetController`, `Module`, `Classe`, `Projet`,
`RabbitMQConfig`, `SecurityConfig`, `application.properties`. Tout le reste est nouveau.

## 6. Ce qui n'a pas été fait

- `DemandeController`, `GroupeController` et `VersionController` appellent encore les repositories directement, sans service.
- `POST /api/grouping-requests/{id}/versions` et `/api/groups/{id}/members` restent provisoires, en attendant le moteur ML.

## 7. Questions possibles du professeur

- **Pourquoi envoyer le message après le commit ?** Pour ne jamais annoncer un rendu qui n'est pas enregistré.
- **Pourquoi asynchrone ici ?** L'étudiant n'a pas besoin d'attendre le calcul de ses points.
- **Pourquoi 409 et pas 400 ?** La requête est correcte, mais elle contredit l'état actuel (déjà rendu, module utilisé).
- **Comment empêcher un étudiant de rendre pour un autre groupe ?** `GroupeAccessService` compare le numéro du jeton aux membres du groupe.
- **Modification à s'entraîner à faire :** ajouter un champ `coefficient` au livrable, ou un type de contribution.
