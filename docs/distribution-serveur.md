# Distribution propriétaire du serveur local

## Périmètre

La distribution vise Windows 10/11 x64, Linux Debian 12/13 ou Ubuntu 22.04/24.04 amd64, et macOS 15+ (Apple Silicon et Intel). Les runtimes Python et Node.js, le backend, l’interface Next.js construite et le pont Zigbee sont embarqués. Les utilisateurs n’ont pas besoin de Git, pip, npm ou d’un accès au dépôt source privé.

- Windows : installateur EXE Inno Setup, service Windows automatique, raccourci vers `http://localhost:5173`.
- Linux : paquet DEB, service systemd automatique.
- Les données restent hors du programme : `C:\ProgramData\ChauffAssistant` ou `/var/lib/chauffassistant`.
- Les désinstallations conservent les données. La découverte réseau fonctionne via psutil sur ces OS. Sous Windows, sélectionner manuellement le port du coordinateur, par exemple COM3 ; l’auto-détection USB actuelle est destinée à Linux.
- Le cloud est explicitement marqué en développement dans le web, le mobile et la vitrine.

L’empaquetage ne rend pas le code impossible à extraire. Les licences et notices des dépendances sont conservées ; la signature de publication n’est pas une licence d’usage du produit.

## Workflow et versions

`build-installers.yml` fournit une matrice Linux/Windows : tests, construction de l’interface, installation des dépendances Zigbee, gel Python avec PyInstaller, empaquetage natif et artefacts GitHub.

- Chaque mise à jour pertinente de `migration/python-react` produit une préversion `VERSION-dev.NUMERO_DU_RUN`. Le lancement manuel produit aussi une préversion.
- Après un push sur `main` validé par CI, une version stable est calculée automatiquement en incrémentant le plus grand numéro stable `server-vX.Y.Z` ou la version de base du projet.
- Ces tags `server-v...` sont indépendants des versions release-please utilisées par les images et le reste du projet.
- Aucun installateur n’est publié tant que les deux builds n’ont pas réussi et que leur manifeste n’a pas été signé. Si les clés de publication sont absentes, les builds restent disponibles en artefacts CI et la publication est ignorée avec un avertissement explicite. La release reste brouillon pendant l’envoi des fichiers.
- La source et le frontend du bundle reçoivent la même version de distribution, sans commit automatique de numéro de version dans le dépôt.
- Le build Linux de CI utilise Ubuntu 22.04 pour viser glibc 2.35. Un build fabriqué sur une distribution plus récente n’est pas une preuve de compatibilité avec les distributions plus anciennes.

## Publication à configurer avant le premier build officiel

1. Générer une clé Ed25519 dans un emplacement privé :

```sh
python scripts/distribution/keygen.py --private-file /chemin/prive/release-signing-key.txt
```

La commande affiche seulement la clé publique. Conserver une sauvegarde sécurisée de la clé privée. Ajouter le contenu du fichier privé comme secret GitHub `RELEASE_SIGNING_KEY`, et la clé publique comme variable GitHub `RELEASE_PUBLIC_KEY`. La clé privée ne doit jamais être ajoutée au dépôt ou à une image. Aucun secret n’a été créé ni publié automatiquement pendant cette implémentation.

Les installateurs Windows et Linux, le manifeste manuel et les SHA-256 sont disponibles dans les releases GitHub. Les mises à jour intégrées nécessitent un service HTTPS qui expose un manifeste signé à `/api/releases/latest`. Configurer son origine avec la variable Actions `RELEASE_BASE_URL` ou l’option `--base-url` lors d’un build local. Si l’origine ou les clés manquent, la CI publie uniquement les fichiers pour installation manuelle.

## Parcours de mise à jour

Réglages → Mises à jour :

