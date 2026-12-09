# ChauffAssistant — Chauffagistes Core

Application locale Python 3.13 / aiohttp et Next.js / React / TypeScript pour superviser les capteurs et piloter le chauffage par mineurs compatibles. Le serveur n’affiche que les équipements réels détectés : aucune donnée de démonstration n’est injectée au démarrage. Les équipements simulés sont réservés aux tests.

Le [cadrage produit, les cas d’utilisation et la liste des fonctionnalités](docs/cadrage-produit.md) sont regroupés dans un document de travail destiné à la revue de l’équipe.

## Aperçu

Maisons, pièces et équipements :

![Vue Maisons de ChauffAssistant](docs/images/maisons.png)

Consignes et puissance de chauffage par zone :

![Vue Thermostats de ChauffAssistant](docs/images/thermostats.png)

Captures de l’application avec un scénario de test isolé, sans données ni commandes sur du matériel réel.

## Tests et releases

La CI utilise les runners hébergés par GitHub pour les tests Python, React, Zigbee, Playwright et Docker.

Les **Conventional Commits** alimentent Release Please : une PR met à jour la version commune et le [changelog](CHANGELOG.md). Sa fusion publie une release GitHub du paquet Python. Le workflow des installateurs publie les paquets natifs ; un workflow dédié publie ensuite les images Docker sur GHCR avec la même version serveur. `fix:` incrémente le patch, `feat:` la mineure et `feat!:` la majeure.

Voir [les prérequis des runners, les réglages GitHub et les commandes de vérification](docs/ci-cd.md).

## Capteurs Zigbee

Le réseau dédié utilise le Sonoff ZBDongle-E via zigbee-herdsman/Ember. Dans **Réglages → Capteurs**, vous pouvez appairer et renommer les appareils et, si nécessaire, partager leurs données en MQTT. Le pont est relancé automatiquement en cas de déconnexion du dongle ou de blocage. Voir [la mise en route du dongle et des capteurs](docs/zigbee-zbdongle-e.md). Le backend supervise le module Node dans `zigbee/`.

## Connexion et préférences

La connexion essaie automatiquement `root` sans mot de passe puis affiche le formulaire si nécessaire. Les noms et identifiants sont sauvegardés chiffrés localement et restaurés au redémarrage. Le contrôle AUTO de ChauffAssistant est retiré ; la ventilation manuelle du firmware est acceptée. Voir [les détails et l’ajout de presets TOML](docs/connections-and-preferences.md).

## Instance de développement

L’interface Next.js peut écouter sur `0.0.0.0:5173` avec le backend sur `127.0.0.1:8080`. Les routes serveur Next.js relaient `/api` vers le backend Python. Les services utilisateur installés sur cette machine sont `chauffassistant-backend.service` et `chauffassistant-dev.service`.

```sh
systemctl --user restart chauffassistant-backend.service chauffassistant-dev.service
```

Le backend Python se lance avec `python -m chauffassistant local`. Next.js recharge les composants React. Sur l’installation personnelle de cette machine, les services utilisateur ont été basculés vers `.venv/bin/python -m chauffassistant local` et le serveur Next.js standalone. Les ports restent 8080 pour l’API et 5173 pour le web.

## Presets BOSminer

Deux vues de puissance : **Tuner** avec cible en watts, et **Preset** avec snapshots, imports TOML et éditeur de profils Low/High/Shutdown/Tuner. Les presets peuvent être créés, importés et modifiés sous thermostat. Modifier le preset utilisé par un mineur en fonctionnement redémarre BOSminer pour appliquer la modification. Les presets inactifs sont enregistrés pour une utilisation ultérieure. Lire [le fonctionnement, les validations et le retour au tuner](docs/bosminer-presets.md). Les presets existants sont lus en SSH après connexion. Les profils manuels sont acceptés, les protections du firmware restent conservées.

## Docker Compose

Pour installer les images publiées sans compiler le projet, voir le
[déploiement Docker avec dongle Zigbee optionnel](docs/docker.md). La vitrine
propose ce mode sur `/installation/docker`. Les commandes ci-dessous restent
destinées à la construction depuis les sources.

Prérequis : Docker avec Compose. Créer `.env` à la racine :

```env
POSTGRES_PASSWORD=remplacer_par_un_secret_local
HTTP_PORT=8080
DISCOVERY_CIDR=192.168.1.0/24
```

