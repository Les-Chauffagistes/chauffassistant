# Sources de capteurs : réseau dédié ou réseau existant

ChauffAssistant propose deux modes dans **Réglages → Capteurs → Ajouter une source de capteurs** :

1. **Réseau Zigbee dédié** : un dongle USB est connecté au serveur. ChauffAssistant utilise son pont Zigbee intégré, sans Home Assistant, broker MQTT ni Zigbee2MQTT à installer. Le réseau et les appareils déjà appairés sont conservés.
2. **Réseau existant** : des connecteurs en lecture seule récupèrent les mesures d’une passerelle ou d’un système domotique. Aucun dongle supplémentaire et aucun réappairage ne sont nécessaires.

Le deuxième mode ne donne pas accès directement à un réseau radio arbitraire. Le coordinateur, la passerelle ou le logiciel existant doit exposer une interface accessible. MQTT, Zigbee2MQTT, Home Assistant, deCONZ et HTTP sont des méthodes de connexion de ce mode, pas des modes supplémentaires.

## Choisir et importer les capteurs

1. Choisir le mode et, pour un réseau existant, la méthode de connexion.
2. Renseigner l’adresse et les identifiants nécessaires. Le mot de passe MQTT et les tokens restent masqués ; laisser un champ vide pendant une modification conserve le secret enregistré.
3. Utiliser **Tester la connexion** pour vérifier l’accès et prévisualiser les premières valeurs. Avec MQTT, un broker accessible peut ne fournir aucune mesure avant le prochain rapport.
4. Enregistrer la source, puis utiliser **Tester et découvrir**. Le gestionnaire reçoit aussi les nouvelles mesures en arrière-plan lorsque la source est activée.
5. Sélectionner les capteurs à importer. Ils peuvent être associés immédiatement à une pièce, ou ultérieurement dans Maisons et pièces. Enregistrer la sélection.
6. Les capteurs importés sont alors utilisables comme références des thermostats, avec les mêmes règles que les capteurs du dongle local.

Il est possible de conserver un réseau dédié et plusieurs sources externes. La limite actuelle est de 8 sources externes, 128 appareils découverts par source et 32 correspondances manuelles par source générique. Une découverte ne commande pas les équipements et n’importe rien silencieusement.

## Méthodes disponibles

| Méthode | Configuration | Découverte et mises à jour |
| --- | --- | --- |
| MQTT générique | Broker, port, TLS, identifiants facultatifs ; topics et correspondances | Souscription seule aux topics configurés ; mises à jour à la réception des messages. |
| Zigbee2MQTT | Broker et préfixe, `zigbee2mqtt` par défaut | Inventaire `bridge/devices`, états des capteurs de température, disponibilités et état du bridge. Le bridge doit signaler `online` ; un broker connecté seul ne suffit pas. Aucun message de commande publié. |
| Home Assistant | Origine du serveur et token existant | Lecture REST des entités `sensor` de classe température, puis événements WebSocket `state_changed` ; polling de secours. |
| deCONZ / Phoscon | Origine de la passerelle et clé API existante | Lecture REST des ressources de température et d’humidité ; port WebSocket lu dans la configuration ; événements déclenchant une nouvelle lecture. |
| API HTTP personnalisée | URL d’un endpoint JSON, Bearer ou Basic facultatif, chemins des mesures | Requêtes GET uniquement, selon l’intervalle configuré. Aucun script ou template exécuté. |

Home Assistant et deCONZ n’ont pas besoin de MQTT. Les connecteurs ne créent pas de compte ni de token sur les passerelles : un utilisateur autorisé doit fournir un accès déjà existant. Un token HA peut disposer de droits plus larges côté HA ; ChauffAssistant n’utilise que les lectures et la souscription aux événements.

### Exemple MQTT générique

Topic : `maison/salon/mesures`

```json
{"temperature":20.5,"humidity":48,"battery":83,"time":"2026-11-21T12:00:00Z"}
```

Correspondance dans le formulaire : température `temperature`, humidité `humidity`, batterie `battery`, date de mesure `time`, unité Celsius. Pour un payload simple comme `20.5`, laisser le chemin de température vide. Les filtres MQTT `+` et `#` sont acceptés ; chaque topic correspondant possède un identifiant distinct. Éviter une souscription trop large si un filtre ciblé suffit.