1. Rechercher une version : récupérer le manifeste et vérifier sa signature avec la clé **déjà incluse dans l’installation**, pas une clé fournie par le téléchargement.
2. Télécharger : vérifier taille et SHA-256 ; ne pas accepter de redirection ou URL arbitraire provenant de l’utilisateur.
3. Installer et redémarrer : confirmation explicite, depuis le navigateur ouvert sur `http://localhost:5173` sur la machine serveur. L’IP provient du socket du proxy, pas d’un X-Forwarded-For falsifiable. Les requêtes par le relais cloud sont refusées.
4. Le backend dépose une demande ; le superviseur indépendant revérifie signature, version et fichier, copie l’installateur dans un emplacement privé, puis crée une sauvegarde des données avant lancement.
5. Linux : unité transitoire systemd indépendante lançant dpkg. Windows : helper copié hors du dossier remplacé, puis installateur silencieux. L’installateur natif arrête et relance le service.

Le superviseur Linux gère les privilèges d’installation ; les processus HTTP/Node enfants tournent sous l’utilisateur `chauffassistant`. Sur Windows, le service tourne sous LocalSystem et doit être validé en VM, avec les ACL de ProgramData et les accès USB. Le Job Object ferme aussi les processus enfants du pont lors de l’arrêt Windows.

Les sauvegardes restent dans `/var/cache/chauffassistant-installer/release-*/backup` sous Linux et dans le cache d’installation privé voisin du programme sous Windows. Elles contiennent des secrets et ne doivent pas être partagées. Elles permettent une restauration administrateur ; il n’y a pas encore de retour arrière automatique après une migration de données ou un échec de santé applicative.

Le résultat de l’installateur est visible à la réouverture ; un code de sortie réussi ne prouve pas à lui seul la bonne santé du chauffage. Aucun téléchargement n’est exécuté automatiquement sans confirmation. Le mécanisme reste désactivé pour les installations de développement non configurées, Docker et les serveurs installés depuis les sources.

## Validation et limites de cette livraison locale

Le paquet Linux de développement a été construit et inspecté. Son backend gelé a été lancé sur un port isolé avec un état neuf et sans dongle ; le serveur habituel n’a pas été remplacé. Ce paquet local n’est pas signé et n’est pas un téléchargement stable à distribuer : la bibliothèque système de la machine de build est plus récente que celle ciblée par CI.

Le build Windows et le cycle d’installation/mise à jour système doivent encore être exécutés sur Windows ; aucun résultat Windows réussi n’est prétendu depuis cette machine Linux. Les signatures Ed25519 protègent la chaîne de mise à jour, mais ne remplacent pas une signature Windows Authenticode pour la première installation/SmartScreen. Le compilateur Inno Setup et ses conditions d’utilisation sont documentés sur https://jrsoftware.org/inno-setup ; le runner windows-2022 le fournit actuellement.

La conservation des anciennes sauvegardes et des installateurs téléchargés doit être supervisée : pas de purge automatique des sauvegardes dans cette première version. Le changement de clé de publication nécessite pour l’instant une réinstallation de confiance.

L’installateur ne modifie pas le pare-feu Windows. L’accès depuis un autre appareil dépend des règles déjà configurées sur la machine et le réseau ; l’interface reste disponible sur localhost. Une règle d’ouverture réseau a été écartée pendant la revue automatique.

Pour tester une préversion publiée sans la confondre avec une stable, utiliser `/telechargements?canal=preview`. L’URL publique de distribution peut être choisie avec la variable GitHub `RELEASE_BASE_URL` ; elle doit correspondre au serveur qui sert les routes `/api/releases/...`.


## macOS — installateurs PKG

Deux runners natifs produisent les paquets : `macos-15` pour Apple Silicon (`macos-arm64`) et `macos-15-intel` pour Intel (`macos-x64`). Ils embarquent Python, Node.js officiel, le backend, le frontend et Zigbee. Les ZIP ne sont plus produits ; la vitrine reste compatible avec leurs anciens catalogues.

