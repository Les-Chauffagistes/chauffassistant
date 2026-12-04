# Coordinateurs Zigbee USB — détection et paramètres

ChauffAssistant pilote désormais le dongle directement, sans Mosquitto, sans Zigbee2MQTT et sans Docker obligatoire. Le backend Go supervise un module Node utilisant `zigbee-herdsman` et `zigbee-herdsman-converters`. Le dialogue est local par entrée/sortie standard JSON ; aucun serveur ni broker supplémentaire n’est exposé.

## Instance dev actuelle

Les dépendances Node sont installées, le backend est configuré pour lancer le module et la page **Capteurs** utilise ce coordinateur intégré. Le dongle détecté est :

```text
/dev/serial/by-id/usb-Itead_Sonoff_Zigbee_3.0_USB_Dongle_Plus_V2_66b955f4dcc2ef11b9a0edb08048b910-if00-port0
```

Le port correspond à `/dev/ttyUSB0`. Le dongle est désormais accessible au compte du backend et le coordinateur fonctionne. Si l’accès est de nouveau refusé après un rebranchement, donner immédiatement accès à cet exemplaire :

```sh
sudo chown adm-six:dialout /dev/ttyUSB0
```

Le backend réessaie automatiquement toutes les 15 secondes. Cette permission temporaire est perdue au rebranchement. Pour un accès durable :

```sh
sudo usermod -aG dialout adm-six
```

Il faut ensuite rouvrir la session utilisateur ou redémarrer la machine pour que le gestionnaire systemd utilisateur ait les nouveaux groupes. Une règle udev ciblée sur le dongle peut aussi donner un accès durable. Il n’est pas nécessaire d’installer Docker ou de donner le mot de passe système au backend.

Les erreurs d’accès USB, de dongle absent ou de firmware sont affichées sur la page Capteurs. Le firmware réel a été lu : EmberZNet 7.4.4 [GA], EZSP 13. Aucun firmware n’a été flashé par cette intégration.

## Firmware

La configuration utilise `adapter: ember`, 115200 bauds, sans RTS/CTS matériel. Le ZBDongle-E est basé sur EFR32MG21 ; il doit porter un firmware coordinateur compatible avec la version du driver Ember, pas un firmware routeur ou multiprotocole.

La puissance d’émission initiale du pilote Ember est réglée à **20 dBm** pour conserver le comportement du ZBDongle-E existant ; elle peut être modifiée dans les paramètres ou laissée au firmware. Une lecture directe des paramètres Ember confirme la puissance effective dans la notice de la page Capteurs ; une confirmation indisponible est signalée sans bloquer le réseau.

Un ancien firmware EZSP peut nécessiter une mise à jour coordinateur. Vérifier le message exact du module avant d’envisager un flash ; aucune remise à zéro ni option forçant une configuration incohérente n’est activée dans ChauffAssistant.

