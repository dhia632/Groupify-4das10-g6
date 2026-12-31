# Changements pour l'équipe (Course et Profiling)

Ces changements sont intégrés dans `cource-service` et `profiling-service`.
Les différences exactes sont dans `course.patch` et `profiling.patch`.

## Flux

1. Course lit les étudiants de la classe : `GET /api/profiles?classId=…&page=…&size=100&sort=id` (OpenFeign).
2. Course envoie leurs IDs à ML : `POST /api/clustering` (OpenFeign).
3. ML lit ces profils un par un chez Profiling (HTTPX), crée les groupes et les renvoie.
4. ML publie aussi `groups.created` sur `platform.events`. Course le consomme.

## Course / Group

| Fichier | Changement |
|---|---|
| `client/MlClient` | Nom Eureka : `ml-clustering-engine` (au lieu de `ml-clustering-service`) |
| `client/ProfilingClient` | Paramètre `classId` (au lieu de `classeId`), lecture page par page |
| `dto/PageEtudiants` (nouveau) | Format réel de Profiling : `content[].studentId`, `totalPages` |
| `dto/ClusteringRequest` | Envoie `etudiantIds`, `idCours`, `idEnseignant`, `demandeId` ; plus de profils |
| `entity/DemandeConstitution` | Nouveau champ `idEnseignant` (colonne ajoutée par `ddl-auto=update`) |
| `service/ConstitutionService` (nouveau) | Les appels à Profiling et ML, sortis de `ProjetController` |
| `service/GroupesProposesService` (nouveau) | Enregistre les groupes une seule fois (verrou sur la demande) |
| `consumer/GroupesCreesConsumer`, `event/GroupesCreesMessage` (nouveaux) | Consomme `groups.created` |
| `entity/EvenementTraite`, `repository/EvenementTraiteRepository` (nouveaux) | Idempotence par `eventId` |
| `config/RabbitMQConfig` | File `course-group.groups-created.queue`, DLQ `course-group.dlq` via `platform.events.dlx` |
| `controller/ProjetController` | `requestGrouping` appelle `ConstitutionService` |
| `exception/FeignErrorHandler` | Garde l'explication des erreurs 400 et 404 |
| `notification` | Adresse Swagger réglable avec `GATEWAY_PUBLIC_URL` (défaut inchangé : 8080) |
| `application.properties` | Nouvelles tentatives RabbitMQ (`max-retries`, nom Spring Boot 4), option activable |

**À configurer :** `APP_CLUSTERING_ENABLED=true` dans le docker-compose.

**À savoir :**
- La requête doit contenir `idEnseignant`, sinon 400. Le front ne l'envoie pas encore : il envoie
  `{weights, algorithm, groupSize}`, alors que Course attend `{nombreGroupes, poidsCriteres, idEnseignant}`.
- ML connaît seulement les critères `gpa`, `completionRate` et `status`. Un autre critère donne une erreur 400.
- Classe vide ou un seul étudiant : 400, aucune demande gardée.
- Réponse de ML perdue (délai dépassé) : Course répond 503, la demande reste `EN_ATTENTE`, puis l'événement la complète.

## Profiling

| Fichier | Changement |
|---|---|
| `controller/ProfileController`, `service/ProfileService`, `dto/UpdateClassRequest` | `PATCH /api/profiles/{studentId}/class` avec `{"classId": 1}` : change la classe sans recréer le profil |
| `ProfilingServiceApplication` | Adresse Swagger réglable avec `GATEWAY_PUBLIC_URL` (défaut inchangé : 8080) |

**Indispensable :** déployer la version qui contient déjà `classId`. L'ancienne ignore le filtre et renvoie tous
les étudiants (Course le détecte et répond 502). Les profils sont en mémoire : ils seront perdus au redémarrage.

`classId` doit être le numéro de la classe dans Course, et `studentId` doit être numérique.

## Docker-compose (service `ml-clustering-engine`)

```yaml
RABBITMQ_EXCHANGE: platform.events
RABBITMQ_ROUTING_KEY_CREATED: groups.created
```

## Exemple de `groups.created`

```json
{
  "eventId": "3706672f-51a7-4f53-a372-92d979b7c226",
  "eventType": "groups.created",
  "occurredAt": "2026-12-30T23:24:59Z",
  "payload": {
    "groupingRequestId": 1,
    "clusteringRequestId": 1,
    "courseId": 1,
    "groups": [
      {"defaultName": "Groupe 1", "memberIds": ["3001", "3002", "3005"], "gpaStdDev": 3.1, "diversityIndex": 1.0}
    ]
  }
}
```

`groupingRequestId` est vide si la demande ne vient pas de Course : Course ignore alors l'événement.
