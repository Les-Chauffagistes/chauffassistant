# Thermostats par zone

Une zone regroupe une ou plusieurs pièces d’un même logement. Une pièce ne peut appartenir qu’à une seule zone. Mineurs et capteurs restent affectés aux pièces dans **Réglages → Maisons et pièces**. Avec un seul capteur affecté, celui-ci peut être choisi automatiquement ; avec plusieurs capteurs, un **master explicite** est requis. Le thermostat ne fait pas de moyenne et ne remplace pas silencieusement un master perdu. Un capteur secondaire à jour dépassant le plafond ambiant provoque aussi une demande d’arrêt.

## Mise en route

1. Affecter les capteurs et les mineurs aux pièces.
2. Dans **Réglages → Thermostats**, renseigner le type de logement, son isolation estimée et, si souhaité, sa localisation météo.
3. Renseigner la surface et la hauteur de chaque pièce régulée, l’inertie supposée et les autres chauffages. L’apport externe est la chaleur actuellement délivrée estimée, pas la puissance nominale de l’appareil ni la consommation électrique d’une PAC.
4. Ajouter les zones, sélectionner leurs pièces et leur master. Laisser la consigne locale vide pour hériter de la consigne globale.
5. Activer les zones et le thermostat en **Simulation**, puis enregistrer. La page **Thermostats** montre les décisions sans commander le matériel.
6. Choisir **Pilotage réel** et enregistrer pour autoriser les commandes automatiques des mineurs compatibles.

Les thermostats sont désactivés par défaut. Les configurations et les modèles sont sauvegardés localement dans `STATE_DIR/installation/heating.json` et `heating-models.json`, en mode 0600. Le réglage d’une consigne ne réinitialise pas le modèle physique ; un changement de master, de pièces, d’affectations ou de caractéristiques thermiques de la zone le réinitialise. Les relevés restent disponibles après un changement de configuration.

## Calcul

Le modèle est un bilan thermique simplifié de la **zone**, pas un diagnostic de performance énergétique :

- coefficient initial de pertes H : surface × 0,8 / 1,8 / 3,5 W/m²/K selon l’isolation estimée, puis facteur 0,7 pour un appartement ; ce sont des hypothèses de départ réglables indirectement par les caractéristiques, pas des valeurs certifiées ;
- capacité thermique C : somme surface × hauteur × inertie, en Wh/K ; inertie initiale proposée : 12 Wh/m³/K, à adapter à la construction ;
- besoin brut : `max(0, H × max(0, consigne − extérieur) + C × (consigne − température anticipée) / horizon − autres apports)` ; horizon de retour de 120 minutes par défaut, réglable de 30 à 360 minutes ; sans météo fraîche, le terme extérieur est omis ;
- la chaleur connue des mineurs qui ne peuvent pas être régulés est également déduite du besoin restant ;
- bande de confort par défaut de 0,3 °C : la puissance de maintien reste calculée près de la consigne, y compris légèrement au-dessus ; la demande est coupée à consigne + deux bandes, sans attendre le lissage ni la temporisation.

Les watts demandés sont répartis dans un ordre stable entre les mineurs compatibles en respectant les puissances minimum et maximum de leurs firmwares. Une demande positive sous le minimum entraîne une cible au minimum : la régulation repose alors aussi sur les cycles marche/arrêt. Les augmentations sont bornées à 10 % du maximum (au moins 50 W) par commande. L’intervalle minimum est de 180 secondes par défaut (réglable à partir de 60 s). Les variations de cible inférieures à 50 W sont ignorées. Les arrêts de sécurité ne sont pas retardés par cette temporisation.

Le moteur réévalue toutes les 30 secondes. Les protections thermiques et de ventilation du firmware restent actives. Aucun preset n’est automatiquement remplacé : le passage préalable au tuner reste explicite. Seuls les appareils exposant **puissance variable et arrêt pilotable**, avec bornes de puissance valides, peuvent être régulés. L’Avalon Nano 3S actuel reste manuel : son driver n’expose ni arrêt vérifié ni consigne continue en watts.

