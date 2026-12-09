# Modes Tuner et Preset

## Utilisation

La carte du mineur propose **Tuner · puissance cible** et **Preset · configuration enregistrée**. Le contrôle AUTO de ChauffAssistant est retiré. La ventilation manuelle du firmware est acceptée ; il n’est plus nécessaire de confirmer un mode automatique via `tempctrl` avant une commande.

Le backend essaie automatiquement `root` avec un mot de passe vide si aucun identifiant sauvegardé ne fonctionne. Le formulaire apparaît si la connexion échoue. Les identifiants validés et les noms des machines sont conservés chiffrés localement et restaurés au redémarrage. Voir [les connexions et préférences](connections-and-preferences.md).

## Ajouter un preset

Dans la vue Preset, saisir un nom puis choisir :

- **Configuration actuelle du mineur** : snapshot complet de `/etc/bosminer.toml`.
- **Importer une configuration TOML** : fichier ou texte, maximum 128 Ko. Le TOML et le modèle sont vérifiés avant stockage.

L’ajout ne modifie pas la configuration active et ne lance pas le mineur. Un fichier existant n’est jamais écrasé. Les configurations, y compris les identifiants des pools, restent sur le mineur ; seule leur description et leur validation sont retournées par l’API.

Les noms acceptent lettres minuscules, chiffres, tirets et underscores, maximum 40 caractères. Le préfixe `chauff-` est réservé aux sauvegardes internes. La plateforme ne propose pas de commande shell, de chemin ou de script arbitraire.

Un preset peut être stocké mais refusé à l’application. La liste affiche alors le motif. Les fichiers manuels doivent définir une vitesse de ventilation valide, explicitement ou via les valeurs par défaut du firmware.

## Appliquer un preset

La sélection rappelle une configuration entière, comme les scripts existants low/high/shutdown observés sur le premier S9 : copie d’un fichier `/etc/bosminer.toml.*` vers `/etc/bosminer.toml`, puis redémarrage BOSminer.

Avant le remplacement, le driver vérifie le modèle, la configuration de refroidissement et les seuils. Il accepte les modes AUTO et MANUAL du firmware, mais refuse les configurations supprimant la surveillance des ventilateurs (`min_fans=0`), activant l’immersion ou relâchant les protections thermiques actives. Les champs omis sont résolus à partir des métadonnées du firmware, sans inventer les seuils d’un autre modèle.

Application :

1. Vérification des checksums du preset et de la configuration active pour détecter une modification concurrente.
2. Sauvegarde dans `bosminer.toml.chauff-backup`.
3. Si le tuner est actif, sauvegarde de sa configuration dans `bosminer.toml.chauff-tuner-restore`.
4. Copie vers un fichier temporaire, permission 0600, puis remplacement atomique du fichier principal.
5. Redémarrage BOSminer. Si cette commande échoue immédiatement, restauration de la sauvegarde et arrêt du moteur. Un retour positif ne garantit pas la stabilité du minage : consulter les métriques ensuite.

Les changements de puissance ou de preset respectent un intervalle minimum de 60 secondes. Le mode courant affiché reflète l’activation du tuner. L’identifiant du dernier preset appliqué est conservé dans la session et peut être perdu au redémarrage de la plateforme.

## Retour au tuner

Le bouton de retour restaure la dernière configuration tuner sauvegardée lors d’une application de preset. En l’absence de sauvegarde ou si ses validations échouent, le retour est refusé. Le driver ne reconstruit pas des fréquences/tensions ni ne réactive des hashboards au hasard.

Dans un preset avec le tuner désactivé, le champ `power_target` n’est pas une mesure de consommation. Les niveaux low/high doivent être calibrés avant toute allocation thermique automatique future. Si un preset contient un tuner activé, son application reste un rappel de configuration et le mode courant affiché est Tuner.

## SSH et stockage

La connexion utilise les identifiants de la carte du mineur. La première clé SSH d’un hôte du LAN privé est mémorisée ; une clé modifiée pour un hôte connu est refusée. `SSH_KNOWN_HOSTS` configure le fichier de confiance. Les sessions SSH sont fermées à l’arrêt du backend.

Les noms et identifiants sont enregistrés avec AES-256-GCM, fichiers et clé locale en mode 0600. En Docker, les données et les clés SSH restent dans le volume `backend_state`. Le mot de passe n’est jamais retourné par l’API.

## API

| Route | Corps et effet |
|---|---|
| `GET /api/v1/devices/{id}/presets` | Métadonnées et validations |
| `POST /api/v1/devices/{id}/presets` | `{"id":"salon"}` : snapshot |
| Même POST | `{"id":"salon","configuration":"…TOML…"}` : import |
| `PUT /api/v1/devices/{id}/preset` | `{"id":"low"}` : application |
| `PUT /api/v1/devices/{id}/performance-mode` | `{"mode":"tuner"}` : restauration tuner |
| `PUT /api/v1/devices/{id}/name` | `{"name":"S9 Salon"}` : nom persistant |