```sh
docker compose up --build
```

Les préférences chiffrées et les empreintes SSH sont conservées dans le volume `backend_state`. La première empreinte des nouveaux mineurs du LAN est mémorisée ; les changements de clé sont refusés.

Ouvrir http://localhost:8080. PostgreSQL et le backend ne publient pas de ports sur l’hôte. L’interface est accessible sur le LAN. Les images et dépendances nécessitent Internet lors de la première construction ; aucun cloud à l’exécution. L’authentification locale est optionnelle : choisir un compte administrateur au premier démarrage ou dans Réglages → Accès local.

## Fonctionnalités livrées

- Modèles Device, MinerInfo/Status/Capabilities, HeatingDevice, Room, TemperatureSensor et Thermostat.
- Interfaces optionnelles, service injecté dans les handlers HTTP et communications bornées/annulables.
- Découverte LAN au démarrage et via **Rechercher les mineurs**, avec déduplication.
- [Avalon Nano 3S](docs/avalon-nano-3s-api.md) : identification, métriques réelles, modes de chauffe documentés, endpoint de redémarrage. Lectures validées sur le LAN ; écritures non testées sur le matériel.
- [Braiins BOSminer](docs/braiins-bosminer-api.md) : identification du modèle et télémétrie via TCP 4028. Contrat historique en lecture seule, complété par les contrôles GraphQL vérifiés pour le S9 22.08.1 : connexion, Power Target, ventilation automatique et démarrage/arrêt avec verrouillage de sécurité.
- Interface utilisant les capacités pour afficher les contrôles, valeurs indisponibles indiquées explicitement et consommation Braiins marquée comme estimation.
- PostgreSQL et migration initiale versionnée appliquée par un service dédié.

**Les appareils joignables sont redécouverts au redémarrage ; les noms et identifiants sont conservés dans le stockage local chiffré. PostgreSQL est initialisé mais pas encore connecté au service.** Le contrôle AUTO a été retiré. Les maisons, pièces et affectations sont enregistrées dans le stockage local.

## API minimale

Routes préfixées par `/api/v1` :

| Méthode | Route | Corps |
|---|---|---|
| GET | `/health` | — |
| GET | `/devices` | — |
| GET | `/rooms` | — |
| POST | `/devices/discover` | — |
| PUT | `/devices/{id}/control-mode` | `{"mode":"manual"}` ou `{"mode":"thermostat"}` |
| PUT | `/devices/{id}/heat-mode` | `{"mode":"low"}` (Avalon) |
| PUT | `/devices/{id}/reboot` | `{}` (Avalon) |

Pour le S9 22.08.1, connecter les contrôles sur sa carte avec ses identifiants Braiins. Les routes `credentials`, `power-target`, `fan` et `mining` sont décrites dans le contrat Braiins. La ventilation manuelle est acceptée ; les paramètres de refroidissement et protections du firmware sont conservés. Les commandes manuelles de pilotage requièrent le mode manuel. Sous thermostat, la création et l’édition des presets restent accessibles. Les IDs réels sont fournis par la découverte. Aucune API de commande shell/SSH arbitraire.

## Développement et vérification

Python 3.13, Node 22 et npm :

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
pip install --no-deps -e ./backend
pytest -c backend/pyproject.toml backend/tests
ruff check --config backend/pyproject.toml backend
python -m chauffassistant local
```

Dans un autre terminal :

```sh
cd frontend
npm ci
npm run build
npm run dev
```

Configuration frontend : `BACKEND_URL` (défaut `http://127.0.0.1:8080`,
`http://backend:8080` dans Compose). Le mode développement écoute sur 5173 ;
`npm run build --prefix frontend` puis `npm run start --prefix frontend` lancent
la version de production sur 3000. Le conteneur utilise la sortie Next.js standalone.

Configuration backend : `HTTP_ADDR` (défaut `:8080`), `DISCOVERY_CIDR` (optionnel, IPv4 privé /22 à /30). La recherche est limitée à 1024 adresses et 24 workers, avec un délai global de 45 secondes. En Docker, choisir le LAN, pas le réseau bridge du conteneur.

## Migration Python / React

Le serveur local utilise `python -m chauffassistant local`. Le pont Zigbee Node.js est conservé pour ses bibliothèques matérielles. Voir [la maintenance et la reprise](docs/maintenance.md) et [les conventions d’architecture](docs/architecture.md).

