# Keycloak, communication synchrone et asynchrone : guide de démonstration

## 1. Lancer

1. Arrêter MySQL dans XAMPP (le port 3306 est utilisé par Docker), puis ouvrir Docker Desktop.
2. Dans `gamification-service` : `docker compose -f docker-compose.dev.yml up -d` (MySQL, RabbitMQ, Keycloak).
3. `discovery-server` : sans profil.
4. `gamification-service` : profil `dev`.
5. `api-gateway` : sans profil.

Le realm n'est importé qu'à la création du conteneur Keycloak. S'il existait déjà :
`docker compose -f docker-compose.dev.yml rm -sf keycloak`, puis relancer l'étape 2.

| Outil | Adresse | Compte |
|---|---|---|
| Keycloak | http://localhost:8180 | admin / admin |
| RabbitMQ | http://localhost:15672 | guest / guest |
| Eureka | http://localhost:8761 | |
| Gateway | http://localhost:8080 | |

Dans Postman : *Import* → `postman/groupify-gamification.postman_collection.json`, puis lancer les requêtes dans l'ordre.

## 2. Keycloak

| Notion du cours | Dans ce projet |
|---|---|
| Realm | `groupify` (`keycloak/groupify-realm.json`) |
| Client | `apiGateway` : *Client authentication*, *Service accounts*, *Standard flow* et *Direct access grants* activés |
| Rôles dans le token | `resource_access` → `apiGateway` → `roles` : STUDENT, TEACHER, ADMIN |
| Convertisseur de rôles | `KeycloakReactiveJwtConverter` (Gateway), `KeycloakRoleConverter` (microservice) |
| 1er contrôle : règle par URL | `SecurityConfig` de la Gateway (`pathMatchers(...).hasAnyRole(...)`) |
| 2e contrôle : règle par méthode | `@EnableMethodSecurity` et `@PreAuthorize` dans les contrôleurs |

Différence avec l'atelier : Keycloak est sur le port 8180, car 8080 est celui de la Gateway.

À montrer : 401 sans token, 200 pour `student1` qui lit son profil, 403 pour `student1` qui crée un badge, 201 pour `teacher1`.
Coller le token de `teacher1` sur jwt.io pour montrer son rôle.

## 3. Communication asynchrone (RabbitMQ)

```
Course / Group, Profiling --> Exchange "platform.events" (topic) --> gamification.queue --> Gamification
Gamification --> Exchange "platform.events" --> files d'Analytics et de Notification
```

| Rôle | Classe |
|---|---|
| Exchange, queue, bindings (déclarés par le Consumer) | `RabbitConfig` |
| Consumer | `EventConsumer` → `EventProcessingService` |
| Producer | `EventPublisher` : `badge.awarded`, `level.up`, `team.points.updated` |
| Simulation des autres services (profil `dev`) | `DevEventController` |

À montrer :
1. Publier `groups.published` : réponse 202 immédiate, puis les points apparaissent.
2. **Résilience** : arrêter le service, puis publier un message depuis la console RabbitMQ
   (*Exchanges* → `platform.events` → *Publish message*, routing key `groups.published`). Le message reste dans `gamification.queue`.
   Redémarrer le service : il est traité.

Corps à coller dans la console RabbitMQ (propriété `content_type` = `application/json`) :

```json
{"eventId":"demo-1","eventType":"groups.published","occurredAt":"2026-12-23T10:00:00Z",
 "payload":{"courseId":1,"groups":[{"groupId":11,"name":"Data Squad","memberIds":["etudiant-a","etudiant-b"],"deliverablesTotal":3}]}}
```

**Pourquoi asynchrone ?** Attribuer des points est une réaction : celui qui rend un livrable n'a pas à attendre la gamification.

## 4. Communication synchrone (OpenFeign)

| Notion du cours | Dans ce projet |
|---|---|
| `@EnableFeignClients` | `GamificationServiceApplication` |
| Interface cliente, nom Eureka | `GroupClient`, `@FeignClient(name = "course-group-service")` |
| Timeouts | `connect-timeout` et `read-timeout` : 2 s (`application.yml`) |
| Circuit breaker et fallback | Resilience4j, `GroupClientFallbackFactory` |
| Token entre services | `FeignAuthConfig` (client credentials) |