Les chemins sont des accès pointés à des clés JSON ou des indices de tableau, par exemple `mesures.salon.temperature` ou `mesures.0.temperature`. Il ne s’agit pas d’expressions JSONPath exécutables. Des noms d’objet stables sont préférables à des indices si l’API réordonne ses tableaux. Plusieurs correspondances permettent de lire des sondes ou canaux différents sur le même endpoint.

### Horodatage et valeurs conservées

- Les mesures ISO 8601 et timestamps Unix en secondes ou millisecondes sont acceptées. Les dates de plus de 60 secondes dans le futur sont refusées.
- Un message MQTT conservé (`retain`) sans date de mesure reste en attente ; le moment de sa réception n’est jamais utilisé pour le rendre frais.
- Un message MQTT en direct sans champ de date configuré utilise son heure de réception. Si un chemin de date est explicitement configuré, son absence ou son invalidité ne crée pas de date de secours.
- Pour Zigbee2MQTT, activer `last_seen` dans l’installation existante permet d’utiliser les mesures conservées après reconnexion. ChauffAssistant ne change pas ce réglage à distance.
- Home Assistant utilise `last_reported`, puis `last_updated` lorsqu’il est absent. deCONZ utilise la date `lastupdated` de la ressource de température.
- Une API HTTP générique sans chemin de date est considérée comme une lecture actuelle à chaque réponse. Si elle peut renvoyer des données mises en cache, configurer impérativement leur date réelle : le serveur ne peut pas deviner l’âge d’une valeur non horodatée.

Une lecture invalide ou ancienne ne prolonge pas la dernière température valide. La valeur reste éventuellement visible, mais sa disponibilité et son âge gouvernent son utilisation. Une perte de connexion rend la source indisponible et les mesures ne sont plus utilisables pour chauffer. La reconnexion est automatique avec temporisation progressive, plafonnée à 30 secondes. Un échec WebSocket ne supprime pas le polling HTTP de secours.

## Identités, pièces et doublons

Les sources ont un identifiant persistant. Les capteurs génériques ont un identifiant dérivé de leur source et de leur règle ou topic ; les entités HA utilisent leur `entity_id`. Modifier un nom d’affichage ne change pas l’identité.

Une adresse IEEE Zigbee valide permet de reconnaître un capteur exposé par plusieurs systèmes et de conserver son identifiant `zigbee-0x…`, compatible avec le réseau dédié. Zigbee2MQTT la fournit ; deCONZ permet de la retrouver dans `uniqueid`. Les correspondances génériques peuvent l’indiquer explicitement. Une seconde importation connue comme doublon est refusée ; si le même identifiant apparaît aussi sur le réseau dédié, celui-ci est prioritaire.

Il n’existe pas de dédoublonnage universel quand une intégration ne fournit aucune identité physique fiable. Sans cette information, deux entités qui mesurent la même pièce peuvent être deux capteurs différents. Choisir une seule source pour le même appareil. Pour un appareil avec plusieurs sondes ou canaux, ne pas affecter la même adresse IEEE à toutes les correspondances : les canaux doivent rester distincts. deCONZ conserve des identités par endpoint lorsqu’un même appareil expose plusieurs ressources de température.

Les imports, noms locaux et identités sont enregistrés. Après redémarrage, les capteurs importés restent visibles hors ligne jusqu’à leur redécouverte ; leurs identifiants et associations aux pièces sont conservés. Les mesures ne deviennent pas fraîches simplement parce que l’application redémarre.

## Gestion et sécurité

