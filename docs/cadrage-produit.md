# ChauffAssistant — cadrage produit, cas d’utilisation et fonctionnalités

**Statut : document de travail à discuter avec l’équipe.**
**Date : 11 novembre 2026.**
**Base : besoins exprimés par Hugo, échanges avec l’équipe et inventaire du prototype.**

Ce document décrit le produit envisagé et son périmètre actuel. Il ne constitue
ni une validation collective du projet, ni une annonce de disponibilité, ni un
engagement de support. Les décisions encore ouvertes sont regroupées à la fin.
L’existence d’une fonction dans le code ne signifie pas qu’elle est prête à être
proposée à des utilisateurs.

## 1. Besoin et objectif

Le besoin initial est celui d’un utilisateur qui emploie des mineurs comme source
de chaleur chez lui et souhaite les superviser et ajuster leur fonctionnement
selon la température ambiante, depuis une interface unique.

ChauffAssistant doit permettre de :

- regrouper maisons, pièces, mineurs et capteurs ;
- voir les mesures réellement disponibles et l’état des équipements ;
- définir une consigne et des horaires de chauffage ;
- réguler localement les équipements compatibles, avec des protections explicites ;
- comprendre les décisions du thermostat et consulter l’historique ;
- à terme, consulter et piloter son installation hors du domicile via un cloud optionnel.

Le serveur installé chez l’utilisateur reste responsable de la régulation.
L’application mobile et le cloud sont des moyens d’accès ; ils ne doivent pas
être nécessaires au fonctionnement quotidien du chauffage.

La première étape envisagée est une utilisation locale, puis des essais cloud
avec un groupe restreint. Une publication sous le nom des Chauffagistes demande
un accord de l’équipe sur le périmètre, les risques et les responsabilités.

## 2. Utilisateurs et acteurs

| Acteur | Besoin / rôle envisagé |
|---|---|
| Utilisateur de l’installation | Consulter sa maison, régler ses consignes, comprendre et reprendre la main sur ses équipements. |
| Personne qui installe le serveur | Configurer le réseau, les appareils et les sauvegardes ; vérifier la compatibilité matérielle. Ce peut être l’utilisateur lui-même. |
| Testeur | Essayer un périmètre annoncé, signaler les problèmes et fournir des retours sans exposer ses secrets. |
| Mainteneur du logiciel | Relire le code, reproduire les problèmes, tester et publier des correctifs. Les personnes et la disponibilité restent à définir. |
| Exploitant du cloud | Surveiller le service, gérer les mises à jour, sauvegardes, restaurations et incidents. Rôle à attribuer avant ouverture du cloud. |
| Services externes | Authentification Chauffagistes, météo Open-Meteo et interfaces des firmwares. |

Hugo et Fulcran ne sont pas considérés comme responsables du support par défaut.
La responsabilité d’un service doit être acceptée explicitement par les personnes
concernées, y compris lorsqu’ItRider est absent.

## 3. Périmètre des premières versions

### Version locale à proposer en premier

- Un serveur sur le réseau local, une interface web et un client Android/iPhone.
- Organisation des équipements et consultation de leurs mesures.
- Commandes sur les appareils et firmwares explicitement pris en charge.
- Thermostats par zone, consignes globales/locales et plages quotidiennes.
- Mode observation avant activation volontaire du pilotage.
- Historique et export depuis le web.
- Procédures d’installation, de mise à jour, de sauvegarde et de reprise.

**À préciser avant diffusion :** matériel supporté, plateformes du serveur,
mode de distribution mobile, conditions d’essai et canal de retour utilisateur.
Expo Go est aujourd’hui un moyen de développement/test ; il ne constitue pas
une distribution autonome de l’application.

### Extension cloud, dans un second temps

- Réutilisation des comptes Chauffagistes.
- Association explicite d’un serveur local à un compte.
- Accès aux installations de son compte et révocation d’une association.
- Connexion locale privilégiée ; relais cloud si l’installation locale est inaccessible.
- Objectif fonctionnel : retrouver à distance les commandes disponibles localement,
  dans la limite des autorisations et des interfaces effectivement proposées.