Sources : [bibliothèque herdsman](https://github.com/Koenkk/zigbee-herdsman), [convertisseurs](https://github.com/Koenkk/zigbee-herdsman-converters), [compatibilité Ember/ZBDongle-E](https://www.zigbee2mqtt.io/guide/adapters/emberznet.html).

## Ajouter une sonde

1. Attendre l’état **Coordinateur online / USB connecté** dans [ChauffAssistant](http://192.168.1.43:5173), page **Capteurs**.
2. Cliquer **Ajouter un capteur · ouvrir 60 s**. Le backend attend la confirmation du module ; une commande sans confirmation n’est pas déclarée réussie.
3. Mettre la sonde en mode association suivant sa notice (bouton d’appairage jusqu’au clignotement). Une sonde appartenant à un autre réseau doit être réinitialisée suivant la procédure de son fabricant.
4. Laisser la sonde près du dongle pendant l’identification, puis attendre sa première mesure. Une sonde sur pile peut devoir être réveillée pour terminer la configuration des rapports.
5. Renommer la sonde directement sur sa carte dans ChauffAssistant. Son identifiant IEEE et son nom restent sauvegardés.
6. Fermer l’appairage, ou laisser la fenêtre expirer.

Les capteurs exposant la température et reconnus par les convertisseurs sont affichés. Le dongle est un coordinateur, pas une sonde. L’humidité, la batterie et le signal sont affichés si présents. L’inventaire et les mesures sont transmis en direct par SSE sans polling continu.

Le module configure les rapports des appareils supportés via leurs définitions de convertisseur. Les périphériques sur pile peuvent nécessiter plusieurs réveils. L’affectation des sondes aux pièces est disponible dans les paramètres ; un moteur de thermostat reste à développer ; le contrôle AUTO des mineurs n’est pas réactivé.

## Persistance et supervision

Par défaut, les données sont dans `~/.config/chauffassistant/zigbee` :

- `network.json` : PAN, canal, clé réseau aléatoire et identité du réseau (0600).
- `database.db` et sa sauvegarde : appareils herdsman.
- `coordinator-backup.json` : sauvegarde du coordinateur selon les capacités de la bibliothèque.
- `names.json` : noms choisis dans l’interface (0600).

Le répertoire est créé en mode 0700. Sauvegarder cet ensemble pour conserver le réseau. Ne pas supprimer les données pour résoudre un problème de démarrage. Les anciennes configurations `.zigbee-runtime`/`.zigbee.env` du prototype MQTT ne sont ni migrées ni supprimées automatiquement. Ne pas faire fonctionner deux programmes simultanément sur le même dongle.

Le processus Node est démarré par Go, relancé après une déconnexion/erreur et arrêté avec le backend. L’IPC accepte l’ouverture/fermeture d’appairage et le renommage d’une sonde connue. Les réglages du coordinateur sont validés et sauvegardés par Go, puis appliqués lors d’une reconnexion du module. Il ne fournit aucune commande arbitraire, reset ou flash via HTTP.

Le périmètre de péremption reste configurable via `SENSOR_STALE_AFTER` (15 minutes par défaut). Un rapport de batterie ne rafraîchit pas l’âge de la température. Une déconnexion USB rend les capteurs hors ligne ; les données déjà reçues restent consultables.

## Configuration

Variables du backend :

| Variable | Rôle |
|---|---|
| `ZIGBEE_SERIAL_PORT` | Chemin stable du dongle ; sélection manuelle initiale si fourni ; sinon détection d’un unique dongle reconnu |
| `ZIGBEE_NODE` | Exécutable Node |
| `ZIGBEE_SCRIPT` | Module `zigbee/bridge.mjs` |
| `ZIGBEE_DATA_DIR` | Données persistantes du réseau |
| `ZIGBEE_CHANNEL` | Canal pour la création initiale seulement ; défaut 20 |
| `ZIGBEE_BAUDRATE` | Débit série ; défaut 115200 |
| `SENSOR_STALE_AFTER` | Péremption d’une publication de température |

Pour un autre déploiement natif, installer les dépendances avec `npm ci` dans `zigbee/`, puis lancer le backend avec Node accessible et les droits série appropriés. Le backend dev actuel utilise un drop-in systemd configuré avec les chemins locaux de Node, du module et du dongle.

## API et validation

- `GET /api/v1/sensors`
- `GET /api/v1/zigbee/status` : connected, state, firmware, error, transport=usb.
- `POST /api/v1/zigbee/permit-join` : `{"seconds":60}` ou `{"seconds":0}`.
- `PUT /api/v1/sensors/{id}/name` : `{"name":"Salon"}`.
- `GET /api/v1/sensors/events` : SSE.

Tests Go : métriques, fraîcheur, réponses corrélées, trames fractionnées, cycle de vie et arrêt du module avec le backend. Tests Node : identité réseau persistante, commandes autorisées, conversion et filtrage des mesures. Build Vue validé. Les bibliothèques réelles sont installées et leurs API inspectées. Le démarrage réel du coordinateur a été validé : firmware EmberZNet 7.4.4, accès USB et fenêtre d’appairage ouverte deux secondes puis fermée immédiatement. La réception des mesures et le renommage d’une sonde physique restent à valider lorsqu’une sonde sera associée ; aucun firmware n’a été flashé.

## Reconnexion et dernières mesures

Les capteurs déjà connus peuvent rejoindre à nouveau le réseau même lorsque la fenêtre d’appairage est fermée. Cette fenêtre ne contrôle que l’admission de nouveaux appareils. Les adresses connues et les dernières mesures sont sauvegardées dans `sensor-state.json` (0600), avec l’horodatage original de la température. Au premier démarrage sans ce fichier, les attributs standards présents dans le cache herdsman peuvent être affichés, mais restent périmés faute d’horodatage de température fiable.

Pour les SONOFF SNZB-02D, la configuration demande des rapports de température et d’humidité toutes les cinq minutes au maximum (minimum dix secondes, changement de température 0,2 °C). Cela évite le décalage entre le rapport par défaut à une heure et la péremption de l’application à quinze minutes. La configuration incomplète est retentée lorsqu’un message du capteur arrive ; un bref appui sur son bouton peut le réveiller.

Un ancien rejet de reconnexion a pu retirer un capteur du réseau : ouvrir alors une fenêtre d’appairage et associer à nouveau cet appareil. Ne pas effacer l’identité du réseau ni les sauvegardes pour cette réparation.

## Détection et réglages dans l’interface

**Réglages → Capteurs → Coordinateur Zigbee** propose la détection passive des noms stables `/dev/serial/by-id`, sans ouvrir les ports pour sonder du matériel inconnu. Profils reconnus : Sonoff ZBDongle-E/V2 (Ember), ZBDongle-P (zStack), SkyConnect/Connect ZBT-1 (Ember avec RTS/CTS), ZBT-2 (Ember, 460800 bauds, RTS/CTS), ConBee II/III (deCONZ, respectivement 38400/115200 bauds), SMLIGHT SLZB-06/06M/07/07mg24/07p7 en USB. Les noms génériques de convertisseurs USB-série ne suffisent pas à identifier un coordinateur. Plusieurs dongles reconnus imposent une sélection manuelle. La détection d’un modèle ne garantit pas que son firmware soit un firmware coordinateur compatible.

En mode manuel : port USB, pilote, débit et RTS/CTS. Selon le pilote : puissance radio demandée pour Ember/zStack et désactivation LED pour zStack si le firmware la prend en charge. La puissance effective est relue pour Ember ; une absence de confirmation est affichée explicitement. Le canal 11–26 n’est modifiable qu’avant la création du réseau. Une modification de canal d’un réseau existant est refusée côté API pour éviter une migration implicite.

`GET /api/v1/zigbee/coordinator` retourne la configuration, la dernière tentative de connexion, les candidats et l’état du réseau. `PUT /api/v1/zigbee/coordinator` sauvegarde les réglages dans `coordinator.json` (0600) et relance uniquement le module Zigbee. Le backend reste disponible, les mesures deviennent momentanément hors ligne et la connexion réelle est confirmée par le statut/les notices, pas par la seule sauvegarde HTTP. Le choix enregistré dans l’interface prévaut sur les variables d’environnement. Les nouveaux environnements peuvent aussi préciser `ZIGBEE_ADAPTER` et `ZIGBEE_RTSCTS`.

L’identité du réseau, les clés et les sauvegardes ne sont jamais effacées par cet écran. Changer de famille de dongle n’effectue pas une migration automatique du réseau : les incompatibilités sont remontées par herdsman. Le support ajouté est USB ; la découverte des passerelles réseau, les flashs et les réinitialisations ne font pas partie de cet écran.

Références des profils et capacités : code de `zigbee-herdsman` 11.0.2 installé (`adapterDiscovery`, `TransportOptions`, drivers Ember/zStack/deCONZ), [Ember](https://www.zigbee2mqtt.io/guide/adapters/emberznet.html), [zStack](https://www.zigbee2mqtt.io/guide/adapters/zstack.html), [deCONZ](https://www.zigbee2mqtt.io/guide/adapters/deconz.html). Les autres profils sont vérifiés par tests de reconnaissance et configuration, pas sur chacun des dongles physiques.

La configuration SNZB-02D n’est marquée confirmée qu’après relecture Zigbee des intervalles et seuils de température et d’humidité (`readReportingConfig`). Le cache local des paramètres demandés ne prouve pas leur application dans le capteur. Une ancienne configuration non vérifiée est retentée au démarrage et à la réception de messages ; la notice précise le capteur concerné et les valeurs refusées ou non confirmées. Même une relecture correcte ne prouve pas la cadence réelle des rapports : vérifier les horodatages reçus.

### Prise SONOFF S60ZBTPF

Dans **Paramètres → Capteurs**, ouvrir l’appairage 60 secondes, puis maintenir le
bouton de la prise pendant 5 secondes jusqu’au clignotement bleu lent. La prise
rejoint directement le coordinateur USB existant. Elle apparaît comme capteur
électrique : puissance (W), énergie cumulée (kWh), tension (V) et courant (A).
Elle ne mesure pas la température et ne remplace donc pas le capteur du thermostat.
Les mesures restaurées conservent leur date ; un rapport de signal seul ne les
rend pas fraîches. La puissance apparaît également dans la vue maison, avec un total des prises
séparé de celui des mineurs pour éviter un double comptage. Les boutons ON/OFF
sont disponibles dans les réglages et dans la vue maison. Chaque commande
est confirmée par une lecture de l’état du relais ; un échec reste affiché
comme une erreur et ne modifie pas l’état présenté par anticipation.

La S60ZBTPF sert aussi de répéteur Zigbee une fois appairée et alimentée sur le
secteur. Aucun mode spécial à activer. La placer à portée du coordinateur et des
capteurs ; le réseau choisit ses routes automatiquement.

### Découverte des mineurs après démarrage

Le backend lance une découverte au démarrage. Si le réseau n’a pas encore
obtenu d’adresse IP, si le scan échoue ou ne trouve aucun mineur, il réessaie
après 30 secondes, jusqu’à trouver un appareil ou à l’arrêt du backend.
La découverte et la reconnexion n’envoient aucune commande de reprise du minage.

> Migration Python / React : les validations matérielles décrites ci-dessus concernent la version historique. Les nouveaux adaptateurs Python sont vérifiés sur des équipements simulés ; ces validations matérielles doivent être rejouées avant une mise en service.
