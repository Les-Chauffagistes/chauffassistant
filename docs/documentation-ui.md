# Interface et guide illustré

La rubrique Documentation de l’interface couvre le tableau de bord, les maisons et pièces, les thermostats, les horaires, les mineurs, les pools, les capteurs Zigbee, les courbes et l’accès cloud. Le texte explique aussi les priorités des consignes et les réglages thermiques avancés.

Les captures sont générées à partir des vrais composants avec la fixture de démonstration Playwright, sans données personnelles ni commande vers les équipements réels. Les flèches et repères numérotés sont des SVG superposés aux captures ; le texte des étapes reste disponible sous chaque image.

Pour actualiser les captures après une évolution de l’interface, depuis `frontend/` :

```sh
npm run build
UPDATE_GUIDE_SCREENSHOTS=1 npm run test:e2e -- e2e/documentation-captures.spec.ts --project=desktop
npm run build
```

Le second build intègre les images et leurs coordonnées dans le serveur autonome Next.js. Les fichiers générés se trouvent dans `frontend/public/documentation/` et `frontend/src/lib/documentation-captures.json`. Vérifier visuellement les flèches après génération ; les textes des guides sont dans `DocumentationPanel.tsx`.

Les graphiques d’historique indiquent les unités et les dates locales sur les axes. Le point le plus proche est sélectionné à la souris ou au toucher ; le curseur permet de parcourir toutes les mesures au clavier. Les mesures indisponibles sont exclues et interrompent le tracé. Le tableau et l’export CSV restent disponibles.

La version affichée dans le pied de page provient du `package.json` du frontend, afin d’éviter une copie manuelle dans les composants.
