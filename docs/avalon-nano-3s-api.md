# Avalon Nano 3S — API et découverte

Sources consultées le 6 octobre 2026 :

- [Documentation officielle du Nano 3S](https://www.canaan.io/resource/api/avalon-nano-3s)
- [Connexion à l’API Avalon](https://www.canaan.io/resource/api/getting-started)
- [Code officiel du service réseau](https://github.com/Canaan-Creative/Avalon_Nano3s)
- [Décodage des statistiques et de la puissance](https://github.com/Canaan-Creative/Avalon_Nano3s/blob/master/cg_miner/cgminer/driver-avalon.c)

## Transport

TCP sur le port 4028, commandes texte sans saut de ligne. Une connexion par commande, réponses texte avec sections séparées par `|`, champs par virgules et métriques embarquées sous la forme `Nom[valeur]`. Ce n’est pas une API REST. Les exemples Canaan sont indicatifs et doivent être vérifiés selon le firmware.

| Fonction | Commande |
|---|---|
| Identification | `version` |
| Hashrate | `summary` |
| Température, ventilateur, puissance et mode | `estats` |
| Mode faible | `ascset\|0,workmode,set,0` |
| Mode moyen | `ascset\|0,workmode,set,1` |
| Mode fort | `ascset\|0,workmode,set,2` |
| Redémarrage | `ascset\|0,reboot,0` |

Les commandes de lecture et de changement de mode ci-dessus ne comportent pas de mot de passe dans la documentation fabricant. La configuration des pools utilise des identifiants ; elle n’est pas implémentée ici. La ventilation manuelle n’est pas exposée faute de contrat vérifié pour ce firmware. Aucun contrôle de fréquences ou de tensions ASIC.

## Normalisation

- Identité : `MODEL=Nano3s`, version `LVERSION`, identifiant stable `DNA` (adresse IP en secours).
- Hashrate : `MHS av` divisé par 1 000 000 pour obtenir des TH/s, moyenne depuis le démarrage.
- Température ASIC : `TAvg`, pas une mesure ambiante.
- Ventilateur : `FanR` en pourcentage.
- Puissance : septième valeur de `PS` (`power_info[6]`, affectée à `wallpower` dans le code Canaan). Si absente ou invalide, `power_available=false`, sans inventer une mesure de 0 W.
- Mode : `WORKMODE` 0/1/2 normalisé en `low`/`medium`/`high`.
- Niveaux thermiques estimés : non calibrés, valeur absente (0 dans le modèle actuel). Le moteur futur ne doit pas prendre ces valeurs comme une puissance mesurée ni allouer cet équipement avant calibration.

## Découverte dans ChauffAssistant

Cliquer **Rechercher les Avalon Nano 3S**. `POST /api/v1/devices/discover` sonde uniquement le port 4028 et envoie `version`, puis enregistre les Nano 3S identifiés. La recherche se fait également au démarrage. Elle ne modifie pas les réglages.

Le service détecte ses interfaces IPv4 privées. `DISCOVERY_CIDR=192.168.1.0/24` permet de fixer le sous-réseau : /22 à /30, au maximum 1024 adresses, 24 workers, délai global de 20 secondes, communications bornées et annulables. Une seule recherche à la fois. Les équipements sont dédupliqués par identité, sans réinitialiser AUTO/MANUAL.

En Docker bridge, renseigner `DISCOVERY_CIDR` avec le sous-réseau du LAN : l’interface du conteneur ne représente pas celui des mineurs.

Les commandes manuelles passent par le service :

```http
PUT /api/v1/devices/{id}/heat-mode
Content-Type: application/json

{"mode":"medium"}
```

Le redémarrage est disponible via `PUT /api/v1/devices/{id}/reboot` avec `{}`. Ces commandes modifient réellement l’appareil et nécessitent le mode MANUAL. Aucun redémarrage ni changement de mode n’a été envoyé au mineur lors de la validation.

## Validation sur le LAN

Appareil détecté : `192.168.1.199`, Nano3s, firmware `25021401_56abae7`. `version`, `summary` et `estats` ont été lus. Les écritures de mode et le redémarrage sont implémentés d’après la documentation, mais non testés sur le matériel. Les appareils et leur mode de contrôle restent en mémoire ; une nouvelle découverte est lancée après chaque redémarrage du backend.