**Le droit d’accès au cloud évoqué dans le besoin n’est pas encore un produit
commercial défini.** Abonnement, activation manuelle, gratuité et conditions
d’éligibilité restent à décider ; il n’existe pas de gestion d’abonnement dans
le prototype.

### Hors périmètre actuel

- Garantie d’une température, de confort, d’économies ou de rentabilité du minage.
- Remplacement des protections électriques, thermiques ou du firmware.
- Compatibilité universelle avec tous les mineurs, sondes et prises Zigbee.
- Pilotage de tout le chauffage du logement, quelle que soit sa technologie.
- Modification automatique des firmwares et accès shell arbitraire.
- Gestion de paiements, de facturation ou de contrats de support.
- Cloud haute disponibilité, gestion distribuée multi-répliques et historique centralisé.
- Support permanent ou engagement de délai d’intervention sans accord préalable.

## 4. Vue d’ensemble des cas d’utilisation

```mermaid
flowchart LR
    U[Utilisateur]
    I[Personne qui installe]
    M[Mainteneur / exploitant]
    subgraph Local[Installation locale]
        C1[Configurer maisons et équipements]
        C2[Consulter mesures et historique]
        C3[Définir consignes et horaires]
        C4[Activer la régulation et reprendre la main]
    end
    subgraph Cloud[Extension cloud optionnelle]
        C5[Connecter son compte et associer un serveur]
        C6[Consulter et commander hors du domicile]
        C7[Révoquer un accès]
    end
    C8[Tester sans matériel et maintenir]
    C9[Sauvegarder et restaurer]
    I --> C1
    U --> C2
    U --> C3
    U --> C4
    U --> C5
    U --> C6
    U --> C7
    M --> C8
    M --> C9
    I --> C9
    C6 --> Local
```

Le schéma décrit les usages, sans attribuer automatiquement les rôles
opérationnels à un membre de l’équipe.

## 5. Cas d’utilisation détaillés

### UC-01 — Installer et connecter son serveur local

**Acteur :** personne qui installe le serveur.
**Objectif :** accéder à ChauffAssistant depuis le réseau du domicile.

1. Installer une version identifiée du serveur et de l’interface web.
2. Configurer le réseau et le stockage persistant.
3. Ouvrir l’interface web, puis saisir l’adresse du serveur dans l’application mobile.
4. Vérifier l’état du serveur et les erreurs de connexion éventuelles.

**Alternatives / erreurs :** mauvaise adresse, serveur éteint, réseau invité ou
permission réseau local refusée sur le téléphone. Afficher une erreur compréhensible,
sans remplacer les mesures par des valeurs fictives.

**Critère d’acceptation :** un utilisateur peut suivre la documentation pour
joindre le serveur et identifier pourquoi une connexion échoue.

### UC-02 — Organiser ses maisons, pièces et équipements

**Acteur :** utilisateur.
**Objectif :** retrouver les équipements dans leur contexte physique.

1. Créer une maison et ses pièces dans l’interface web.
2. Affecter chaque mineur ou capteur à une pièce.
3. Enregistrer et vérifier l’organisation après rechargement/redémarrage.
4. Déplacer ou retirer une affectation si nécessaire.

**Alternatives / erreurs :** un équipement non affecté reste visible. Un capteur
retiré d’une zone ne doit pas laisser cette zone piloter aveuglément ses mineurs.

**Critère d’acceptation :** l’organisation est conservée et un changement
n’altère pas les affectations historiques des relevés déjà enregistrés.

### UC-03 — Découvrir, connecter et superviser un mineur

**Acteur :** utilisateur.
**Objectif :** consulter et commander un appareil compatible sans employer
plusieurs interfaces de firmware au quotidien.

1. Lancer la découverte du réseau local.
2. Identifier le modèle, le firmware et les capacités détectées.
3. Renseigner les identifiants lorsque nécessaire.
4. Consulter puissance, hashrate, température ASIC et état de fonctionnement.
5. Utiliser uniquement les commandes prises en charge par ce firmware.

