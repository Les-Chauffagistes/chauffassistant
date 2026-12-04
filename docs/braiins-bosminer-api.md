# État actuel

Depuis le 7 octobre 2026, le blocage AUTO de la plateforme est retiré : la ventilation manuelle est acceptée, les identifiants sont sauvegardés chiffrés et root sans mot de passe est testé automatiquement. Voir [la documentation actuelle](connections-and-preferences.md). Les sections de validation ci-dessous conservent l’historique du développement.

# Braiins OS — détection BOSminer

Sources officielles consultées le 6 octobre 2026 :

- [API BOSminer historique](https://academy.braiins.com/braiins-os/papi-bosminer)
- [Présentation de la Public API](https://academy.braiins.com/braiins-os/papi-about)
- [API REST récente](https://developer.braiins-os.com/latest/openapi.html)

## Intégration actuelle

Le driver `braiins-bosminer` identifie Braiins via la réponse `version`, puis lit le modèle dans `devdetails`. Il utilise des commandes JSON sur TCP 4028. Chaque réponse est décodée comme un objet JSON complet, sans attendre la fermeture de la connexion ni confondre le suffixe NUL avec du JSON.

La découverte enregistre automatiquement l’appareil dans ChauffAssistant en mode MANUAL, sans modifier le firmware, les pools, les ventilateurs ou la cible de puissance. L’identité utilise l’IP en attendant un identifiant matériel vérifié : une IP stable est recommandée pour éviter un doublon après un changement DHCP.

| Lecture | Source | Normalisation |
|---|---|---|
| Hashrate | `summary`, `MHS av` | TH/s = MH/s / 1 000 000 |
| Température | `temps`, `Chip` ou `Board` | Maximum des températures disponibles ; capteur invalide exclu |
| Ventilation | `fans`, `Speed` | Maximum du pourcentage fourni |
| Consommation estimée | `tunerstatus`, `ApproximateMinerPowerConsumption` | Watts, marqués comme estimation du firmware |
| Cible de puissance | `tunerstatus`, `PowerLimit` | Watts, lecture seulement |
| Tuner | `TunerChainStatus` | unknown / tuning / stable / error |

Une métrique facultative indisponible n’est pas remplacée par une donnée de démonstration. La consommation et la température ont un indicateur de disponibilité explicite. Les mocks servent uniquement aux tests et ne sont plus enregistrés par le serveur.

## Contrôles selon firmware

Le contrat BOSminer documenté ne fournit pas de commande Power Target ni de commande de ventilation fixe. Ce driver n’implémente donc pas les interfaces correspondantes et l’UI ne montre pas ces contrôles. Il n’invente pas non plus des limites de puissance S9/S19.

La Public API gRPC et les versions récentes avec REST sont des contrats différents. Un futur adapter doit vérifier le firmware, les méthodes réellement disponibles, les limites et l’authentification avant d’exposer les commandes. L’API REST récente documente le Power Target ; sa présence sur un ancien S9 ne peut pas être supposée.

Aucune modification SSH de `bosminer.toml`, aucun réglage par hashboard et aucune désactivation de sécurité ne sont effectués par la découverte.

## Configuration locale

Par défaut le serveur recherche sur ses interfaces privées IPv4. Si le S9 est sur un autre sous-réseau privé joignable, définir `DISCOVERY_CIDR` avec le CIDR correspondant (/22 à /30). En Docker, définir explicitement le sous-réseau du LAN.

Lancer **Rechercher les mineurs** dans l’interface, ou `POST /api/v1/devices/discover`. Les appareils sont actuellement conservés en mémoire et recherchés de nouveau au démarrage. La connexion réelle au S9 doit encore être validée une fois son IP accessible.

## Validation BOSer sur le réseau local

L’appareil à `192.168.1.87` répond avec `BOSer boser-openwrt 0.1.0-26ba61b9`. Son interface web annonce Braiins OS (build du 27 septembre 2022). Le détecteur accepte désormais BOSminer et BOSer. Si `devdetails` est indisponible, il vérifie `config.OS=Braiins OS` et enregistre un modèle explicitement indisponible, sans déduire S9 des trois hashboards. Une découverte ultérieure complète le modèle dès que `devdetails` le fournit.

Lors de la validation, `temps` renvoyait `Not ready`, le hashrate était nul, les ventilateurs déclarés à 0 et les tuners indiquaient `Tuner not running`. La cible lue était de 378 W. Le statut reste `unknown` pour le tuner et `not_ready` pour le fonctionnement ; il n’est pas déclaré stable. Aucun réglage n’a été changé. Le Nano 3S avait été éteint par l’utilisateur.

## Contrôles GraphQL pour le S9 22.08.1

Le firmware réel a été identifié via ses requêtes GraphQL publiques : `Antminer S9`, `2022-09-27-0-26ba61b9-22.08.1-plus`. Son schéma GraphQL et le code public de sa propre interface confirment `updateAutotuning`, `updateTempAndFans`, `start` et `stop`. Cet adapter prend en charge les contrats vérifiés 22.08.1-plus et 26.08-plus ; les autres versions restent en lecture seule tant que leur contrat n’est pas vérifié. Le contrat 26.08 du S19j Pro utilise une requête de refroidissement sans les anciens champs d’immersion.

La carte propose **Connecter les contrôles** avec les identifiants de l’interface Braiins. Le backend utilise `auth.login` et un cookie jar dédié au mineur ; le mot de passe n’est ni journalisé ni stocké. La session reste en mémoire et doit être rétablie après un redémarrage ou une expiration. Une redécouverte du même appareil conserve sa session et l’intervalle de changement.

- `PUT /api/v1/devices/{id}/credentials` : `{"username":"…","password":"…"}`.
- `PUT /api/v1/devices/{id}/power-target` : `{"watts":…}`. Les bornes proviennent de `metadata.autotuning.powerTarget.min/max`, jamais d’une valeur S9/S19 codée en dur. Mutation limitée à `mode=POWER_TARGET` et `powerTarget` ; `apply=true` peut redémarrer le moteur de minage.
- `PUT /api/v1/devices/{id}/mining` : `{"mode":"start"}` ou `{"mode":"stop"}`.
- `PUT /api/v1/devices/{id}/fan` : `{"mode":"auto"}`. Enregistre uniquement `tempControl.mode=AUTO` avec `apply=false` : aucun lancement. Les seuils thermiques, la vitesse et le nombre minimum de ventilateurs restent inchangés. Si l’état courant reste manuel, appliquer le mode via l’interface du firmware avant de démarrer dans ChauffAssistant.

**Verrouillage de lancement et de changement de puissance :** lecture fraîche de la configuration et de `tempctrl`, mode AUTO dans la configuration et Automatic dans l’API courante, immersion explicitement désactivée et nombre minimum de ventilateurs positif. Manuel, désactivé, immersion, configuration absente ou API inaccessible refusent la commande avant la mutation. Le lancement exige en plus le tuner activé en mode POWER_TARGET. L’arrêt reste autorisé même en mode de contrôle AUTO. Intervalle minimum entre modifications effectives de puissance : 60 secondes ; renvoyer une cible déjà active ne produit aucune mutation.

Le verrouillage couvre les commandes de ChauffAssistant ; les actions faites directement dans le firmware sont sous sa responsabilité. Aucun réglage de hashboard ni seuil de sécurité n’est exposé. La présence physique et le contrôle critique des ventilateurs restent vérifiés par le firmware.

Validation : lectures réelles et inspection du schéma ; tests des commandes sur serveurs locaux simulés, y compris le refus en modes manuel/immersion/inconnu et en cas d’échec de lecture. Le mode réel lu par `tempctrl` était Manual. Aucune mutation réelle de lancement, cible ou ventilation n’a été effectuée lors du développement ; l’utilisateur doit connecter sa session dans l’interface pour piloter.

Les modes GraphQL `null` sont résolus uniquement via les valeurs par défaut déclarées par les métadonnées du firmware. Cela permet d’afficher AUTO et POWER_TARGET correctement sur ce S9 sans affaiblir la vérification courante. Voir [le diagnostic de ventilation](diagnostic-s9-ventilation.md).

### Pause du minage sur 26.08

Le 22 octobre 2026, le code public servi par le S19j Pro a confirmé que « Pause Mining » et « Resume Mining » utilisent gRPC-Web binaire : POST d’une trame protobuf Empty (cinq octets nuls) vers `/braiins.boser.web.ActionsService/PauseMining` et `/braiins.boser.web.ActionsService/ResumeMining`, avec `Content-Type: application/grpc-web+proto` et `X-Grpc-Web: 1` et la session authentifiée. Ces appels remplacent les mutations GraphQL start/stop pour le contrôle du minage sur ce contrat. Les protections de refroidissement restent vérifiées avant la reprise. La confirmation requiert un message Empty et `grpc-status: 0` dans la réponse gRPC-Web. Une erreur RPC est remontée, sans repli vers un arrêt du processus BOSminer.