Les interfaces optionnelles `PresetController` et `PresetImporter` restent indépendantes du protocole. Les handlers passent par le service générique ; seul le driver Braiins connaît SSH, TOML et les chemins des fichiers.

## Validation

Tests Go et build Vue réussis : sauvegarde chiffrée, reconnexion, noms persistants, ventilation manuelle, protection des seuils, injection de chemins, import sans écrasement et remplacement/sauvegarde sur fichiers temporaires. Connexion root sans mot de passe, reconnexion après redémarrage et lecture des presets validées sur le S9 à `192.168.1.90`. Aucun preset ni commande de lancement appliqué sur ce mineur pendant les tests.

## Éditeur de presets types

La vue Preset propose **Créer un preset type** et **Modifier le preset sélectionné**. Pour le S9 :

| Modèle | Cartes | Fréquence/tension | Ventilation |
|---|---|---|---|
| Low | Dernière carte disponible (8 sur le S9 observé) | 100 MHz / 7,95 V | 50 % |
| High | Toutes les cartes disponibles | 150 MHz / 8 V | 80 % |
| Shutdown | Aucune carte activée | 100 MHz / 7,95 V | 50 % |
| Tuner | Toutes les cartes | Pilotées par le tuner, cible initiale 500 W | 50 % |

Ces modèles reprennent les valeurs de fonctionnement observées dans l’autre S9, avec conservation des protections de la machine cible. Ils ne garantissent ni la consommation ni la stabilité sur un autre appareil. Les champs restent ajustables : cartes, fréquence/tension globales, vitesse manuelle, activation du tuner et cible de puissance.

Les bornes électriques et les noms des cartes proviennent de `metadata.hashChain` du firmware. Sur le S9 actuel : cartes 6/7/8, fréquence 100–1200 MHz, tension 7,95–9,43 V. Ces limites ne constituent pas une recommandation de fonctionnement et ne sont pas codées dans le backend.

Un nouveau profil est construit sur la configuration actuelle, en conservant les pools et les autres paramètres. Une modification part du fichier sélectionné et conserve ses pools. Les protections de présence des ventilateurs et les seuils thermiques ne sont pas relâchés ; un seuil déjà plus strict dans le preset est conservé. Les anciens overrides de fréquence/tension par carte sont retirés pour appliquer le réglage global ou laisser la main au tuner.

L’enregistrement vérifie la révision SHA-256 du preset. La création ou la modification d’un preset inutilisé est enregistrée pour une utilisation ultérieure. Si le preset modifié est celui d’un mineur en fonctionnement, ChauffAssistant réapplique la configuration et redémarre BOSminer, en respectant le délai de 60 secondes entre changements. Ces opérations sont accessibles pendant le pilotage par thermostat. L’application manuelle d’un autre preset reste réservée au contrôle manuel.

API : `GET /api/v1/devices/{id}/preset-editor` lit les paramètres actuels ; ajouter `?preset=low` pour charger un fichier existant. `PUT /api/v1/devices/{id}/preset-editor` enregistre les paramètres structurés. Une révision vide crée un nouveau preset sans écraser ; une révision chargée permet de modifier le preset correspondant. Les données retournées n’incluent pas les identifiants des pools.

Validation : tests de création/modification sur fichiers temporaires, conservation des pools et protections, limites du firmware, hashboards valides, révision concurrente et absence d’application automatique. Lecture réelle de l’éditeur et de ses limites validée sur le S9 à 192.168.1.90 ; aucun fichier créé/modifié sur ce mineur durant la validation.

## S19j Pro — Braiins OS+ 26.08

Le contrat GraphQL du firmware 26.08 est pris en charge, avec authentification et accès SSH aux presets comme sur le S9. Cette version n’expose plus les champs `immersionModeEnabled` de l’ancien contrat ; le driver utilise sa requête de refroidissement dédiée. Les autres versions non vérifiées restent en lecture seule.

L’éditeur part de la configuration du S19 et lit ses propres limites dans le firmware. Sur le S19j Pro à `192.168.1.110` : cartes 1/2/3, fréquence 50–1300 MHz, tension 11,96–15,2 V et puissance tuner 944–6435 W. Les modèles Low/High électriques du S9 restent réservés au S9.

Si la configuration active désactive la surveillance des ventilateurs (`min_fans=0`), un nouveau preset restaure le minimum déclaré par le firmware (2 sur ce S19). La configuration active reste inchangée tant que le preset n’est pas appliqué. Les commandes de lancement restent bloquées lorsque les protections actives sont absentes. Les pools et les autres paramètres du fichier sont conservés.

Le redémarrage des presets utilise `/etc/init.d/S99bosminer` sur 26.08, et `/etc/init.d/bosminer` sur 22.08.1. Validation : tests Go et build Vue réussis, connexion GraphQL/SSH et lecture réelle de l’éditeur S19 confirmées ; aucun preset appliqué et aucune configuration active modifiée sur le S19.

> Migration Python / React : les validations matérielles décrites ci-dessus concernent la version historique. Les nouveaux adaptateurs Python sont vérifiés sur des équipements simulés ; ces validations matérielles doivent être rejouées avant une mise en service.
