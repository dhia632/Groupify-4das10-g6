# Docker : guide pas à pas (local, Docker Hub, KillerCoda)

**Le plus simple sous Windows :** ouvrir Docker Desktop, puis double-cliquer sur `LANCER.bat`.
Il fait les étapes 2 à 4 ci-dessous. `LANCER-MOI-SEULE.bat` fait la même chose sans le service d'Ons. `LANCER-MOI-SEULE.bat` lance seulement gamification, la Gateway et Eureka (sans le service d'Ons). `ARRETER.bat` arrête tout, `REPARTIR-A-ZERO.bat` efface aussi les données.

## 1. Les fichiers

| Fichier | Rôle |
|---|---|
| `docker-compose.yml` | Construit et lance tout sur votre PC |
| `docker-compose.cloud.yml` | Même chose sans `build`, pour KillerCoda |
| `docker/course-group-service.Dockerfile` | Construit le service d'Ons sans compiler son jar à la main |
| `.env` | Identifiant Docker Hub, mot de passe MySQL, profil de gamification |
| `*/Dockerfile` | Construit l'image de chaque projet (Maven, puis Java seul) |
| `gamification-service/Dockerfile.keycloak` | Keycloak avec le realm `groupify` déjà inclus |

## 2. Lancer en local

**Étape 1.** Ouvrir Docker Desktop et attendre qu'il indique *Engine running*.

**Étape 2.** Arrêter ce qui utilise les mêmes ports : les projets lancés dans IntelliJ, et l'ancien Docker s'il existe.
Depuis `Backend` :

```bash
docker compose -f gamification-service/docker-compose.dev.yml down
```

**Étape 3.** Dans le même dossier `Backend` :

```bash
docker compose up --build -d
```

Le premier lancement est long (téléchargement des images et des bibliothèques Maven).

**Étape 4.** Vérifier :

```bash
docker compose ps
```

Huit conteneurs doivent être *Up*. Eureka, MySQL et RabbitMQ affichent aussi *healthy*.

**Étape 5.** Ouvrir :

| Adresse | Ce qu'on doit voir |
|---|---|
| http://localhost:8761 | `API-GATEWAY`, `COURSE-GROUP-SERVICE` et `GAMIFICATION-SERVICE` en UP |
| http://localhost:8080/swagger-ui.html | La documentation des deux services, à travers la Gateway (liste en haut à droite) |
| http://localhost:8180 | Keycloak (admin / admin), realm `groupify` |
| http://localhost:15672 | RabbitMQ (guest / guest), exchange `platform.events` |

**Étape 6.** Lancer la collection Postman `gamification-service/postman`, dans l'ordre.
Si la toute première requête répond 503, attendre 30 secondes et recommencer : la Gateway n'a pas encore reçu la liste d'Eureka.

### En cas de problème

| Problème | Solution |
|---|---|
| Un conteneur s'arrête | `docker compose logs gamification-service` (ou un autre nom) |
| `port is already allocated` | Un autre programme utilise ce port : l'arrêter |
| `container name is already in use` | Refaire l'étape 2 |
| Realm modifié mais pas pris en compte | `docker compose down -v`, puis relancer. **Attention : cela efface aussi la base MySQL** |

`docker compose down` arrête tout et garde les données (volumes).

## 3. Docker Hub

**Étape 1.** Créer un compte sur https://hub.docker.com.

**Étape 2.** Dans `.env`, remplacer `groupify` par votre identifiant : `DOCKERHUB_USER=votre_identifiant`.

**Étape 3.** Dans `Backend` :

```bash
docker login
docker compose build
docker compose push
```

**Étape 4.** Sur Docker Hub, vérifier vos cinq images : `discovery-server`, `api-gateway`, `gamification-service`, `course-group-service`, `groupify-keycloak`.

## 4. KillerCoda (valeur ajoutée, 2 points)

**Étape 1.** Ouvrir https://killercoda.com → *Playgrounds* → *Ubuntu*.

**Étape 2.** Taper `cat > docker-compose.yml`, coller **tout** `docker-compose.cloud.yml` (Ctrl + Maj + V), puis Entrée et Ctrl + D.

**Étape 3.**

```bash
export DOCKERHUB_USER=votre_identifiant
docker compose up -d
docker ps
```

Si `docker compose` n'est pas reconnu, utiliser `docker-compose`.

**Étape 4.** Menu en haut à droite → *Traffic / Ports* → *Custom port* `8761` → *Access* : la page Eureka s'affiche.

**Étape 5.** Tester la sécurité dans le terminal KillerCoda :

```bash
# Sans jeton : 401
curl -s -o /dev/null -w "%{http_code}\n" localhost:8080/api/gamification/levels

# Avec le jeton de student1 : 200
TOKEN=$(curl -s -d grant_type=password -d client_id=angular-frontend -d username=student1 -d password=student1 \
  localhost:8180/realms/groupify/protocol/openid-connect/token | sed 's/.*"access_token":"\([^"]*\)".*/\1/')
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" localhost:8080/api/gamification/levels
```

La mémoire de KillerCoda est limitée : le fichier cloud réduit donc celle de chaque conteneur.
Si un conteneur s'arrête quand même, lancer moins de services : `docker compose up -d discovery-server api-gateway`.
La console Keycloak ne s'ouvre pas par le lien public, car son adresse est fixée à `localhost:8180`. Les commandes ci-dessus suffisent.

## 5. Ajouter un autre collègue

1. Copier son dossier dans `Backend`, à côté de `cource-service/MicroserviceCours`.
2. Dans `docker-compose.yml`, copier les deux blocs `course-db` et `course-group-service`, puis changer les noms, le port et les variables.
3. Ajouter le volume de sa base dans `volumes`, en bas du fichier.
4. Relancer `LANCER.bat`, puis vérifier dans Eureka.

## 6. Ce qu'il faut savoir expliquer

| Question possible | Réponse courte |
|---|---|
| Pourquoi pas `localhost` entre conteneurs ? | Dans un conteneur, `localhost` désigne ce conteneur. On utilise le nom du service, résolu par le réseau `groupify-net`. |
| Que veut dire `3307:3306` ? | Port 3307 sur le PC, 3306 dans le conteneur. Entre conteneurs, on garde 3306. |
| À quoi sert `depends_on` avec `service_healthy` ? | `depends_on` seul attend que le conteneur démarre. `service_healthy` attend qu'il soit prêt. |
| À quoi sert un volume ? | Garder les données quand on supprime le conteneur. |
| Pourquoi deux adresses Keycloak ? | `issuer-uri` = adresse écrite dans le jeton (`localhost:8180`). `jwk-set-uri` = adresse interne pour lire les clés (`keycloak:8180`). |
| Pourquoi deux étapes dans le Dockerfile ? | La première compile avec Maven. La seconde garde seulement Java et le jar : image plus légère. |
| Pourquoi des variables d'environnement ? | La même image marche partout, sans modifier `application.yml`. |

Différences avec l'atelier : pas de Config Server (il n'est pas dans la grille), MySQL 8.4 au lieu de 5.6
(Spring Boot 3 demande une version récente), Keycloak sur 8180, et le realm importé automatiquement au lieu de l'import à la main.