## Suite du développement

- Étendre les contrôles Braiins à d’autres versions après vérification de leurs contrats ; valider les écritures sur le matériel après connexion de l’utilisateur.
- Brancher le stockage PostgreSQL si nécessaire pour les déploiements plus importants.
- Étendre les intégrations Zigbee selon les besoins ; la régulation multizone et les protections sur sondes périmées sont décrites dans [la documentation des thermostats](docs/thermostats.md).
- Étendre la calibration et les automatisations aux équipements compatibles.

Le MVP complet n’est pas encore livré ; ce dépôt fournit le socle et les premiers drivers réseau.

## Interface web et smartphone

L’interface reprend le logo officiel et les couleurs des Chauffagistes. La vue **Maisons** présente les totaux et les maisons, leurs pièces et leurs mineurs/capteurs. Les équipements non affectés restent visibles. **Réglages** regroupe les maisons/pièces, les affectations, la découverte et les réglages des mineurs, ainsi que l’appairage des capteurs. L’organisation est appliquée avec « Enregistrer l’organisation ».

Sur smartphone, la navigation reste accessible en bas de l’écran. Dans **Réglages**, toucher une catégorie ouvre son formulaire et le bouton **Catégories des réglages** ramène à la liste. Les courbes et les tableaux se parcourent au doigt. Voir le [guide illustré](docs/documentation-ui.md).

L’organisation est stockée dans `STATE_DIR/installation/installation.json`. Le backend collecte la télémétrie chaque minute, même sans navigateur ouvert. L’historique conserve les relevés et les actions HTTP (sans corps de requêtes ni identifiants), dans des fichiers JSONL quotidiens, pendant 30 jours. Les affectations au moment du relevé sont conservées après les déplacements d’équipements. Les périodes antérieures à la mise en service ne sont pas reconstituées. Les températures ASIC restent distinctes des températures ambiantes ; les mesures indisponibles ou périmées sont exclues des courbes.

Routes : `GET/PUT /api/v1/installation` et `GET /api/v1/history` (filtres `since` au format RFC3339, `id`, `kind`, `house`, `room`). La vue est limitée aux 5 000 relevés les plus récents correspondant aux filtres ; réduire la période pour exporter davantage de données par tranches. Le frontend offre des filtres, une courbe par équipement et un export CSV de la sélection.

## Thermostats par zone

Consignes globales et locales, master explicite, profils thermiques et météo, estimation progressive des pertes, simulation et pilotage des mineurs compatibles : voir [la configuration et les limites de la régulation](docs/thermostats.md). Le pilotage est désactivé par défaut. Les mineurs calibrés peuvent sauter des paliers selon le besoin. La durée maximale sans mesure est de 15 minutes par défaut et se configure avec `SENSOR_STALE_AFTER`.

### Programmation du thermostat

Dans les réglages des thermostats, ajoutez des plages dans « Horaires du thermostat » :
par exemple 06:00–22:00 à 20 °C et 22:00–06:00 à 17 °C.
Les plages se répètent chaque jour ; le début est inclus, la fin exclue.
Elles peuvent traverser minuit mais ne peuvent pas se chevaucher dans une même programmation.
En dehors des plages, la consigne habituelle s’applique.

Le fuseau horaire est réglable (Europe/Paris par défaut), indépendamment du serveur,
et suit les changements d’heure. Une heure sautée au printemps n’est pas exécutée ;
une heure répétée à l’automne suit la même plage aux deux passages.
Chaque zone peut aussi avoir ses propres plages, prioritaires sur la programmation globale.
Hors plage locale, une consigne locale fixe reste prioritaire ; si elle est vide,
la zone suit la programmation globale. Les réglages sont conservés après redémarrage
et le moteur réévalue la consigne toutes les 30 secondes, en respectant ses temporisations de commande.
Cliquez sur « Enregistrer la régulation » pour appliquer les modifications.

## Sources de capteurs

Deux modes sont proposés : dongle Zigbee dédié, ou réseau existant via MQTT, Zigbee2MQTT, Home Assistant, deCONZ ou HTTP. Les sources externes sont en lecture seule, avec prévisualisation, sélection et attribution aux pièces. Voir [le guide des sources de capteurs](docs/sources-capteurs.md).
