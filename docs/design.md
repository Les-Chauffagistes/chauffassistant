# Interface ChauffAssistant

L’interface reprend le logo et l’orange des Chauffagistes, sur des fonds charbon légèrement chauds. Son rôle est de lire une installation de chauffage et d’agir sur les équipements.

## Principes

- La hiérarchie suit le logement, la pièce, la zone et le mineur. Préférer les lignes et les séparations aux cartes identiques imbriquées.
- Afficher les mesures utiles et les actions. Pas de slogan, de bandeau promotionnel, de cadran décoratif ou de jauge sans échelle utile.
- Garder température, consigne, puissance et état au premier niveau. Calibration, déperditions et explications se déplient avec des éléments `details` natifs, accessibles au clavier.
- Les erreurs et les situations nécessitant une intervention restent visibles. Les effets du pilotage réel doivent être explicites avant son activation.
- L’orange signale la chaleur, la navigation active et les actions principales. Éviter les dégradés, ombres et accents sans signification.
- Chiffres tabulaires, unités discrètes mais lisibles, libellés courts. Une valeur absente reste un tiret ; une estimation ou une somme partielle reste identifiée.
- Navigation horizontale, quatre entrées : Maisons, Thermostats, Historique et Réglages. Sur téléphone, garder les quatre entrées directement accessibles.
- Une refonte visuelle ne modifie pas les commandes matérielles ni les règles de régulation.

## Audit initial

L’ancienne interface accumulait un bandeau à slogan, un faux cadran circulaire, des groupes de cartes de même poids et de longues explications permanentes. Ces choix correspondaient mal à un outil de supervision domestique. La recherche sur les motifs d’interfaces générées a servi à les identifier, sans supposer une signature propre à un modèle : [analyse des interfaces génériques](https://better-design.com/blog/stop-ai-generated-apps-looking-generic), [motifs récurrents](https://v-1.design/blog/why-ai-built-apps-look-the-same).

La vérification visuelle utilise des données simulées dans le navigateur, sans les enregistrer dans l’installation réelle. Vérifier au minimum une vue avec des mesures, une situation vide, les réglages repliables et l’absence de débordement sur mobile.
