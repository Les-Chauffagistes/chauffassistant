# Maintenance des backends Python et de l’interface React

## Organisation

- `backend/chauffassistant/init.py` : composition du serveur local.
- `settings.py` : configuration Pydantic centralisée et validée.
- `v1/handlers/`, `middlewares/` : frontières HTTP, routes et erreurs.
- `services/` : équipements, régulation, sessions cloud et agent sortant.
- `drivers/` : mineurs, processus Zigbee, météo et clients réseau.
- `repositories/` : persistance et historique.
- `models/` : protocole, erreurs et règles communes.
- `frontend/src/components/`, `src/models/`, `src/lib/` : interface React/TypeScript.

Voir [les conventions d’architecture et un exemple de modification de consigne](architecture.md).

Les backends utilisent Python 3.13 et aiohttp, comme les services Python existants.
Go et Vue ne sont plus des dépendances de développement, de CI ou d’exécution.
Node 22 reste nécessaire pour le pont matériel Zigbee et l’interface web.

## Exécuter et vérifier

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
pip install --no-deps -e ./backend
ruff check --config backend/pyproject.toml backend
pytest -c backend/pyproject.toml backend/tests
python -m chauffassistant local
```

Dans un autre terminal : `npm ci --prefix frontend`, puis
`npm run dev --prefix frontend`. Le serveur Next.js écoute sur 5173 et utilise `BACKEND_URL` pour joindre le backend, `http://127.0.0.1:8080` par défaut. En production, construire avec `npm run build --prefix frontend` puis lancer `npm run start --prefix frontend` sur le port 3000. Le conteneur web exécute `.next/standalone/server.js`, avec `BACKEND_URL=http://backend:8080` dans Compose.

`python -m chauffassistant local --healthcheck` vérifie le processus HTTP sans envoyer de commande au matériel.

Les deux Dockerfiles installent les versions verrouillées dans
`backend/requirements.txt`. Pour les mises à jour, modifier les contraintes du
`pyproject.toml`, régénérer les lockfiles requirements dans un environnement
isolé et rejouer les tests Python, Zigbee, web et mobile. Les tests navigateur
utilisent une API simulée ; les tests Python utilisent des serveurs loopback.

## Migration des données

Les fichiers restent aux mêmes emplacements :

- `STATE_DIR/master.key` et `devices.enc` : AES-256-GCM, nonce de 12 octets,
  même donnée associée que l’ancienne version Go. Noms et identifiants conservés.
- `STATE_DIR/installation/` : maisons, pièces, configuration et historique JSONL.
- `STATE_DIR/cloud/` : association et journal de commandes.
- `ZIGBEE_DATA_DIR/` et `SSH_KNOWN_HOSTS` : identité réseau et clés SSH conservées.

Une donnée corrompue n’est pas remplacée silencieusement par des valeurs vides.
Les fichiers sont écrits avec remplacement atomique et permissions restrictives.
Les signatures internes du modèle thermique changent : l’apprentissage repart
de l’estimation initiale, sans modifier les consignes ni les programmations.

Arrêter l’ancien backend avant de lancer Python : deux processus ne doivent
jamais écrire le même état ni piloter les mêmes équipements. Les services
systemd installés antérieurement ne sont pas modifiés par cette migration.
Pour adapter leur `ExecStart`, utiliser le chemin absolu de
`<venv>/bin/python -m chauffassistant local`, conserver le répertoire de travail,
les variables et l’utilisateur du service.

## Sauvegarde et reprise

Avant une mise à jour, arrêter proprement le service et sauvegarder l’ensemble
du répertoire d’état, de l’identité Zigbee et du fichier known_hosts, avec leurs
permissions. Le fichier master.key est indispensable pour relire devices.enc.
Pour le cloud, conserver le volume et son UID 65532 ; le local conserve UID 1000.
Une seule réplique cloud est supportée : état sur disque et broker en mémoire.

Pour revenir à une image précédente, restaurer son tag dans la stack GitOps et
utiliser la procédure standard du dépôt deploy. Restaurer la sauvegarde d’état
si une version future introduit une migration de format. Les confirmations de
connexion et requêtes en cours ne survivent pas à un redémarrage ; recommencer
la connexion depuis l’application. Une commande dont le résultat est incertain
ne doit pas être rejouée sans vérifier l’équipement.