- Sur le réseau dédié, l’appairage, le renommage et la suppression agissent sur le dongle. La suppression demande confirmation et nécessite ensuite un réappairage si l’appareil est réutilisé.
- Sur une source externe, renommer ne change que le nom local ; retirer un capteur ne fait que le désimporter. Supprimer une source ne supprime aucun appareil de sa passerelle.
- Désactiver le dongle conserve son réseau et ses données. Ne jamais utiliser simultanément le même dongle depuis une autre application.
- Les mots de passe et tokens sont chiffrés avec le stockage AES-GCM existant, dans le répertoire `sources` du dossier Zigbee. Les réponses API exposent seulement des indicateurs `password_set` et `token_set`. Les audits ne recopient pas les corps de configuration.
- Les certificats TLS sont vérifiés. Les redirections HTTP sont refusées, les corps et files MQTT sont bornés et les erreurs publiques ne révèlent pas les tokens. Les URL sont renseignées sans identifiants intégrés ni paramètres de requête ; utiliser les champs de credentials.
- La configuration des sources et leur découverte passent par les mêmes contrôles d’accès local que les autres API. Ces nouvelles opérations ne sont pas exposées par l’allowlist du relais cloud ; les mesures normalisées restent consultables via l’API de capteurs existante lorsque le relais est autorisé.
- Le chauffage ne connaît aucun connecteur. Il utilise uniquement l’identifiant, l’état, la température et sa date. Une référence absente, hors ligne ou périmée déclenche la sécurité existante. Supprimer une source ne choisit jamais automatiquement une autre référence.

Les nouveaux adaptateurs utilisent `SensorProvider.run(emit, connected)` et sont enregistrés dans `drivers/sensor_providers.py`. Le gestionnaire `services/sensor_sources.py` compose ces adaptateurs avec le service USB existant, conserve les imports et les noms, et expose la même liste à la régulation et à l’historique. Le client MQTT utilise un thread réseau borné et transmet ses événements à asyncio. La boucle Windows Proactor reste disponible pour le pont USB : les deux sources peuvent cohabiter sans modifier la politique globale des boucles.

## Références des protocoles

- [Zigbee2MQTT — Topics et messages](https://www.zigbee2mqtt.io/guide/usage/mqtt_topics_and_messages.html)
- [Home Assistant — API WebSocket](https://developers.home-assistant.io/docs/api/websocket/)
- [deCONZ — Capteurs](https://dresden-elektronik.github.io/deconz-rest-doc/endpoints/sensors/)
- [deCONZ — WebSocket](https://dresden-elektronik.github.io/deconz-rest-doc/endpoints/websocket/)
- [Eclipse Paho — Client Python](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)

## Partager les mesures du dongle dédié par MQTT

Configurez le serveur ChauffAssistant avec `MQTT_EXPORT_HOST` et, selon votre
broker, `MQTT_EXPORT_PORT`, `MQTT_EXPORT_USERNAME`, `MQTT_EXPORT_PASSWORD`
et `MQTT_EXPORT_TLS=true`. Le préfixe par défaut est `chauffassistant/zigbee`
(`MQTT_EXPORT_TOPIC`). Le serveur publie uniquement les capteurs du dongle
dédié et conserve leur horodatage de mesure. Il ne s’abonne à aucun topic de
commande.

Sur une autre installation, choisissez **Réseau existant → Zigbee2MQTT**,
indiquez le même broker et le préfixe ci-dessus, puis découvrez et importez
les sondes de température. Le mode MQTT générique permet aussi de lire les
mesures d’énergie avec des correspondances adaptées. Pour le compte du second
serveur, limitez les droits sur le broker à la lecture de ce préfixe.

### Broker intégré

Dans **Sources de capteurs → Réseau Zigbee dédié**, cochez **Partager les mesures
du dongle via MQTT**, choisissez un port et saisissez un mot de passe de 12
caractères minimum. Cette option est désactivée par défaut. Le broker démarre
avec ChauffAssistant, s’arrête si le partage ou le dongle est désactivé et
ne reçoit aucune commande. Le compte `capteurs` peut uniquement lire le flux
`chauffassistant/zigbee/#`.

Sur le second serveur, utilisez **Réseau existant → Zigbee2MQTT**, l’adresse
LAN de ChauffAssistant, le port choisi, le compte `capteurs` et le préfixe
`chauffassistant/zigbee`. Le broker intégré utilise MQTT sans TLS, à réserver
au réseau local de confiance. Pour utiliser MQTT sur TLS, utilisez la
publication vers un broker externe configuré à cet effet.
