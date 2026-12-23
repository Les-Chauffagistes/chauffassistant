# AxeOS et découverte des mineurs

## Appareils pris en charge

Le pilote `axeos` utilise l’API HTTP d’ESP-Miner/AxeOS. Les lectures ont été vérifiées le 17 novembre 2026 sur le Bitaxe BM1370, carte 601, firmware v2.15.4 de l’installation locale.

- Mesures : hashrate converti de GH/s en TH/s, puissance en watts, température, ventilation et état de minage.
- Commandes manuelles : pause/reprise lorsque le firmware expose `miningPaused`, ventilation automatique et redémarrage via l’API. L’interface propose pause/reprise et ventilation automatique.
- La reprise est refusée si le firmware signale un défaut ou si le ventilateur ne tourne pas.
- Pas de changement de tension/fréquence, de cible de puissance en watts ni de gestion de pools pour ce pilote. Il n’est pas présenté comme un mineur pilotable en puissance par le thermostat.
- Les vérifications sur l’appareil réel sont des lectures. Les commandes sont testées sur un serveur HTTP simulé, sans interrompre le mineur de l’utilisateur.

Contrat officiel : [ESP-Miner v2.15.4 — OpenAPI](https://github.com/bitaxeorg/ESP-Miner/blob/v2.15.4/main/http_server/openapi.yaml).

## Braiins 26.10-plus et 26.11.1-plus

Le S19j Pro sous `2026-12-07-0-15edd583-26.11.1-plus` utilise le pilote moderne. La lecture de l’identité et de la configuration GraphQL a été vérifiée sur ce modèle. Le pilotage nécessite une authentification.

Le S19j Pro avec firmware `2026-10-19-0-46be68fe-26.10-plus` est reconnu comme firmware moderne, comme 26.08-plus. Identité GraphQL, configuration, authentification et lecture SSH ont été vérifiées sur l’appareil local. Les commandes de modification restent couvertes par les tests ; aucune puissance, ventilation ou configuration du mineur n’a été changée pendant la validation. Les limites de puissance viennent des métadonnées du firmware ; elles ne sont pas remplacées par des valeurs forcées. Les firmwares inconnus restent en lecture seule.

## Windows, VPN et réseaux routés

La découverte automatique se base sur les adresses des interfaces de la machine serveur. Un PC en `10.0.8.2` peut joindre des mineurs en `192.168.1.x` sans que le scan automatique sache quel réseau distant chercher.

Dans **Réglages → Mineurs → Rechercher par adresse IP ou réseau**, saisir une IP (`192.168.1.88`) ou un réseau (`192.168.1.0/24`). Les adresses ajoutées individuellement et le réseau choisi sont mémorisés pour les recherches suivantes, y compris après redémarrage. Les réseaux demandés sont limités aux IPv4 privées /22 à /30 et 1 024 hôtes au maximum par plage.

Le port TCP 4028 doit être joignable depuis le PC pour Avalon/Braiins ; AxeOS utilise le port HTTP 80. Exemple PowerShell :

```powershell
Test-NetConnection 192.168.1.88 -Port 4028
Test-NetConnection 192.168.1.198 -Port 4028
Test-NetConnection 192.168.1.190 -Port 80
```

Un port joignable ne garantit pas que le firmware autorise les commandes API depuis cette adresse. Si la recherche ciblée échoue, vérifier aussi la réponse de l’API et sa liste d’adresses autorisées. La recherche s’exécute en arrière-plan. L’interface suit également celle lancée au démarrage : progression, adresses vérifiées, réseau analysé et mineurs trouvés sont affichés, et les fiches apparaissent progressivement. Un second lancement rejoint le scan en cours au lieu de renvoyer « Découverte déjà en cours ».

Le scan parcourt toutes les adresses prévues avec 24 sondes simultanées et un délai maximal de 10 secondes par adresse. Il ne coupe plus arbitrairement le réseau après 45 secondes. Les IP trouvées sont mémorisées et réessayées en priorité au démarrage suivant.

`GET /api/v1/devices/discovery` fournit l’état du scan ; `POST` sur la même route lance une recherche ou rejoint celle existante et renvoie immédiatement son état. L’ancienne route `/api/v1/devices/discover` reste disponible pour les clients attendant une réponse complète.