## Apprentissage historique

Les observations synchronisées master/puissance/extérieure sont conservées avec le modèle et les décisions sont historisées comme `kind=zone`. Le modèle estime H sur des fenêtres de 30 à 45 minutes, avec au moins six observations, un écart intérieur/extérieur d’au moins 5 °C et une dérive intérieure inférieure à 1 °C/h. L’énergie mesurée est intégrée dans le temps ; la variation de température est corrigée par la capacité C supposée. Le coefficient estimé est borné entre 0,25 et 4 fois l’hypothèse initiale et incorporé lentement (5 % par fenêtre).

Une puissance indisponible ou estimée, une météo absente/périmée, un apport externe variable inconnu ou des observations trop anciennes interrompent les fenêtres utilisables. Le statut indique pourquoi la calibration est suspendue. Les observations historiques antérieures qui ne contiennent pas la météo et les apports nécessaires ne sont pas artificiellement reconstituées. Les mesures natives de puissance Braiins peuvent être des estimations : dans ce cas le modèle initial continue à réguler, sans prétendre avoir mesuré les déperditions.

Les apports solaires, ouvertures de fenêtres et échanges entre pièces ne sont pas identifiés séparément. Le coefficient reste **effectif et indicatif** ; la qualité de la calibration dépend de l’inertie et des apports déclarés. Une zone de plusieurs pièces reste représentée par son master : elle n’est pas assimilable à plusieurs thermostats indépendants.

## Météo

La recherche de ville utilise le géocodage Open-Meteo/GeoNames ; les coordonnées peuvent aussi être saisies directement. La température extérieure provient d’Open-Meteo, requête bornée à 8 secondes, cache de 30 minutes par logement. Une observation de plus de deux heures est exclue. Sans Internet, le retour de température intérieure continue à fonctionner et le repli est affiché. Les coordonnées sont transmises au fournisseur lorsque la météo est activée ; la recherche de ville est déclenchée explicitement.