**Alternatives / erreurs :** appareil inaccessible, identifiants refusés,
changement de clé SSH, modèle ou firmware non reconnu. Une capacité non vérifiée
ne doit pas être annoncée comme disponible.

**Critères d’acceptation :** pas de doublon après une nouvelle découverte ;
mesure absente distinguée de zéro ; puissance estimée indiquée comme telle ;
une erreur de commande n’est pas présentée comme une réussite.

### UC-04 — Associer une sonde ou une prise Zigbee

**Acteur :** utilisateur.
**Objectif :** obtenir une température ambiante ou des mesures électriques fiables.

1. Sélectionner le coordinateur USB et vérifier sa connexion.
2. Ouvrir temporairement l’appairage.
3. Associer un appareil compatible, le nommer et l’affecter à une pièce.
4. Vérifier ses mesures et leur fraîcheur.
5. Pour une prise explicitement supportée, commander ON/OFF et afficher l’état confirmé.

**Alternatives / erreurs :** absence de dongle, plusieurs dongles, perte USB,
mesure périmée ou absence de confirmation de commande.

**Critères d’acceptation :** une ancienne mesure n’est pas affichée comme une
mesure actuelle ; le réseau Zigbee est conservé après redémarrage ; un canal
existant n’est pas changé accidentellement. La compatibilité d’une prise reste
limitée aux modèles validés.

### UC-05 — Régler une consigne et sa programmation

**Acteur :** utilisateur.
**Objectif :** adapter le chauffage aux heures d’utilisation du logement.

1. Définir une consigne globale, par exemple 20 °C.
2. Ajouter une plage quotidienne, par exemple **22:00–06:00 à 18 °C**.
3. Si nécessaire, définir une consigne fixe ou des plages propres à une zone.
4. Enregistrer et consulter la consigne effectivement appliquée à chaque zone.

**Règles fonctionnelles :**

- Début de plage inclus, fin exclue ; une plage peut traverser minuit.
- Pas de chevauchement dans une même programmation.
- Les horaires suivent le fuseau choisi, Europe/Paris par défaut.
- Priorité : plage de la zone → consigne fixe de la zone → plage globale → consigne globale.
- Hors plage, appliquer la règle suivante dans cet ordre de priorité.
- Le moteur réévalue les consignes toutes les 30 secondes ; les commandes respectent
  leurs temporisations, sauf arrêt de sécurité.

**Critères d’acceptation :** l’exemple ci-dessus applique 18 °C à 23 h et à 5 h,
puis revient à la consigne hors plage à 6 h pour une zone sans consigne locale.
Les réglages survivent au redémarrage. Une baisse de consigne n’est pas une
promesse de baisse instantanée de la température réelle.

### UC-06 — Configurer et activer un thermostat par zone

**Acteur :** utilisateur.
**Objectif :** ajuster la chaleur produite en fonction d’une mesure ambiante.

1. Renseigner logement, surfaces, hauteur, inertie estimée et autres apports de chaleur.
2. Créer une zone avec les pièces concernées.
3. Choisir le capteur ambiant de référence lorsqu’il y en a plusieurs.
4. Configurer les limites et, si nécessaire, les puissances mesurées des presets.
5. Observer les décisions en mode simulation.
6. Activer volontairement le pilotage réel après vérification.

**Alternatives / erreurs :** configuration incomplète, absence de master,
mesure périmée, plafond ambiant atteint ou mineur incapable d’appliquer la demande.
La raison du blocage ou de l’arrêt demandé doit être visible.

**Critères d’acceptation :** aucune commande en mode observation ; progression
et temporisations respectées en pilotage ; demande calculée distincte de la
puissance mesurée et de la température obtenue. La météo indisponible ne doit
pas empêcher le fonctionnement fondé sur les mesures intérieures.

### UC-07 — Arrêter un équipement ou reprendre la main

**Acteur :** utilisateur.
**Objectif :** interrompre un pilotage ou sortir de l’automatisation.

1. Demander un arrêt manuel ou désactiver la zone/le thermostat.
2. Empêcher le thermostat de relancer l’équipement après cet arrêt manuel.
3. Afficher la confirmation, l’attente ou l’échec de l’action.
4. Permettre l’accès direct à l’équipement selon les procédures de reprise documentées.

