# Architecture et conventions de contribution

## Organisation

Le backend utilise Python 3.13 et aiohttp. Il sépare
les handlers HTTP, les services, les modèles, les middlewares et la configuration.
Les logs utilisent directement `chauff_cmn.logging.configure` et `logger`.
La configuration est validée par `pydantic_settings.BaseSettings`.

Le package reste nommé `chauffassistant` pour permettre une installation Python
standard. Le serveur local a sa factory dans `init.py`. Il n’y a pas de lecture d’environnement
éparpillée dans les services.

Le frontend utilise Next.js / React / TypeScript avec l’App Router. `src/app/layout.tsx` définit la page racine et
ses styles ; `src/app/page.tsx` monte l’interface interactive marquée `use client`.
Les composants, modèles et utilitaires restent dans `src/components`, `src/models`
et `src/lib`.

`src/app/api/[...path]/route.ts` relaie les appels vers une origine fixe définie
par `BACKEND_URL`, via `src/server/backend.ts`. Le client HTTP Node conserve le
Host de l’utilisateur et son Origin pour les contrôles du backend ; un en-tête
X-Forwarded-Host fourni par l’appelant n’est pas utilisé comme identité.
Les réponses SSE sont transmises en streaming, les corps de requête sont bornés
et aucune écriture n’est rejouée automatiquement. Ce relais ne contient pas
la logique de régulation : elle reste dans les services Python.

Le conteneur web exécute le serveur Node de la sortie `standalone`, sur le port
3000, sans nginx. `BACKEND_URL` est une variable serveur évaluée à l’exécution,
pas une URL injectée dans le navigateur. Le GitOps commun n’est pas modifié.

## Répartition du backend

```text
backend/chauffassistant/
  __main__.py              CLI et lancement du serveur
  init.py                  composition et cycle de vie des dépendances
  settings.py              environnement, valeurs par défaut et validation
  v1/handlers/             décodage HTTP, routes, réponses et confirmation navigateur
  middlewares/             réponses d’erreur et en-têtes communs
  services/                cas d’utilisation et orchestration métier
  models/                  erreurs, protocole distant et règles communes
  repositories/            fichiers, chiffrement, historique et état cloud
  drivers/                 interfaces externes : mineurs, Zigbee, météo, auth, cloud
```

Les services ne manipulent pas de `web.Request` ou `web.Response` et n’importent
ni les handlers ni aiohttp. Les pilotes ne dépendent pas des services métier.
Les modèles et repositories ne dépendent pas des pilotes ni du transport HTTP.
Les tests de `test_architecture.py` vérifient ces directions de dépendance.

Cette séparation ne signifie pas que tout est interchangeable sans travail :
les modèles de configuration restent des objets JSON compatibles avec l’API
existante et certains modules, notamment le pilote Braiins et la régulation,
restent volumineux. Ils peuvent être découpés à l’occasion d’une évolution
fonctionnelle ciblée, avec leurs tests de contrat.

## Exemple : modifier une consigne

1. Le client utilise `PUT /api/v1/heating`.
2. `v1/handlers/local.py` décode la requête et appelle `Heating.save`.
3. `services/heating.py` valide les règles, sauvegarde et réévalue les zones.
4. Les écritures sur disque passent par `repositories/storage.py`.
5. Le moteur demande une opération au service des équipements ; le pilote
   exécute exclusivement les commandes prises en charge par le firmware.

Le chemin distant passe par l’agent, qui contrôle l’allowlist et journalise les
mutations avant d’appeler le même adaptateur de commandes locales. Il ne crée
pas une seconde implémentation de la régulation et ne nécessite pas un aller-retour
HTTP vers le serveur local lui-même.

Le cloud expose ses routes dans `v1/handlers/cloud.py`. Les règles de comptes,
sessions, codes temporaires et associations vivent dans `services/cloud.py` ;
les files bornées de relais dans `services/broker.py` ; la publication atomique
de l’état dans `repositories/cloud.py`.

## Configuration et logs

`Settings` valide les variables existantes : adresse HTTP, stockage local,
découverte LAN, paramètres Zigbee, clé SSH, météo et niveau de logs.
`CloudSettings` valide séparément les URL et le stockage du cloud.
Les paramètres sont injectés aux services et pilotes lors de la composition.
Les variables et formats persistants existants sont conservés.

Les clés météo sont masquées dans la représentation de la configuration. Les
erreurs de démarrage affichent les champs invalides sans afficher leurs valeurs.
La configuration n’est pas journalisée intégralement.

Le logger commun produit notamment `timestamp`, `level`, `service`, `message`
et les champs de contexte de trace. Les handlers ne journalisent pas les corps,
cookies ou codes de connexion ; les access logs aiohttp restent désactivés pour
éviter la publication de la query string du parcours de confirmation.

`chauff-cmn` est épinglé sur la révision publique
`5d3283912a796de7941511c35d7d1ec7c5a148f0`, correspondant au tag `v0.4.20` utilisé
par l’application d’authentification de référence. L’installation utilise
l’archive source publique avec `subdirectory=python`, sans nouveau secret privé.
Le projet amont applique la version du tag lors de sa publication : les métadonnées
de l’archive source indiquent donc `0.1.0`, alors que la révision du code est celle
du tag `v0.4.20`. La provenance fait foi dans la dépendance URL verrouillée.

## Tester et ajouter une fonctionnalité

- Ajouter la règle métier dans le service concerné et la vérifier avec un faux
  équipement ou un faux transport.
- Placer les nouveaux échanges de protocole dans un pilote, avec réponses simulées,
  délais et limites de taille.
- Ajouter le contrat HTTP dans les handlers et tester les statuts et autorisations.
- Ajouter le client réseau dans `frontend/src/lib`, ses types dans `src/models`
  et ses éléments d’interface dans `src/components`.
- Étendre les parcours navigateur quand le comportement visible change.
- Mettre à jour le cadrage produit si la fonctionnalité modifie le périmètre annoncé.

Le service des équipements accepte un prober injecté ; celui des capteurs accepte
un pont Zigbee injecté. Le thermostat reçoit les services de mesures, de commande
et de météo. Les tests existants utilisent ces objets simulés et des serveurs
loopback, sans accès aux mineurs ou aux ports USB du domicile.

## Particularités conservées

Le serveur local garde une persistance sur fichiers, le chiffrement des identifiants,
un pont Node.js pour les bibliothèques Zigbee et un moteur de régulation autonome.
Le cloud garde son volume et une seule réplique. Une base partagée n’est pas
introduite uniquement pour reproduire les autres applications.

## Accès local

Le compte local optionnel est décrit dans [authentification-locale.md](authentification-locale.md). Le middleware protège les routes HTTP et les flux SSE ; la gestion des mots de passe et sessions reste dans `services/local_auth.py`. Le cloud ne peut pas contourner cette protection.


## Fournisseurs de capteurs

`SensorManager` conserve le service USB `Sensors` et lui ajoute des fournisseurs externes en lecture seule. Le protocole `SensorProvider` émet des mesures normalisées et des changements de connexion ; MQTT et les API HTTP/WebSocket restent dans les pilotes. Le moteur de chauffage conserve uniquement son interface `sensors.list(at)`. Voir [sources-capteurs.md](sources-capteurs.md).
