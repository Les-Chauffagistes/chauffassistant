# Déploiement Docker local

Ce mode utilise Docker Engine et Compose sur Linux **amd64**, avec ou sans
coordinateur USB. Il n’exige pas de compiler les images ni d’accéder au dépôt.
Les fichiers distribuables sont dans `packaging/docker/` dans ce dépôt (la vitrine les récupère depuis la release du serveur) et
la page publique `/installation/docker` les propose au téléchargement.

## Installation utilisateur

Télécharger `compose.yaml`, `compose.zigbee.yaml`, `env.example` et `setup.sh`
dans un même dossier. Sans dongle :

```sh
sh setup.sh
docker compose up -d
```

Avec dongle, sur la machine qui exécute Docker :

```sh
ls -l /dev/serial/by-id/
sh setup.sh /dev/serial/by-id/IDENTIFIANT_DU_DONGLE
docker compose up -d
```

Le script refuse de remplacer un `.env` existant. Il calcule le GID du port
série et active le fichier Compose Zigbee par `COMPOSE_FILE`. Le backend tourne
avec son utilisateur non privilégié ; seul le périphérique sélectionné est
transmis et son groupe ajouté. Aucun mode `privileged` ni montage global de
`/dev`. Ce mode suppose un moteur local standard, sans rootless ni userns-remap.

Ouvrir `http://localhost:8080` ou `http://IP_DU_SERVEUR:8080` depuis le LAN.
Le coordinateur apparaît dans Capteurs ; son chemin dans le conteneur est
`/dev/ttyZigbee`. Ne pas utiliser simultanément le dongle dans une autre application.
`HTTP_PORT` et `DISCOVERY_CIDR` sont configurables dans `.env`.

Le volume `backend_state` conserve préférences, clés SSH et données Zigbee.
PostgreSQL n’est pas inclus : le service actuel utilise le stockage local.
Ne pas faire fonctionner ce déploiement et l’installation native sur les mêmes
ports, ni partager leur dongle. L’accès est réservé au LAN de confiance.

## Redémarrage, mise à jour et sauvegarde

Les deux services utilisent `restart: unless-stopped`. Docker doit lui-même
être configuré pour démarrer avec le système. Un arrêt manuel reste respecté.

```sh
docker compose pull
docker compose up -d
docker compose logs --tail=100 backend
```

Fixer `CHAUFFASSISTANT_VERSION` dans `.env` pour choisir une version stable
publiée au lieu du tag mobile `latest`. Sauvegarder le volume après arrêt du
backend pour obtenir une copie cohérente, notamment du réseau Zigbee.
`docker compose down` conserve les données ; ne pas utiliser `--volumes`.

Après rebranchement USB, un conteneur peut conserver l’ancien périphérique :
`docker compose up -d --force-recreate backend`. Si le dongle a changé, modifier
`ZIGBEE_DEVICE` et `ZIGBEE_GID` (obtenu avec `stat -Lc '%g' CHEMIN`) dans `.env`.
Une règle udev spécifique peut être nécessaire si l’hôte attribue des droits
inhabituels ; ne pas rendre le port accessible à tous.

Docker Desktop sous Windows/macOS ne fournit pas de transmission USB directe.
USB/IP nécessite une configuration supplémentaire et une validation du dongle.
Préférer l’installation native pour un coordinateur USB sur ces OS.

## Publication des images — mainteneur

Le workflow `.github/workflows/build-server-images.yml` publie sur **GHCR**
après une publication réussie des installateurs. Il reprend la version de la
release `server-vX.Y.Z` et résout son tag vers la révision Git exacte. Les images
et les installateurs utilisent donc la même version et le même code.
Les pushes et les PR ne déclenchent pas ce workflow. Quand les installateurs
sont réutilisés, les builds Docker sont également ignorés.

Pour rattraper une version existante, après fusion de ce workflow sur `main`,
ouvrir **Actions → Local server Docker images → Run workflow**, puis saisir
par exemple `server-v0.2.7`. Cela construit uniquement les deux images depuis
le tag existant, sans reconstruire les installateurs ni créer de release.
Aucun lancement manuel n’est effectué par cette correction.

Les tags `latest` sont mis à jour après réussite des deux images, uniquement
si la version reste la plus récente release serveur stable. Publier une ancienne
version manuellement ne fait donc pas reculer `latest`.

- `ghcr.io/les-chauffagistes/chauffassistant-backend:VERSION` et `:latest`
- `ghcr.io/les-chauffagistes/chauffassistant-frontend:VERSION` et `:latest`

Le job utilise `GITHUB_TOKEN` avec `packages: write`. Il n’est pas nécessaire
de créer un compte Docker Hub ni de conserver un jeton personnel dans le dépôt.
Les images publiées ne couvrent pour l’instant que `linux/amd64`.

Après la première publication, ouvrir **Les-Chauffagistes → Packages**, puis
les paramètres de chacun des deux packages et choisir la visibilité **Public**
si l’installation doit fonctionner sans connexion GitHub. Les packages GHCR
publics autorisent les téléchargements anonymes ; vérifier également que la
politique de l’organisation autorise cette visibilité. Publier une image rend
accessible son contenu embarqué, dont le code applicatif ; la visibilité du
dépôt source reste un réglage distinct.

Avant d’annoncer le mode Docker, valider les téléchargements anonymes des deux
images depuis une machine vierge et un démarrage réel avec le dongle cible.
Cette modification prépare la distribution, sans publier d’image ni modifier
la visibilité des packages.

Références : [devices Compose](https://docs.docker.com/reference/compose-file/services/#devices),
[visibilité GHCR](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility),
[USB Docker Desktop](https://docs.docker.com/desktop/troubleshoot-and-support/faqs/general/).