**Limite importante :** le niveau `low` d’un Avalon Nano 3S continue à produire
de la chaleur. Il ne doit pas être présenté comme une coupure électrique ou un
arrêt complet. Une prise pilotable ne constitue pas, à elle seule, une protection
de sécurité certifiée.

**Critères d’acceptation :** l’arrêt manuel d’un mineur piloté désactive sa zone,
et cette désactivation est persistée. Une commande sans confirmation ne devient
pas un état « arrêté » dans l’interface.

### UC-08 — Configurer les profils de fonctionnement et les pools

**Acteur :** utilisateur avancé.
**Objectif :** adapter les appareils à son usage sans perdre les réglages utiles.

1. Choisir une cible en watts ou un preset selon les capacités du mineur.
2. Créer/copier/importer/modifier un preset compatible depuis le web.
3. Conserver les protections thermiques et les paramètres de pool actifs lors
   de l’application d’un profil thermique.
4. Définir une pool commune, des exceptions par mineur ou des équipements non gérés.
5. Déclencher explicitement l’application et consulter son résultat par appareil.

**Alternatives / erreurs :** limites électriques inconnues, modèle incompatible,
configuration modifiée depuis sa lecture, mot de passe illisible ou redémarrage requis.

**Critères d’acceptation :** pas d’écrasement silencieux d’un preset ; pas de
relâchement des protections ; pas d’écriture inutile si la pool est déjà conforme ;
les secrets ne sont pas affichés dans les réponses ni l’historique.

### UC-09 — Comprendre le fonctionnement et consulter l’historique

**Acteur :** utilisateur.
**Objectif :** expliquer une température, une décision ou une consommation affichée.

1. Consulter les états des zones et les raisons des décisions.
2. Ouvrir l’historique d’un équipement.
3. Filtrer par période, type, maison et pièce.
4. Visualiser une mesure disponible et exporter la sélection en CSV.

**Règles actuelles :** historique local pendant 30 jours, collecte des équipements
chaque minute et résultats limités aux 5 000 relevés les plus récents par requête.
Une mesure ASIC n’est pas une température ambiante. Les courbes ne doivent pas
interpréter des valeurs absentes ou périmées comme zéro.

**Critère d’acceptation :** un utilisateur peut retrouver les relevés et actions
enregistrés, avec leurs limites et sans identifiants de connexion.

### UC-10 — Associer son installation à son compte cloud

**Acteur :** utilisateur autorisé à tester le cloud.
**Objectif :** autoriser explicitement l’accès distant à une installation précise.

1. Se connecter à son compte Chauffagistes dans le navigateur.
2. Comparer le code affiché avec celui de l’application et autoriser l’appareil.
3. Depuis le LAN, associer le serveur au compte, automatiquement ou avec un code temporaire.
4. Retrouver l’installation dans la liste de son compte.

**Alternatives / erreurs :** code expiré/déjà consommé, mauvaise installation,
session expirée ou association déjà existante.

**Critères d’acceptation :** pas d’association implicite ; un code à usage unique ;
un compte ne voit pas les installations d’un autre compte ; le mot de passe
Chauffagistes n’est pas demandé ni stocké par ChauffAssistant.

### UC-11 — Consulter et commander hors du domicile

**Acteur :** utilisateur d’une installation associée.
**Objectif :** retrouver l’accès à son installation lorsque son serveur local
n’est pas accessible directement depuis le téléphone.

1. Sélectionner son installation dans l’application.
2. Utiliser le LAN s’il donne accès à la bonne installation.
3. Sinon, passer par le relais cloud si le compte et l’installation le permettent.
4. Afficher clairement le transport utilisé et le résultat des opérations.

**Alternatives / erreurs :** panne Internet au domicile, cloud indisponible,
agent hors ligne, mauvaise identité du serveur local, délai dépassé en cours de commande.

**Critères d’acceptation :** aucune ouverture de port entrant au domicile n’est
nécessaire ; la régulation locale continue sans cloud ; une écriture commencée
n’est pas rejouée automatiquement sur un autre transport. Si son résultat est
incertain, demander une vérification de l’état avant une nouvelle tentative.

