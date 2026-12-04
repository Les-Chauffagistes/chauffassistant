# Diagnostic du S9 — boucle de redémarrage de BOSminer

Lecture effectuée le 6 octobre 2026 sur `192.168.1.87`, Braiins OS+ 22.08.1. Aucun réglage matériel n’a été modifié pendant ce diagnostic. Une session temporaire a été ouverte dans ChauffAssistant avec les identifiants fournis ; aucun mot de passe n’est conservé dans ce document ou dans le dépôt.

## Résultat établi par les journaux

Le processus BOSminer s’arrête à répétition sur :

```text
Monitor: Shutdown: not enough fans (0 < 2)
HALT reason: Shutdown: not enough fans (0 < 2)
```

Les tentatives de redémarrage sont espacées d’environ 6–7 secondes dans l’extrait observé. L’uptime du système continue : le contrôleur ne redémarre pas à chaque arrêt du moteur.

Braiins détecte initialement deux entrées vers 1 400 tr/min (`FAN autoconfig: [1.4K 1.4K 0 0]`), puis le monitor voit `0 0 0 0`. Un arrêt est observé alors que les cartes actives sont vers 34–41 °C ; la cause enregistrée est la surveillance des ventilateurs, pas un dépassement de température.

Configuration lue :

- Tuner activé, cible de puissance 500 W.
- Ventilation automatique : mode enregistré `null`, valeur par défaut déclarée par le firmware `AUTO`.
- Mode tuner enregistré `null`, défaut déclaré `POWER_TARGET`.
- Température cible 79 °C, seuil chaud 80 °C, seuil dangereux 90 °C.
- Minimum de deux ventilateurs, immersion désactivée.
- Ventilateurs remplacés par des Noctua 4 broches, selon l’utilisateur. Référence exacte et câblage non confirmés.

## Ce qui reste à distinguer

La commande PWM peut arrêter les ventilateurs ou empêcher leur démarrage ; le retour tachymétrique peut aussi être perdu alors qu’ils tournent. Un adaptateur, une alimentation inadaptée ou un problème de compatibilité peuvent produire ces symptômes. Les journaux seuls ne permettent pas de choisir entre ces causes.

Il faut observer si les deux ventilateurs s’arrêtent réellement lors du passage en AUTO. Si les ventilateurs tournent mais les RPM restent nuls, vérifier leur retour tachymétrique et le câblage. S’ils s’arrêtent, vérifier le comportement PWM et la référence/tension exacte du modèle. Une comparaison avec les ventilateurs d’origine aide à isoler le défaut. Effectuer les vérifications des branchements machine hors tension.

Ne pas supprimer le contrôle de présence des ventilateurs ou activer l’immersion pour contourner cette erreur sur une machine refroidie à l’air.

Sources fabricant : [erreurs de ventilation Braiins](https://academy.braiins.com/braiins-os/technical-resources), [spécifications PWM et tachymètre Noctua](https://noctua.at/pub/media/wysiwyg/Noctua_PWM_specifications_white_paper.pdf).

## Correction dans ChauffAssistant

Les modes non spécifiés sont maintenant résolus depuis `metadata.tempControl.modeDefault` et `metadata.autotuning.modeDefault`, sans inventer de défaut si les métadonnées sont absentes. `fan_auto_verified` reste faux si l’API courante ne confirme pas le mode automatique ; le lancement et l’application de puissance restent bloqués. Les limites thermiques et le minimum de ventilateurs sont inchangés.

## Vérification SSH complémentaire

Lecture SSH effectuée le 6 octobre 2026, sans écriture sur le mineur. `/etc/bosminer.toml` confirme ventilation AUTO implicite, deux ventilateurs minimum, cible 500 W et DPS désormais activé avec pas de 50 W, minimum 300 W et arrêt au minimum. Le délai de refroidissement n’est pas explicitement enregistré dans le fichier.

Le script `/etc/init.d/bosminer` configure `procd_set_param respawn 3600 5 0` : le superviseur relance le processus après les échecs avec un délai de cinq secondes. Le journal interne `/var/log/bosminer/bosminer.log` confirme des cycles détectant initialement environ 1 400–1 500 tr/min sur deux entrées, puis arrêtant le moteur sur `0 < 2`, parfois `1 < 2` avec une seule lecture de 60 tr/min. Le défaut est donc également présent dans BOSminer, indépendamment de l’affichage web.

La configuration effective du monitor annonce `min_fan_rpm: 0` : le problème observé n’est pas une exigence de RPM minimum excessivement haute. Le monitor ne reçoit plus assez de lectures RPM positives. Certains arrêts surviennent environ 1,35 seconde après l’autoconfiguration des ventilateurs, avant toute chauffe importante. L’uptime du système continue au cours de plusieurs cycles de minage, mais le système a aussi été redémarré entre les observations précédentes.

Les répertoires `/sys/class/hwmon` et `/sys/class/pwm` sont vides : aucun compteur indépendant exposé via ces interfaces ne permet de départager à distance un défaut du tachymètre/câblage et une incompatibilité de lecture/commande du firmware. Les symptômes orientent vers la chaîne tachymètre/PWM des ventilateurs remplacés ; un défaut matériel précis ou un bug firmware ne sont pas prouvés.

Le prochain test discriminant consiste à comparer avec les ventilateurs d’origine ou avec une liaison directe connue correcte, après arrêt et mise hors tension pour les branchements. Si le défaut suit un ventilateur ou son adaptateur, cette branche est en cause ; s’il persiste sur la même prise avec un ventilateur connu fonctionnel, examiner la prise/carte et le firmware. Les protections n’ont pas été contournées.