`POST /api/gamification/teams/sync/{groupId}` (enseignant) demande le groupe à Course / Group et **attend la réponse** :
200 avec l'équipe, 404 si le groupe n'existe pas, 503 si le service est arrêté.

**Pourquoi synchrone ?** L'enseignant a besoin de la réponse tout de suite pour voir l'équipe.

> Le service Course / Group est intégré avec ses propres formats : voir `GUIDE-INTEGRATION-ONS.md`. La section 5 reste valable pour les autres services.

## 5. Ce que les autres services doivent respecter

**Course / Group** expose `GET /api/groups/{id}` :

```json
{"id":1,"courseId":1,"name":"Groupe 1","memberIds":["id-keycloak-1","id-keycloak-2"],"deliverablesTotal":4}
```

**Tous les événements** vont sur l'exchange topic `platform.events` avec l'enveloppe `eventId`, `eventType`, `occurredAt`, `payload` :

| Routing key | Producteur | `payload` |
|---|---|---|
| `profile.completed` | Profiling | `studentId`, `displayName`, `completedAt` |
| `groups.published` | Course / Group | `courseId`, `groups[]` : `groupId`, `name`, `memberIds[]`, `deliverablesTotal` |
| `contribution.recorded` | Course / Group | `groupId`, `studentId`, `type`, `recordedAt` |
| `deliverable.submitted` | Course / Group | `groupId`, `deliverableId`, `dueDate`, `submittedAt` |

`studentId` et `memberIds` contiennent l'identifiant Keycloak (`sub` du token), qui est un texte et non un nombre.

## 6. Correspondance avec les ateliers

| Atelier | Consigne | Où la montrer |
|---|---|---|
| Eureka | `@EnableEurekaServer`, port 8761, `register-with-eureka` et `fetch-registry` à `false` | `discovery-server` |
| Eureka | `@EnableDiscoveryClient`, `defaultZone`, `prefer-ip-address` | Classes principales et `application.yml` |
| Eureka | Deux instances du même service | Option VM `-Dserver.port=8094` sur une copie de la configuration IntelliJ |
| Actuator | `health`, `info`, `metrics` exposés, détails affichés | http://localhost:8084/actuator/health, `/info`, `/metrics` |
| Actuator | `eureka.client.healthcheck.enabled=true` | Arrêter MySQL : `GAMIFICATION-SERVICE` passe DOWN dans Eureka |
| OpenFeign | `@EnableFeignClients`, `@FeignClient(name = ...)`, DTO en `record`, aucune URL en dur | `GroupClient`, `GroupDTO` |
| OpenFeign | Appels visibles dans la console (`logger-level: basic`) | Ligne `---> GET http://course-group-service/api/groups/1` |
| OpenFeign | 404, 502 et 503 selon l'erreur distante, fallback Resilience4j | `GroupClientFallbackFactory` |
| RabbitMQ | Exchange `topic` durable, queue et DLQ déclarées par le consommateur | `RabbitConfig` |
| RabbitMQ | Publication après l'enregistrement, `eventId`, confirms et returns | `EventPublisher` |
| RabbitMQ | Prefetch 10, idempotence, message invalide vers la DLQ | `application.yml`, `EventProcessingService` |
| Keycloak | Client avec *Client authentication* et *Service accounts roles* | Client `apiGateway` |
| Keycloak | Gateway en *Resource Server*, `SecurityConfig`, `issuer-uri` | `api-gateway` |

Token à la manière de l'atelier, dans Postman : *Authorization* → *OAuth 2.0* → *Client Credentials*,
Access Token URL `http://localhost:8180/realms/groupify/protocol/openid-connect/token`, Client ID `apiGateway`,
Client Secret `apigateway-secret`, *Send as Basic Auth header*. Tester avec `GET http://localhost:8080/api/gamification/levels` : 200.

Différences assumées :
- le client s'appelle `apiGateway` (nom du cours) et non `gateway` (nom de l'atelier) ;
- une seule queue par service (`gamification.queue`) avec quatre bindings, au lieu d'une queue par événement ;
- l'acquittement est géré par Spring après le traitement, au lieu d'être écrit à la main comme en Python et Node.js ;
- la configuration est en `application.yml` au lieu de `application.properties` : mêmes propriétés, autre format.

Captures à faire pour le README : dashboard Eureka, les bindings de `platform.events`, les queues avec la DLQ,
les réponses 401, 403 et 201 dans Postman, et `/actuator/health`.