Ouvrir le `.pkg` et autoriser l’installation dans `/usr/local/chauffassistant`. Le LaunchAgent `/Library/LaunchAgents/fr.chauffagistes.chauffassistant.plist` lance le serveur dans la session utilisateur, à la connexion (pas avant connexion). Le navigateur ne s’ouvre pas automatiquement : ouvrir http://localhost:5173. Les données restent dans `~/Library/Application Support/ChauffAssistant`.

Pour mettre à jour, installer le nouveau PKG : le script arrête l’agent avant de remplacer les fichiers, puis le recharge. Les données sont conservées. Les mises à jour intégrées restent réservées à Windows/Linux. Pour désinstaller, exécuter `/usr/local/chauffassistant/uninstall.sh` ; les données sont conservées.

Les exécutables reçoivent une signature ad hoc par défaut ; le PKG n’est ni signé avec un certificat Developer ID Installer ni notarié. La signature ad hoc ne supprime pas les avertissements Gatekeeper. Des identités Apple peuvent être fournies avec `MACOS_SIGN_IDENTITY` et `MACOS_INSTALLER_SIGN_IDENTITY` sur une machine dont le trousseau les contient ; la notarisation n’est pas automatisée.

La CI installe réellement le paquet, vérifie le bundle installé et le désinstalle avant publication. Le catalogue inclut les quatre plateformes ; le manifeste signé de mise à jour conserve les deux fichiers Windows/Linux pour les anciens clients.

Chaque build CI démarre également le backend compilé et le front Node embarqué avec des données temporaires et des ports loopback. Il vérifie le proxy API, la révision et la version de l’interface avant publication. La validation native macOS et Windows se fait sur leurs runners respectifs ; les tests depuis Linux ne la remplacent pas.

Le test de permissions SSH conserve `0600` sur les OS POSIX. Windows vérifie la persistance/refus des clés comme les autres OS, et un test natif séparé vérifie les ACL du répertoire protégé et du fichier `known_hosts` (SYSTEM et Administrateurs).


### OpenSSL dans les builds macOS

La CI crée un venv de build isolé pour ne pas réutiliser les bibliothèques préinstallées du runner. Sur macOS, `OPENSSL_STATIC=1` et `OPENSSL_DIR` (Homebrew `openssl@3`) sont définis avant l’installation sans cache des dépendances. Le wheel Apple Silicon de cryptography est statique ; sur Intel, cryptography 50.0.2 doit être compilé depuis les sources avec OpenSSL statique. `build.py` contrôle les dépendances Mach-O de l’extension `_rust` via `otool -L` avant la compilation et refuse un lien vers `libssl.*`/`libcrypto.*`. Cela évite la collision avec les dylibs OpenSSL utilisées par le module `_ssl` de Python lors de l’assemblage PyInstaller. Le contrôle d’exécution du binaire et le test HTTP du bundle restent obligatoires.

### Éviter les reconstructions inutiles

Après une CI réussie sur un push `main`, un contrôle léger calcule une empreinte des arbres Git `backend`, `frontend`, `zigbee`, `packaging`, `scripts/distribution`, du workflow des installateurs et de la version produit. Il inclut également l’URL de distribution, la clé publique et l’activation de la signature. Les modifications de documentation et de vitrine seules ne changent pas cette empreinte.

La publication enregistre cette empreinte dans un commentaire du corps de la release. Si une release non brouillon, non préversion contient la même empreinte et les quatre installateurs Windows/Linux/macOS PKG ainsi que le catalogue et les sommes de contrôle, la matrice de build et la publication sont ignorées. Le manifeste signé doit aussi exister lorsque la signature est activée. Un changement des entrées, un fichier manquant ou l’absence de publication compatible déclenche un nouveau build. Les anciens ZIP ne sont pas considérés comme des PKG réutilisables.

