# Compte administrateur local optionnel

Au premier démarrage après installation ou mise à jour, l’interface demande de choisir entre un compte administrateur et un accès libre. Les données et les réglages existants sont conservés. Tant que ce choix n’a pas été validé, les API métier sont bloquées ; la régulation en arrière-plan continue.

- **Sans compte** : toute personne pouvant joindre le serveur peut consulter l’installation et commander les équipements.
- **Avec compte** : il faut se connecter pour consulter les données, utiliser les commandes et ouvrir les flux de capteurs. Il existe un seul administrateur, sans inscription publique ni gestion de rôles.

Dans **Réglages → Accès local**, on peut créer le compte après avoir choisi l’accès libre, changer le mot de passe ou désactiver la protection. Le changement et la désactivation demandent le mot de passe actuel. Un changement de mot de passe déconnecte les autres sessions.

L’identifiant comporte entre 3 et 64 lettres, chiffres ou caractères `._@-`. Le mot de passe comporte entre 12 et 256 caractères. Il est haché avec scrypt et un sel aléatoire ; aucun mot de passe en clair n’est enregistré. Le fichier `STATE_DIR/local-auth.json` est écrit de façon atomique avec les permissions privées du stockage local.

Les sessions sont aléatoires, conservées uniquement en mémoire et transmises par cookie HttpOnly/SameSite Strict. Elles expirent après 8 heures ; un redémarrage du serveur déconnecte tous les navigateurs. La déconnexion invalide la session côté serveur. Les tentatives de connexion sont limitées. Sur un accès HTTPS, le cookie utilise Secure. Le serveur local peut continuer à fonctionner sur HTTP : pour protéger aussi le transport du mot de passe sur le réseau, utiliser HTTPS ou un VPN de confiance.

Les requêtes d’écriture protégées et celles de gestion du compte doivent être en JSON ; une origine navigateur différente est refusée. Les clients API natifs peuvent envoyer des requêtes JSON sans Origin et doivent conserver le cookie de connexion. L’application mobile actuelle n’a pas encore de formulaire pour ce nouveau compte : l’accès à une instance protégée nécessite pour l’instant l’interface web. Les API de santé et l’état public du mode d’authentification restent accessibles sans session, sans donner les données de l’installation.

Le compte local est indépendant des comptes Chauffagistes utilisés par le cloud. Pour éviter un contournement, le relais cloud est refusé lorsque le compte local est activé. Il faut définir un mécanisme explicite d’association des identités avant de réactiver le pilotage cloud dans ce mode.

## API

- `GET /api/v1/auth/status` : choix effectué, protection activée et état de la session.
- `POST /api/v1/auth/setup` : premier choix `{enabled, username?, password?}`, une seule fois.
- `POST /api/v1/auth/login` : connexion `{username, password}`.
- `POST /api/v1/auth/logout` : invalide la session courante.
- `POST /api/v1/auth/account` : crée le compte lorsque l’accès est libre.
- `PUT /api/v1/auth/account` : change le mot de passe `{current_password, password}`.
- `DELETE /api/v1/auth/account` : revient à l’accès libre `{current_password}`.

Les réponses ne contiennent jamais le hachage, le sel ou le jeton de session dans le JSON. Les événements d’authentification et les commandes refusées sont audités sans leurs mots de passe ni leurs cookies.

## Mot de passe oublié

Il n’y a pas de récupération par e-mail. Avec un accès administrateur au système qui héberge le serveur : arrêter ChauffAssistant, sauvegarder puis renommer uniquement `STATE_DIR/local-auth.json`, et redémarrer. Le choix du premier démarrage réapparaît. Ne pas supprimer les autres fichiers de configuration ni les clés des équipements. Réaliser cette opération sur un réseau de confiance, puis recréer immédiatement le compte. Une configuration d’authentification illisible ou invalide bloque le démarrage au lieu de rouvrir silencieusement l’accès.