### UC-12 — Retirer un accès distant

**Acteur :** utilisateur.
**Objectif :** retirer un téléphone ou une installation du dispositif d’accès distant.

1. Se déconnecter de l’application, révoquer l’installation depuis le compte ou
   désassocier le serveur local selon l’accès à retirer.
2. Vérifier que les nouvelles commandes concernées sont refusées.
3. Continuer à utiliser le chauffage local.

**Limites actuelles :** une session mobile cloud dure sept jours ; la déconnexion
du service d’authentification central ne révoque pas immédiatement ces sessions.
La gestion complète des appareils/sessions et des rôles partagés reste à définir.

**Critère d’acceptation :** une installation révoquée ne peut pas être réactivée
par une requête de relais tardive. La fin d’accès distant ne désactive pas le serveur local.

### UC-13 — Tester et contribuer sans posséder les équipements

**Acteur :** mainteneur ou testeur de l’équipe.
**Objectif :** comprendre et modifier le produit sans mineur ni coordinateur USB.

1. Installer les dépendances et lancer les tests Python/TypeScript.
2. Utiliser les scénarios navigateur avec API simulée.
3. Reproduire les réponses des firmwares et les erreurs réseau dans les tests.
4. Soumettre une modification avec son scénario de vérification.

**État actuel :** tests simulés disponibles. Un mode démonstration interactif
facile à lancer pour une revue produit sans matériel reste à fournir.

**Critère d’acceptation :** les tests n’accèdent pas au matériel du LAN et un
contributeur peut reproduire un incident couvert à partir du dépôt seul.

### UC-14 — Mettre à jour, diagnostiquer et restaurer

**Acteur :** personne qui maintient l’installation ou exploite le cloud.
**Objectif :** faire vivre le service sans dépendre de la présence d’ItRider ou de Codex.

1. Identifier la version, les symptômes et le périmètre de la panne.
2. Consulter les états et journaux, sans exposer de secrets.
3. Sauvegarder les données avant une mise à jour.
4. Mettre à jour et vérifier le fonctionnement.
5. Revenir à la version et aux données sauvegardées si nécessaire.

**Critères d’acceptation avant diffusion :** procédure exécutable par une autre
personne ; restauration testée ; responsable et relais identifiés ; canal de
signalement et limites du support communiqués. La documentation technique existe,
mais ces engagements opérationnels ne sont pas encore attribués ni validés.

## 6. Inventaire des fonctionnalités

**Légende :** « prototype » signifie présent dans le code, pas validé pour une
diffusion générale. Les validations matérielles de l’ancienne implémentation
ne valent pas automatiquement validation du port Python.