Le premier passage après introduction du contrôle construit une release de référence, car les anciennes publications ne portent pas l’empreinte. Les relances suivantes de la même révision peuvent ensuite la réutiliser. Un changement de toolchain hors Git peut être forcé en modifiant le workflow ou le préfixe de version de l’empreinte dans `build-inputs.cjs`.

## Icône d’état et démarrage automatique

Les paquets natifs embarquent un indicateur de bureau (`--tray`) séparé du
serveur. Il contrôle l’API locale et l’interface toutes les cinq secondes :
vert si elles répondent, orange si l’interface est indisponible, rouge si
l’API est arrêtée, inaccessible ou en erreur. L’état ne garantit pas la santé
de tous les équipements de chauffage ; les détails restent dans l’application.
Son menu ouvre le site, permet de démarrer le service natif et de quitter
l’icône. Quitter l’icône n’arrête jamais le serveur. Un verrou utilisateur
empêche les doublons après plusieurs clics sur le raccourci.

- **Windows** : deux cases de l’installateur contrôlent le démarrage du service
  avec Windows et l’icône à l’ouverture de session. Le serveur est lancé à la
  fin de l’installation même si le prochain démarrage automatique est décoché.
  Le raccourci « État de ChauffAssistant » reste disponible. Le lancement manuel
  du serveur depuis l’icône demande l’élévation Windows. Un exécutable GUI
  distinct évite la console et permet à l’installateur de fermer l’indicateur
  lors des mises à jour sans toucher au superviseur de mise à jour.
- **macOS** : le choix personnalisable du PKG installe ou non les deux
  LaunchAgents de connexion (serveur et icône). Les deux démarrent pour la
  session courante à la fin de l’installation. Applications → ChauffAssistant
  ouvre l’indicateur même si le démarrage automatique est décoché. Le service
  est lancé manuellement depuis son menu. Quitter l’icône ne la relance pas.
- **Linux** : les questions debconf choisissent le démarrage systemd et
  l’autostart XDG de l’icône. Revoir ces choix avec
  `sudo dpkg-reconfigure chauffassistant`. Les installations non interactives
  gardent les valeurs par défaut ou précédemment configurées. Le raccourci est
  disponible dans le menu des applications. Le lancement manuel du service
  nécessite PolicyKit (`pkexec`, paquet `policykit-1` selon la distribution).
  L’affichage dépend du bureau et de son support AppIndicator ; GNOME peut
  nécessiter l’extension AppIndicator/KStatusNotifierItem. Un serveur sans
  session graphique ne lance aucune icône et garde son service habituel.

Les dépendances GUI sont réservées aux builds natifs, jamais au backend Docker.
Les tests couvrent la sonde d’état, le verrou et la structure des paquets ;
l’affichage réel de l’icône et les dialogues d’installation doivent être
vérifiés sur chaque OS cible. Voir aussi le [mode Docker et sa publication GHCR](docker.md).

Le workflow de la vitrine vérifie que le job `publish` du workflow des installateurs a réellement réussi avant de reconstruire l’image. Ses propres changements de code continuent à déclencher son build habituel. Le contrôle léger reste nécessaire pour décider si les builds coûteux doivent démarrer.

### Runners de construction

Tous les jobs Linux de ChauffAssistant utilisent les runners internes. Le build natif Linux reste dans un conteneur Ubuntu 22.04 sur `worker`, pour conserver la base glibc précédente et les dépendances GI/Cairo sans installer de paquets sur l’hôte. Le cache Python de ce conteneur est séparé du cache de l’hôte ; le workspace est rendu à son propriétaire après chaque job conteneurisé.

La vérification des versions et la publication utilisent Python 3.13 Bookworm sur `worker`. La sélection des releases Docker utilise Node 22 Bookworm sur `worker`. La notification de la vitrine et sa mise à jour GitOps utilisent `manager`. Seuls les builds Windows x64 et macOS Intel/Apple Silicon restent hébergés par GitHub, faute de runners internes correspondants.
