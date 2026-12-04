# Pools principales

Dans **Paramètres → Pools**, activer une pool commune ou choisir une pool personnalisée par mineur. Le mode « Ne pas gérer ce mineur » laisse sa configuration intacte, même lorsqu’une pool commune existe. L’absence de pool commune laisse aussi les mineurs sans exception inchangés.

Renseigner l’URL Stratum, le worker complet et le mot de passe de pool. Les mineurs qui héritent de la configuration commune utilisent le même worker ; pour distinguer leurs workers, utiliser les exceptions individuelles. Les identifiants de l’interface web du Nano sont distincts des identifiants du worker. Ils sont configurables dans la section du mineur.

**Enregistrer les réglages** sauvegarde uniquement les préférences. **Enregistrer et appliquer** lit d’abord la configuration réelle de chaque mineur. Si l’URL, le worker et le mot de passe de la pool principale sont identiques, aucune commande d’écriture ni de redémarrage n’est envoyée. L’application est explicite, sans boucle d’envoi en arrière-plan. Les erreurs sont présentées par mineur ; une erreur n’empêche pas les autres résultats d’être affichés. Les mineurs absents ne sont pas automatiquement configurés à leur retour : relancer l’application.

Les préférences et mots de passe utilisent le stockage local chiffré existant (`devices.enc`). Les mots de passe ne sont pas renvoyés par l’API de lecture ; le marqueur `password_set` permet de conserver un secret enregistré lorsqu’un champ reste vide. Le formulaire propose aussi son effacement explicite pour la pool. L’API de configuration utilise `Cache-Control: no-store`.

## Pilotes

- **Braiins OS** : lecture GraphQL des pools configurées, puis mise à jour ciblée de la première pool activée du premier groupe (première entrée si toutes sont désactivées), seulement si elle diffère. Relecture des paramètres après écriture. Les autres groupes/pools sont conservés, ainsi que la configuration thermique et de performance. Le groupe et sa pool principale doivent déjà exister dans le firmware. La session Braiins habituelle est requise pour les modifications.
- **Avalon Nano 3S** : lecture `pools`, comparaison de l’entrée 0 et écriture documentée `setpool` pour ce seul emplacement. Sur certains firmwares, `pools` masque le mot de passe : si l’URL et le worker correspondent, l’état `unchanged_password_unverified` indique qu’aucune écriture n’a été envoyée et que le mot de passe ne peut pas être vérifié. Une modification du seul mot de passe ne peut donc pas être appliquée par cette comparaison sur ces firmwares. Si l’URL ou le worker diffère, la nouvelle configuration complète peut être envoyée. Les emplacements de secours ne sont pas modifiés. Le firmware exige un redémarrage pour activer la nouvelle pool. Par défaut, l’interface signale ce besoin sans redémarrer ; la case dédiée autorise un redémarrage uniquement après une modification de pool. Un état en attente conservé dans le pilote évite de répéter l’écriture avant le redémarrage pendant la même session backend. Après redémarrage, relancer l’application pour vérifier la pool active.

Les écritures utilisent les contrats du firmware et sont testées avec des serveurs simulés. Aucun changement de pool sur le matériel réel n’est nécessaire pour vérifier l’interface. Référence Nano : [API officielle Canaan](https://www.canaan.io/resource/api/avalon-nano-3s). Le contrat Braiins a été inspecté dans le schéma GraphQL public du S19j Pro local.

## API

- `GET /api/v1/pools` : préférences, secrets masqués.
- `PUT /api/v1/pools` : sauvegarde de `common`, `overrides` et `logins`, sans commande matériel.
- `POST /api/v1/pools/apply` : corps `{ "id": "", "reboot": false }` ; identifiant vide pour tous les mineurs, sinon application individuelle.

Les états sont `unchanged`, `unchanged_password_unverified`, `applied`, `restart_required`, `restarting`, `unmanaged`, `unsupported` et `error`. Un redémarrage envoyé ne constitue pas une confirmation de retour en ligne.