| Domaine | Fonctionnalité | Web local | Mobile actuel | État / limite |
|---|---|---|---|---|
| Accès | Connexion par adresse du serveur | Oui | Oui | Prototype ; saisie manuelle côté mobile. |
| Organisation | Maisons, pièces, affectations | Lecture/édition | Lecture | Prototype, stockage local persistant. |
| Découverte | Recherche de mineurs sur le LAN | Oui | Non | Réseaux IPv4 privés bornés ; modèles reconnus seulement. |
| Supervision | État, hashrate, puissance, température ASIC | Oui | Oui | Selon capacités ; mesures absentes/estimées distinctes. |
| Identifiants | Connexion et préférences des mineurs | Oui | Non | Stockage local chiffré ; empreintes SSH persistées. |
| Commandes | Cible watts, niveaux, démarrage/arrêt, ventilation | Selon firmware | Non, hors consignes | API disponible ; compatibilité limitée aux contrats vérifiés. |
| Presets | Liste, copie, import, édition, application, retour tuner | Oui | Non | Braiins compatible ; limites et protections à respecter. |
| Pools | Pool commune, exceptions et application explicite | Oui | Non | Résultat par mineur ; certains changements exigent un redémarrage. |
| Zigbee | Détection/configuration du coordinateur USB | Oui | Non | Pont Node.js conservé ; réseau existant préservé. |
| Zigbee | Appairage temporaire et renommage | Oui | Non | Matériel compatible seulement. |
| Capteurs | Température, humidité, batterie, qualité radio | Oui | Oui selon mesure | Fraîcheur des mesures visible. |
| Prises | Puissance/énergie et ON/OFF confirmé | Oui | Mesures seulement | Commandes limitées au modèle explicitement supporté S60ZBTPF. |
| Thermostats | Zones et capteur de référence | Configuration/lecture | Lecture | Réglages nécessaires avant pilotage. |
| Consignes | Globale, locale, retour au suivi global | Oui | Oui | Le mobile modifie la consigne hors plage, pas toute la programmation. |
| Programmation | Plages quotidiennes globales et par zone | Lecture/édition | Lecture | Traversée de minuit et fuseau horaire ; pas de calendrier hebdomadaire. |
| Régulation | Simulation et pilotage réel volontaire | Configuration/lecture | Lecture | Régulation exécutée sur le serveur local. |
| Régulation | Profils thermiques, météo, tendance, calibration | Oui | Synthèse | Estimations ; pas d’étude thermique certifiée. |
| Protection | Master périmé/absent, plafond ambiant, arrêt manuel | État et commandes | État ; commandes limitées | Action selon capacités ; arrêt complet impossible pour certains appareils. |
| Historique | Relevés, décisions et audit des actions | Oui | Non | 30 jours localement ; collecte et limites décrites en UC-09. |
| Export | CSV des relevés sélectionnés | Oui | Non | Export limité à la sélection retournée. |
| Cloud | Connexion avec compte Chauffagistes | Page de confirmation | Oui | Prototype staging ; pas d’ouverture publique validée. |
| Cloud | Association/désassociation d’un serveur | Code manuel/désassociation | Association et révocation | Plusieurs installations par compte ; pas de partage de rôles. |
| Cloud | Choix LAN prioritaire / relais distant | Non, hors association | Oui | Vérification d’identité ; pas de nouvelle tentative automatique d’écriture. |
| Cloud | Relais des commandes locales autorisées | API | Selon écrans disponibles | L’API couvre plus de commandes que l’interface mobile actuelle. |
| Cloud | Droits commerciaux, abonnement ou facturation | Non | Non | À définir, pas implémenté. |
| Qualité | Tests sans matériel et scénarios navigateur | Tests du dépôt | Tests du dépôt | Disponible ; mode démo interactif restant à faire. |
| Exploitation | Guide de maintenance et reprise | Documentation | Documentation | Procédures et prise en charge humaine à valider. |
| Distribution | Application autonome Android/iPhone | Sans objet | À préparer | Tests Expo Go possibles ; publication stores non réalisée. |

### Compatibilité matérielle actuellement visée

- **Avalon Nano 3S** : télémétrie, niveaux `low`/`medium`/`high`, pools et redémarrage
  selon le protocole pris en charge. Le niveau bas n’est pas un arrêt.
- **Braiins BOSminer** : télémétrie TCP ; commandes GraphQL/SSH pour les versions
  explicitement prises en charge, notamment 22.08.1-plus et 26.08-plus.
- **Zigbee** : coordinateurs reconnus par les pilotes Ember, zStack et deCONZ ;
  sondes exposant les mesures attendues ; pilotage de prise limité au modèle indiqué.

La liste exacte des matériels **validés après migration Python** doit être publiée
séparément avec version de firmware, opérations testées, date et limites connues.

## 7. Contraintes fonctionnelles et techniques

### Fonctionnement et sécurité des commandes

- La régulation reste locale, sans dépendance obligatoire à Internet, au cloud ou au téléphone.
- Une mesure absente/périmée ne peut pas servir de référence valide au thermostat.
- Les températures ambiantes et ASIC, les valeurs estimées et mesurées restent distinctes.
- Les limites du firmware et les protections thermiques actives sont conservées.
- Les commandes et requêtes réseau ont des limites et des délais ; une incertitude
  n’est pas masquée par une répétition automatique.
- Les limites matérielles de chaque appareil sont visibles : certaines commandes
  ne peuvent pas arrêter complètement la production de chaleur.
