# Intégration Gamification et Course / Group (Ons)

## 1. Le scénario

```
Enseignant --POST /validate--> Gateway --> Course / Group
                                             |
                              RabbitMQ, exchange "groupes.publies"      (asynchrone)
                                             |
                                   gamification.groupes.queue --> Gamification
                                                                       |
                        GET /api/projects/{id} : "quel est le module ?"  (synchrone, OpenFeign)
                                                                       |
                                             Équipe créée + 10 points par membre + badges
```

1. L'enseignant valide les groupes. Course / Group répond tout de suite et publie un message.
2. Gamification le reçoit. Le module n'est pas dans le message : elle le demande à Course / Group avec OpenFeign.
3. Elle crée l'équipe et donne les points. Les étudiants les voient dans leur profil.

## 2. Ce qui a été adapté

Pour les groupes, c'est gamification qui s'adapte au format d'Ons. Les livrables, les contributions et le CRUD ont été ajoutés
dans son service : la liste est dans `cource-service/MicroserviceCours/CHANGEMENTS.md`.

| Différence trouvée | Solution | Fichier |
|---|---|---|
| Son exchange est `groupes.publies` (fanout), pas `platform.events` | Une queue de gamification reliée à son exchange | `RabbitConfig` |
| Son message est en français, sans module ni `eventId` | Un consommateur le traduit ; le numéro de la demande sert contre les doublons | `CourseGroupConsumer`, `GroupesPubliesMessage` |
| `GET /api/groups/{id}` ne donne ni le module directement, ni les membres | Lecture du module dans la réponse, plus un appel à `/members` | `GroupClient`, `GroupDTO`, `MemberDTO` |
| `etudiantId` est un nombre, Keycloak donne un texte | Claim `etudiant_id` dans le token : student1 = 101, student2 = 102 | realm, `CurrentUserProvider` |
| Son rôle s'appelle `ENSEIGNANT` | teacher1 a les rôles TEACHER et ENSEIGNANT | realm |
| Son realm est `edtech` | Remplacé par `groupify` avec une variable d'environnement | `docker-compose.yml` |
| Son Dockerfile demande un jar déjà compilé | Un Dockerfile qui compile tout seul | `docker/course-group-service.Dockerfile` |

## 3. Tester avec Postman

1. *Import* → `gamification-service/postman/groupify-gamification.postman_collection.json`.
   Supprimer d'abord l'ancienne collection.
2. Dossier **1. Keycloak** : lancer toutes les requêtes, dans l'ordre (elles gardent les tokens 30 minutes).
3. Dossier **3. Intégration** : lancer les requêtes dans l'ordre. Attendre 5 secondes après *Valider*.
4. Pour la panne : `docker compose stop course-group-service`, puis le dossier **4. Panne** : 503.
   Remettre en marche : `docker compose start course-group-service`.

À montrer aussi : http://localhost:15672 → *Queues* → `gamification.groupes.queue`.

**Démonstration de la résilience** : `docker compose stop gamification-service`, valider un nouveau groupe,
voir le message attendre dans la queue, puis `docker compose start gamification-service` : l'équipe apparaît.

## 4. À dire à Ons

- Son service a été complété : lire `cource-service/MicroserviceCours/CHANGEMENTS.md` avec elle.
- Elle appelle `ml-clustering-service`, mais la Gateway utilise `ml-clustering-engine` : choisir un seul nom.
- Quand elle change son code, remplacer le contenu de `cource-service/MicroserviceCours`, puis relancer `LANCER.bat`.
  Elle doit partir de cette version, sinon les ajouts seront perdus.

## 5. À décider en équipe

- **Numéro d'étudiant** : 101 et 102 sont des exemples. Le service Auth doit donner le même numéro que celui du token.
  Pour voir l'attribut dans Keycloak : *Realm settings* → *Unmanaged attributes* → *Enabled*.
- **Front** : quand il passera en mode Keycloak, `session.service.ts` devra utiliser `payload.etudiant_id ?? payload.sub`.