Pour un produit commercial, configurer `OPEN_METEO_API_KEY` côté backend : la clé sélectionne les endpoints clients pour la météo et le géocodage, n’est pas renvoyée à l’interface et n’est pas enregistrée dans les historiques. Le palier public est destiné à l’évaluation/prototypage non commercial selon le fournisseur. Références : [API météo](https://open-meteo.com/en/docs), [géocodage](https://open-meteo.com/en/docs/geocoding-api), [offres et licence commerciale](https://open-meteo.com/en/pricing).

## Sécurité, reprise manuelle et limites

Un master absent, périmé, hors ligne, non plausible ou un plafond ambiant atteint demande l’arrêt des mineurs pilotables. Une panne de télémétrie demande aussi l’arrêt des appareils connus. Un équipement physiquement injoignable ne peut pas confirmer l’arrêt : l’interface expose l’erreur et le moteur réessaie. Il ne s’agit pas d’un dispositif de sécurité matériel indépendant.

Les commandes manuelles de puissance, ventilation, application de presets et redémarrage d’un mineur confié au thermostat sont bloquées pour éviter deux contrôleurs simultanés. La création, l’import et l’édition de presets restent disponibles. La modification d’un preset utilisé par un mineur en fonctionnement est appliquée via un redémarrage de BOSminer. Un **arrêt manuel reste possible** et désactive durablement sa zone ; une désactivation du thermostat arrête les appareils dont il avait pris le contrôle. Un échec d’arrêt est remonté et réessayé. Le pilotage enregistré reste actif après un redémarrage du backend ; un arrêt complet du backend coupe la régulation logicielle mais n’éteint pas physiquement les mineurs. Les protections du firmware doivent donc toujours rester configurées.

API : `GET/PUT /api/v1/heating`, `GET /api/v1/heating/locations?q=...`. Historique : `/api/v1/history?kind=zone&id=...`, export CSV dans l’interface. Une zone à une pièce est aussi filtrable par la pièce ; pour une zone regroupant plusieurs pièces, utiliser son identifiant ou le filtre logement.

## Repli sans besoin de chauffage

Sur le S19j Pro avec Braiins OS 26.08, la commande de minage utilise la pause et la reprise natives (`ActionsService/PauseMining` et `ResumeMining`), comme les boutons de son interface. BOSminer reste actif pour gérer le refroidissement ; la commande ne force pas l’arrêt des ventilateurs. Les anciens firmwares conservent leur contrat start/stop vérifié.

Le Nano 3S passe au niveau **low** lorsque la demande est nulle, y compris lors du repli sur mesure périmée et lors de la libération du thermostat. Il continue à miner et à produire de la chaleur : low ne représente pas une puissance physique nulle. Sa puissance mesurée est incluse dans le bilan thermique. L’augmentation de ses niveaux reste manuelle ; le thermostat ne lui invente pas une consigne en watts. En simulation, aucune commande n’est envoyée.

## Délai sans mesure

`SENSOR_STALE_AFTER` fixe le délai maximal sans nouvelle mesure, à 15 minutes par défaut. Avec une valeur plus longue, par exemple `1h`, la régulation maintient le réglage en cours après 15 minutes sans mesure, sans démarrer d’appareil ni augmenter sa puissance. La coupure de la source, le plafond de température et l’expiration du délai déclenchent un repli de sécurité. À la prochaine mesure valide, le calcul reprend automatiquement.

## Pilotage des presets et anticipation

Dans **Paramètres → Thermostats → Presets et puissances mesurées**, associer chaque preset fixe à sa consommation stabilisée à la prise. Le thermostat n’infère jamais la puissance à partir du nom du fichier ou de la cible tuner qui peut être inactive. En mode preset, les limites d’allocation viennent de ces paliers calibrés, et non des limites en watts du tuner. Les changements manuels de preset via ChauffAssistant restent bloqués tant que le thermostat possède le mineur. Les pools courantes sont conservées lors de l’application d’un preset thermique.

Le mode tuner conserve le pilotage continu par cible en watts. Un S19 en mode preset sans calibration est bloqué pour la chauffe, mais peut toujours recevoir une pause. Un Nano avec des niveaux low/medium/high calibrés peut être régulé par ces niveaux ; sans calibration, son repli low précédent reste disponible. Low produit toujours de la chaleur et n’est jamais assimilé à une extinction physique.

La tendance intérieure utilise les mesures distinctes sur au plus 30 minutes, au minimum trois mesures et dix minutes d’historique. Un trou de plus de vingt minutes réinitialise la tendance. Une régression estime la dérive, bornée à ±2 °C/h ; l’anticipation par défaut est de 15 minutes, bornée à ±0,5 °C. La puissance demandée combine maintien des déperditions et retour proportionnel vers la consigne anticipée. Un filtre de cinq minutes amortit les petites variations. Un dépassement de deux bandes, un plafond ambiant atteint ou une mesure périmée court-circuite ce filtre.

Pour les presets, le thermostat choisit le palier le plus proche du besoin et applique une marge autour des frontières entre paliers. Il peut passer directement au palier adapté, à la hausse comme à la baisse. Le maintien de dix minutes par défaut reste applicable (au moins l’intervalle global de commande). Les pauses de sécurité et dépassements de la bande ne sont jamais retardés par ce maintien. La remontée depuis une pause commence au premier palier. Un niveau déjà actif n’est pas réappliqué ; la reprise d’un preset en pause vérifie la disponibilité du refroidissement avant d’envoyer la commande native de reprise.

L’écran expose le preset proposé/appliqué, les watts calibrés, la puissance de maintien estimée, la dérive et la température anticipée. La simulation exécute le même choix sans commande matérielle. Les simulations thermiques automatisées servent à détecter les oscillations et les régressions ; elles ne garantissent pas les performances réelles du logement. Les déperditions restent un modèle indicatif : si les conditions d’apprentissage ne sont pas réunies (notamment puissance estimée), le coefficient initial reste utilisé et la raison est affichée.