- Le serveur ne fournit pas d’API permettant d’exécuter une commande shell arbitraire.

### Accès et données

- L’API locale actuelle n’a pas d’authentification : usage sur un LAN de confiance,
  sans exposition directe sur Internet. Ce choix doit être réexaminé avant diffusion large.
- Le cloud utilise une connexion sortante du serveur local et des jetons distincts
  pour les comptes et les agents.
- L’accès cloud est limité aux installations associées au compte ; pas de partage
  familial, technicien ou administrateur multi-rôles défini à ce stade.
- Les identifiants des mineurs restent chiffrés localement ; les logs et l’audit
  n’enregistrent pas les corps des commandes ni les mots de passe.
- L’historique de mesures reste local ; le cloud relaie les demandes et conserve
  les informations nécessaires aux sessions et associations.
- Les règles de conservation/suppression des données cloud, la récupération de
  compte et la révocation globale des sessions restent à préciser.

### Maintenance et infrastructure

- Backends Python/aiohttp ; interface web React/TypeScript ; mobile React Native/TypeScript.
- Pont Zigbee Node.js justifié par les bibliothèques matérielles utilisées.
- Build dans le dépôt applicatif ; déploiement d’une image publiée par le GitOps commun.
- Aucun traitement de build, de synchronisation de secrets ou de diagnostic CI
  spécifique à ChauffAssistant dans le workflow de déploiement partagé.
- Tests reproductibles sans matériel ; contrats des pilotes isolés du reste du produit.
- Sauvegarde des clés, associations, préférences et identités réseau ; restauration vérifiée.
- Une seule réplique cloud dans l’architecture actuelle ; disponibilité et capacité
  ne doivent pas être annoncées au-delà de ce qui est mesuré et exploitable.
- Les modifications concurrentes des réglages peuvent encore se remplacer :
  le contrôle de révision/ETag reste à ajouter pour éviter les écrasements entre clients.

## 8. Situations dégradées à vérifier avant diffusion

| Situation | Comportement attendu |
|---|---|
| Téléphone fermé ou hors ligne | La régulation locale continue. |
| Cloud indisponible / Internet coupé au domicile | Le local continue ; accès distant indiqué indisponible. |
| Mauvais serveur trouvé sur le LAN | Ne pas commander une installation différente de celle sélectionnée. |
| Master absent, périmé ou invalide | Zone en sécurité ; arrêt ou réduction sûre demandée selon capacités et résultat affiché. |
| Plafond ambiant atteint | Demande de chauffe coupée ; commande de sécurité sans attendre les temporisations normales. |
| Mineur injoignable pendant une commande | Résultat non confirmé ; aucune réussite inventée. |
| Délai cloud dépassé après envoi | Résultat incertain ; vérifier l’état avant de recommencer. |
| Requête mutante reçue deux fois | Ne pas exécuter deux fois la même commande identifiée ; résultat conservé ou incertitude signalée. |
| Redémarrage après écriture mais avant confirmation | Pas de rejeu silencieux d’une commande potentiellement exécutée. |
| Disque plein / état illisible | Erreur explicite, pas de remise à zéro silencieuse ; procédure de reprise documentée. |
| Arrêt manuel d’un mineur piloté | Désactivation persistante de sa zone pour empêcher un redémarrage automatique. |
| Changement de clé SSH | Connexion refusée jusqu’à vérification, pas d’acceptation silencieuse. |
| Mauvais preset ou configuration concurrente | Refus de l’application/écrasement ; relecture demandée. |
| Absence du développeur principal | Un relais identifié peut diagnostiquer et restaurer avec la documentation. |

Cette matrice est un objectif de validation. Chaque comportement doit être
confirmé sur les appareils/firmwares annoncés, pas seulement par des tests simulés.

## 9. Roadmap proposée et critères de passage