En cas de panne : vérifier `/api/v1/health`, les logs JSON et l’espace disque ;
pour Zigbee, `/api/v1/zigbee/status` et les permissions USB ; pour le cloud,
`/api/v1/cloud` côté local et la connectivité HTTPS sortante. Aucune dépendance
à Codex n’est nécessaire pour démarrer, tester, consulter les logs ou restaurer.

## Validation matérielle et mise en service

Les tests simulés ne remplacent pas la vérification sur chaque firmware pris
en charge. Avant de basculer une installation, vérifier en mode observation la
comparaison des mesures et des consignes, puis valider explicitement les commandes,
la perte du capteur master, l’arrêt manuel, les presets et les reprises réseau.
Cette migration du dépôt ne remplace ni le backend local déjà lancé ni l’image
cloud référencée dans le GitOps. La mise en service reste une opération distincte.

## Installation personnelle de cette machine

Les services utilisateur `chauffassistant-backend.service` et
`chauffassistant-dev.service` exécutent maintenant le paquet installé dans
`.venv` et le serveur `frontend/.next/standalone/server.js`. Le web reste sur
le port 5173 et relaie l’API sur `127.0.0.1:8080`. Les drop-ins Zigbee, les
réglages de chauffage et l’association cloud ont été conservés.

Une sauvegarde privée des données, des clés et des anciennes unités a été créée
avant bascule dans `artifacts/local-service-migration/`. Ce répertoire est ignoré
par Git ; son contenu ne doit pas être publié.

Après une modification du backend, réinstaller le paquet avec
`.venv/bin/python -m pip install --no-deps ./backend`, puis redémarrer le service
backend. Après une modification du web, reconstruire `frontend` avant de
redémarrer son service. Les services utilisent une version installée/construite,
pas le rechargement automatique du code source.

```sh
systemctl --user status chauffassistant-backend.service chauffassistant-dev.service
systemctl --user restart chauffassistant-backend.service chauffassistant-dev.service
journalctl --user -u chauffassistant-backend.service -u chauffassistant-dev.service -n 50
```

La bascule de cette installation personnelle ne modifie pas le service cloud staging.

### Journal des commandes API

Les mutations API sont enregistrées dans l’historique local (fichiers JSONL, rétention existante de 30 jours) et dans le journal structuré du backend sous le message `api_command`. Sont inclus : heure, identifiant de requête, méthode, chemin sans paramètres de requête, équipement, statut HTTP, source locale/cloud, IP lorsque connue et paramètres opérationnels autorisés (par exemple ON/OFF ou watts).

Le corps brut, les mots de passe, cookies, jetons, codes d’association et les configurations de pools ne sont pas copiés. Les requêtes JSON invalides et les refus d’origine à l’association cloud sont également tracés. Les lectures GET/HEAD et OPTIONS ne sont pas journalisées comme commandes.

L’interface affiche ces détails dans les événements de l’historique. Le champ `actor=unauthenticated_local` indique que l’API locale n’authentifie pas encore les utilisateurs ; une adresse IP ne constitue pas une identité. Le relais cloud fournit son identifiant de commande, mais pas l’identité utilisateur ni son IP : ces valeurs ne sont pas inventées.

Le serveur Next.js doit démarrer avec le préchargement `audit-peer.cjs` (déjà inclus dans `npm start`, `npm run dev` et le Dockerfile). Ce module remplace l’en-tête d’audit par l’adresse du socket TCP, puis le proxy transmet cette valeur au backend. Le backend ne l’utilise que depuis un pair loopback ; les en-têtes `X-Forwarded-For` fournis par un client ne sont pas considérés comme une preuve. Derrière un proxy supplémentaire, l’adresse peut être celle de ce proxy. Un processus local compromis reste capable de falsifier des traces ; ceci n’est pas un journal inviolable.

Pour le service systemd personnel, utiliser `node --require ./audit-peer.cjs server.js` dans le répertoire `.next/standalone`. Sans le préchargement, le backend verra uniquement le pair du proxy. Les détails manquants des anciens événements ne peuvent pas être reconstitués rétroactivement.

## HTTPS sur une installation autonome

Le serveur web standalone accepte `HTTPS_CERT_FILE` et `HTTPS_KEY_FILE`.
Indiquez les chemins d’un certificat PEM et de sa clé privée et redémarrez
le frontend. Pour un certificat auto-signé, incluez le nom d’hôte ou l’adresse
IP dans les SAN et importez le certificat dans les appareils de confiance.
Gardez la clé privée sur la machine serveur. Sans ces variables, l’interface
démarre en HTTP comme auparavant.
