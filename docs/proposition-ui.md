# Proposition de refonte de l’interface

Cette proposition conserve les fonctions locales et les API existantes. Elle reste à valider avant déploiement.

## Parcours

- **Maisons** : lire les températures et l’état des équipements.
- **Thermostats** : suivre les zones et ajuster le confort.
- **Historique** : consulter les mesures.
- **Réglages** : configurer, avec une navigation dédiée en trois groupes : installation, équipements et connexion.

Dans les réglages, chaque rubrique indique son objectif. L’accès cloud est séparé de l’organisation des maisons. Le bouton d’enregistrement de chaque section conserve son fonctionnement actuel ; la navigation rappelle ce principe.

## Direction visuelle

Conserver le fond sombre et l’orange de ChauffAssistant, avec des surfaces plus distinctes, une typographie agrandie, des marges plus généreuses et une rubrique active identifiée par sa bordure, son texte et un repère directionnel. Sur mobile, les catégories passent sur deux colonnes sans défilement horizontal.

## Accessibilité

Lien d’évitement vers le contenu, régions de navigation nommées, indication programmatique de la rubrique courante, focus visible, titre principal focalisé après changement de page, contrôles d’au moins 44 px de hauteur, libellés explicites conservés, prise en compte des couleurs forcées et des mouvements réduits.

Il s’agit d’améliorations ciblées, pas d’une déclaration de conformité RGAA. Un audit complet reste nécessaire : contrastes de tous les états, lecture avec NVDA/VoiceOver, zoom et espacement des textes, annonces des erreurs et mesures, graphiques et tableaux, ainsi que l’ensemble des formulaires avancés.

## Validation

Les tests de parcours utilisent des données simulées : aucune commande n’est envoyée aux mineurs ou au réseau Zigbee. Les tests couvrent notamment la navigation au clavier, l’accès cloud dans sa rubrique dédiée et l’absence de débordement dans les réglages aux dimensions mobiles testées.