| Étape | Objectif | Condition avant de passer à la suite |
|---|---|---|
| 0 — Cadrage partagé | Relire ce document, choisir le périmètre et les responsabilités. | Retours de l’équipe intégrés ; décisions ouvertes tranchées pour la prochaine étape. |
| 1 — Prototype personnel | Stabiliser l’usage local et vérifier la migration Python/React. | Tests, builds, observation et essais matériels documentés ; sauvegarde/reprise vérifiées. |
| 2 — Petit groupe local | Obtenir des retours avec le cloud désactivé/non proposé. | Matériel supporté et limitations annoncés ; installation reproductible ; canal de retour et responsable acceptés. |
| 3 — Test cloud fermé | Éprouver accès distant, autorisations et incidents avec des volontaires. | Revue d’architecture et d’accès ; procédure de révocation et incident ; exploitation et support attribués. |
| 4 — Ouverture plus large | Distribuer et communiquer sous le nom Chauffagistes. | Décision collective explicite ; support soutenable ; bilan des essais et limites connus ; distribution et données cadrées. |

Le passage d’une étape à la suivante n’est pas automatique. Aucun calendrier ni
engagement de disponibilité n’est fixé ici. La migration technique engagée ne
remplace pas les décisions de l’étape 0.

## 10. Décisions à prendre ensemble

### Avant un test local avec des utilisateurs externes

- Quels utilisateurs cible-t-on d’abord, et quel problème précis veut-on résoudre pour eux ?
- Quels mineurs, firmwares, sondes et coordinateurs seront officiellement supportés ?
- Sur quel matériel/système le serveur doit-il pouvoir s’installer ?
- Quel périmètre web/mobile est indispensable à cette première version ?
- Qui maintient le code et qui accepte de relire les modifications ? Une proposition
  de relecture ne vaut pas acceptation d’un rôle d’astreinte ou de support.
- Qui reçoit les retours, avec quelle disponibilité et quelles limites annoncées ?
- Comment un testeur installe, met à jour et désinstalle sans aide permanente ?
- Faut-il un mode démo interactif pour permettre à toute l’équipe de contribuer ?

### Avant un test cloud

- Qui est exploitant principal, et qui accepte le relais en cas d’absence ?
- Qui peut activer le cloud : invitation, activation manuelle, offre gratuite ou payante ?
- Quel niveau de pilotage distant autorise-t-on au premier test : consultation,
  consignes seulement ou toutes les commandes ? Le besoin exprimé vise toutes les
  commandes, mais le périmètre d’essai doit être accepté explicitement.
- Quelles mesures complémentaires faut-il pour les comptes compromis, téléphones
  perdus, révocation globale et accès de plusieurs personnes à une maison ?
- Quelle procédure en cas de commande non confirmée, panne prolongée ou incident de sécurité ?
- Quelles sauvegardes, vérifications de restauration, alertes et capacités sont nécessaires ?
- Quelle conservation/suppression des données, quelles informations aux utilisateurs
  et quelles conditions d’usage faut-il prévoir ?

### Avant une annonce publique

- Qui valide la version et l’utilisation du nom Chauffagistes ?
- Quel canal de communication commun utilise-t-on pour annoncer les changements et releases ?
- Quel périmètre de support l’équipe accepte-t-elle réellement ?
- Quels critères mesurables permettent de dire que les essais sont concluants ?
- Quel modèle économique éventuel est compatible avec les coûts de maintenance et d’exploitation ?

## 11. Références techniques et état du prototype

- [Présentation du dépôt](../README.md)
- Guide de maintenance et reprise Python/React : préparé avec la migration, à publier avec celle-ci.
- [Thermostats et programmation](thermostats.md)
- [Intégration Zigbee](zigbee-zbdongle-e.md)
- [Presets Braiins](bosminer-presets.md)
- [Tests et CI/CD](ci-cd.md)

Au moment de ce document, le code a été migré localement vers Python/React et
vérifié par des tests automatisés. L’installation personnelle a été basculée vers Python/Next.js, avec conservation
des réglages et des associations. Les builds Docker et la validation matérielle
complète restent à terminer avant une diffusion externe. Le cloud a fait l’objet d’essais en staging ; il ne doit
pas être décrit comme un service ouvert au public.

Les fonctionnalités et priorités ci-dessus restent à relire et à corriger par
ItRider et l’équipe. Les retours doivent modifier ce document avant d’entraîner
une nouvelle extension du périmètre.
