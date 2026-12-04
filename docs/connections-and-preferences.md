# Connexion, noms et préférences locales

À la découverte d’un mineur Braiins compatible, ChauffAssistant utilise les identifiants déjà sauvegardés. S’ils sont absents ou refusés, il tente une fois `root` avec un mot de passe vide. En cas d’échec, la carte affiche le formulaire de connexion et le motif générique ; les tentatives automatiques sont limitées à une par minute. Le champ mot de passe accepte une valeur vide.

Les identifiants validés et le nom de la machine sont enregistrés localement avec AES-256-GCM. Le fichier `devices.enc` et sa clé distincte `master.key` ont des permissions 0600. Le backend ne retourne jamais les mots de passe dans l’API et l’interface ne les met pas dans le stockage du navigateur. Protéger et sauvegarder ensemble ces fichiers pour conserver les préférences : la clé locale est nécessaire au déchiffrement.

`STATE_DIR` permet de définir le répertoire. Par défaut : `~/.config/chauffassistant/state`. En Docker, Compose utilise `/app/state/preferences` dans le volume persistant `backend_state`. Les enregistrements sont actuellement associés à l’identifiant du driver ; pour BOSminer, cet identifiant dépend encore de l’IP. Une réservation DHCP permet de conserver cette association tant qu’un identifiant matériel stable n’est pas intégré.

Le renommage sur la carte change le nom dans ChauffAssistant, sans modifier le hostname du firmware. API : `PUT /api/v1/devices/{id}/name`, corps `{"name":"S9 Salon"}`. Le nom doit contenir 1–80 caractères sans caractère de contrôle et est conservé après redécouverte/redémarrage.

SSH : la première clé d’un nouvel hôte découvert sur le LAN privé est mémorisée automatiquement (confiance au premier accès). Une clé différente pour un hôte déjà connu est refusée. `SSH_KNOWN_HOSTS` permet de définir le fichier ; par défaut `~/.config/chauffassistant/known_hosts`, ou `/app/state/ssh_known_hosts` dans Docker. Les identifiants nécessaires à la reconnexion sont dans le stockage local chiffré.

## Contrôles

Le mode AUTO de ChauffAssistant a été retiré de l’interface. L’ancienne route `control-mode` refuse `auto` et accepte seulement `manual` pour compatibilité. Les modes **Tuner** et **Preset** restent disponibles.

La ventilation manuelle du firmware est autorisée pour le lancement, les changements de puissance et l’application de presets. Le blocage « mode de ventilation automatique obligatoire » est supprimé, ainsi que la dépendance à la disponibilité de `tempctrl` pour le lancement. Les paramètres de configuration sont toujours lus depuis le firmware avant une commande. Les modes et les seuils omis dans le fichier sont résolus uniquement à partir des métadonnées du firmware.

Les protections intégrées restent actives : la plateforme ne désactive pas la surveillance des ventilateurs, les seuils thermiques ou les limites du firmware. Les presets avec `min_fans=0`, immersion, modèle incompatible ou seuils de protection relâchés restent refusés à l’application. Un mode manuel doit avoir une vitesse positive valide, explicitement définie ou issue des métadonnées.

## Ajout de presets

La carte propose deux sources : snapshot de la configuration actuelle, ou import/paste d’une configuration TOML. L’import est limité à 128 Ko, vérifie le TOML et le modèle, refuse les noms invalides et les fichiers déjà présents. Il stocke le profil sur le mineur sans l’appliquer ; les validations thermiques sont affichées ensuite dans la liste et revérifiées avant application. La configuration principale et le minage ne sont pas modifiés par l’ajout.

API : `POST /api/v1/devices/{id}/presets` avec `{"id":"salon","configuration":"…TOML…"}` pour importer, ou `{"id":"salon"}` pour créer un snapshot. Les identifiants de pools restent dans le fichier du mineur et ne sont pas exposés par les métadonnées de la liste.

## Validation

Tests : root avec mot de passe vide, formulaire après refus, restauration des identifiants et du nom, chiffrement et permissions, corruption refusée, contrôle AUTO refusé, ventilation manuelle acceptée, protections conservées et import TOML sans écrasement/application. Build Vue et tests Go exécutés. Nouveau S9 détecté à `192.168.1.90`, Braiins OS+ 22.08.1, connexion GraphQL et SSH sans mot de passe confirmée. Aucun lancement ni preset appliqué pendant la validation.

> Migration Python / React : les validations matérielles décrites ci-dessus concernent la version historique. Les nouveaux adaptateurs Python sont vérifiés sur des équipements simulés ; ces validations matérielles doivent être rejouées avant une mise en service.
