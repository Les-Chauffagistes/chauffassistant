# Tests et publications

La CI utilise des runners GitHub hébergés : Ubuntu pour Python, le web, Zigbee et Docker, et Windows pour l’installateur natif. Elle se lance sur les push et les PR vers `main`, ainsi que manuellement. Les tests simulent les équipements. Le contrôle **CI required** agrège les trois jobs de vérification.

Les installateurs Windows et Linux sont publiés dans **Releases** après une CI réussie sur `main`. Les builds macOS sont suspendus. Voir [la distribution serveur](distribution-serveur.md).

## Conventional Commits et version commune

Préférer les fusions **Squash and merge**, avec un titre de PR conventionnel, repris pour le commit de fusion :

```text
feat(heating): add zone schedules
fix(installation): save a new house
feat(api)!: change thermostat response
docs: explain Zigbee pairing
ci: add browser checks
```

La CI vérifie le titre de PR ; sur push elle vérifie les nouveaux commits hors merges. Sur un lancement manuel, elle vérifie le dernier commit. Avec une fusion conservant plusieurs commits, tous doivent donc respecter la convention.

La base commune est `0.1.0`, dans `version.txt`, le manifeste Release Please et les packages frontend/Zigbee. Un correctif produit `0.1.1`, une fonctionnalité `0.2.0` et une rupture `1.0.0`. Les changements sans impact de version (documentation, CI, etc.) attendent une prochaine release fonctionnelle et figurent alors dans son changelog. Les versions des packages et des lockfiles sont mises à jour ensemble ; un test vérifie leur cohérence.

Après une CI réussie sur la dernière révision de `main`, Release Please crée ou actualise une PR de release contenant les versions et `CHANGELOG.md`. La CI de cette PR est explicitement déclenchée par `workflow_dispatch`, car les PR créées avec `GITHUB_TOKEN` ne déclenchent pas automatiquement les événements PR.

Après fusion de la PR de release et réussite de sa CI sur `main`, le workflow crée le tag `vX.Y.Z`, la release GitHub et y joint le paquet Python testé (`.whl`). Celui-ci nécessite Python 3.13 et ses dépendances, ainsi que le module `zigbee/` et Node pour un coordinateur natif ; l’image backend inclut ces dépendances.

Le workflow `Local server Docker images` attend une publication réussie des
installateurs `server-vX.Y.Z`, puis construit les deux images Linux amd64 depuis
la révision exacte du tag et avec la même version. Il publie le tag `X.Y.Z`, puis
met à jour `latest` après réussite des deux images si la release reste la plus
récente. Il remplace la publication Docker auparavant liée à Release Please.
Un lancement manuel peut rattraper une release existante sans reconstruire les
installateurs ; voir [le guide Docker](docker.md).

```text
ghcr.io/les-chauffagistes/chauffassistant-backend:X.Y.Z
ghcr.io/les-chauffagistes/chauffassistant-frontend:X.Y.Z
```

Les images portent la version et la révision Git dans leurs labels ; `/api/v1/health` expose ces informations côté backend. La visibilité des packages GHCR dépend des réglages GitHub de l’organisation. Aucun déploiement sur les machines de production n’est configuré.

Dans **Settings → Actions → General**, autoriser GitHub Actions à créer des pull requests. Les permissions nécessaires sont déclarées par job ; aucun PAT ni secret applicatif supplémentaire n’est requis. Une politique d’organisation peut devoir être ajustée par son administrateur pour autoriser les actions utilisées et les publications de packages. Pour des paquets GHCR existants, ajouter ce dépôt dans **Package settings → Manage Actions access** avec l’accès **Write**.

## Vérifications locales

Prérequis : Python 3.13, Node 22, npm.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
pip install --no-deps -e ./backend
ruff check --config backend/pyproject.toml backend
pytest -c backend/pyproject.toml backend/tests
node --test scripts/tests/*.test.mjs
npm ci --prefix zigbee
npm test --prefix zigbee
npm ci --prefix frontend
npm test --prefix frontend
npm run build --prefix frontend
cd frontend
npx playwright install --with-deps chromium
npm run test:e2e
```

Régénérer les captures du README depuis le scénario de test : `npm run screenshots` dans `frontend/`. Les tests utilisent le serveur Next.js standalone sur le port 4173 après `next build` ; le serveur de développement sur 5173 reste indépendant.
