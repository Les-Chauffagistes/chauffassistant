import { useState } from "react";
import { Icon } from "./Icon";
import captures from "../lib/documentation-captures.json";
const guides = [
  {
    id: "overview",
    title: "Lire le tableau de bord",
    icon: "Maisons",
    intro:
      "La vue Maisons rassemble les températures et les équipements pièce par pièce. Sur smartphone, utilisez la barre du bas pour changer de vue.",
    steps: [
      "Les indicateurs résument la puissance de chauffage, le débit de minage et les équipements disponibles. Une puissance estimée est signalée comme telle.",
      "Dans chaque pièce, consultez la température du capteur et les équipements qui lui sont attribués. Une mesure absente s’affiche avec un tiret.",
      "Sélectionnez un équipement pour ouvrir son historique. Pour une prise compatible, les boutons Allumer et Éteindre agissent directement sur l’alimentation.",
    ],
    note: "Une température affichée est une mesure ; elle ne correspond pas nécessairement à la consigne demandée.",
  },
  {
    id: "organization",
    title: "Organiser maisons et pièces",
    icon: "Maisons et pièces",
    intro:
      "Dans Réglages → Maisons et pièces, reproduisez l’organisation de votre logement avant de configurer les zones de chauffage.",
    steps: [
      "Ajoutez une maison, puis créez ses pièces en choisissant la maison correspondante.",
      "Attribuez chaque mineur et chaque capteur à une pièce. Cette attribution organise l’affichage et permet de constituer les zones.",
      "Terminez avec Enregistrer l’organisation. Les ajouts et les modifications de cette page restent un brouillon jusqu’à cet enregistrement.",
    ],
    note: "La suppression d’une pièce retire ses attributions. Vérifiez ensuite les zones de chauffage concernées.",
  },
  {
    id: "thermostats",
    title: "Comprendre les thermostats",
    icon: "Thermostats",
    intro:
      "La vue Thermostats distingue la température mesurée, la consigne et la décision de régulation pour chaque zone.",
    steps: [
      "Vérifiez la consigne de référence et le mode de fonctionnement. En simulation, les décisions sont calculées sans envoyer de commandes de régulation.",
      "Lisez l’état de la zone : en chauffe, à température, en pause ou en sécurité. Le capteur de référence sert à mesurer sa température.",
      "Ouvrez Mesures et calcul pour comprendre le besoin thermique, les mesures et les décisions. Un tiret indique une valeur indisponible.",
    ],
    note: "En pilotage actif, le thermostat demande l’arrêt quand la mesure de référence dépasse le délai configuré (15 minutes par défaut). Si un délai plus long est configuré, il peut conserver le réglage en cours pendant l’attente. La régulation reprend dès la réception d’une mesure valide.",
  },
  {
    id: "schedule",
    title: "Régler les températures et les horaires",
    icon: "Thermostats",
    intro:
      "Dans Réglages → Thermostats, définissez les zones, leur capteur de référence et les consignes. Commencez en simulation pour observer les décisions.",
    steps: [
      "Configurez la consigne générale et le mode de régulation. Associez aux zones les pièces et le capteur de référence appropriés.",
      "Ajoutez des plages horaires avec une heure de début, une heure de fin et une température. Exemple : 22:00 → 06:00 à 18 °C. Cette plage traverse minuit.",
      "Enregistrez la régulation après vos modifications. Priorité : plage de la zone, puis consigne locale fixe si renseignée, puis plage générale, puis consigne générale. Une consigne locale fixe prend donc le dessus sur les horaires généraux.",
    ],
    note: "Les horaires utilisent le fuseau configuré, Europe/Paris par défaut. Évitez les plages qui se chevauchent. Une consigne n’implique pas une variation immédiate de la température ambiante.",
  },
  {
    id: "miners",
    title: "Connecter et piloter les mineurs",
    icon: "Mineurs",
    intro:
      "Dans Réglages → Mineurs, retrouvez les équipements compatibles détectés sur votre réseau local.",
    steps: [
      "Relancez la recherche réseau si un mineur vient d’être connecté. Vérifiez son alimentation et son réseau s’il n’apparaît pas.",
      "Consultez son état et les commandes proposées. Les possibilités varient selon le modèle, le firmware et l’authentification.",
      "Les commandes de démarrage, d’arrêt et de puissance modifient le fonctionnement réel du mineur. Vérifiez la cible et son mode de contrôle avant d’agir.",
    ],
    note: "Vous pouvez créer et modifier les presets sous thermostat. Enregistrer un preset utilisé par un mineur en fonctionnement redémarre BOSminer pour appliquer la modification.",
  },
  {
    id: "pools",
    title: "Configurer les pools de minage",
    icon: "Pools",
    intro:
      "Dans Réglages → Pools, préparez une configuration commune et, si nécessaire, des exceptions par mineur.",
    steps: [
      "Renseignez les serveurs de pool et les identifiants attendus par votre pool. Vérifiez les adresses et le nom du worker.",
      "Utilisez une configuration particulière lorsqu’un mineur doit déroger aux réglages communs.",
      "Enregistrez, puis appliquez explicitement la configuration aux mineurs voulus. Consultez le résultat de chaque application ; certains équipements peuvent nécessiter un redémarrage.",
    ],
    note: "Enregistrer une configuration et l’envoyer aux équipements sont deux actions distinctes. Ne partagez pas de captures contenant vos identifiants.",
  },
  {
    id: "sensors",
    title: "Associer un capteur Zigbee",
    icon: "Capteurs",
    intro:
      "Dans Réglages → Capteurs, choisissez entre un dongle Zigbee dédié et un réseau existant. Plusieurs sources peuvent cohabiter.",
    steps: [
      "Dans Ajouter une source de capteurs, choisissez Réseau Zigbee dédié. Sélectionnez votre dongle USB, vérifiez sa connexion, puis autorisez l’appairage pendant 60 secondes avant d’associer les capteurs. Le canal et les appareils déjà configurés sont conservés.",
      "Pendant la fenêtre d’appairage, mettez le capteur en mode association selon sa notice. Attendez son apparition dans Capteurs de l’installation et vérifiez sa première mesure.",
      "Renommez les capteurs pour les reconnaître, puis attribuez-les à une pièce dans Maisons et pièces. Un capteur de température peut ensuite servir de référence à une zone.",
    ],
    note: "Le réseau dédié conserve son canal et ses associations. Les mesures externes anciennes ou hors ligne ne sont pas utilisées pour chauffer. Renommer un capteur externe ne modifie que son nom dans ChauffAssistant.",
  },
  {
    id: "history",
    title: "Explorer les courbes et exporter",
    icon: "Historique",
    intro:
      "Dans Historique, choisissez un équipement et une mesure pour afficher sa courbe. Sans équipement sélectionné, le tableau regroupe les événements.",
    steps: [
      "Filtrez la période, le type d’équipement, la maison et la pièce. Sélectionnez ensuite la mesure : température, puissance, énergie ou autre donnée disponible.",
      "L’axe horizontal indique la date et l’heure locales ; l’axe vertical indique la valeur et son unité. Survolez ou touchez la courbe pour lire le point le plus proche. Au clavier, utilisez le curseur et les flèches.",
      "Sur smartphone, faites glisser la courbe et le tableau horizontalement. Utilisez Exporter en CSV pour télécharger les relevés filtrés.",
    ],
    note: "Les interruptions de courbe signalent des mesures manquantes, périmées ou trop espacées. Les données historiques locales sont conservées sur une fenêtre de 30 jours.",
  },
  {
    id: "external",
    title: "Importer un réseau existant",
    icon: "Capteurs",
    intro:
      "Vous avez déjà une passerelle ou une autre installation ChauffAssistant ? Gardez vos capteurs associés au réseau d’origine.",
    steps: [
      "Dans Réglages → Capteurs, choisissez Ajouter une source de capteurs puis Réseau existant. Donnez un nom à la source et sélectionnez la méthode de connexion.",
      "Pour Zigbee2MQTT, renseignez l’adresse du serveur MQTT, le port, les identifiants et le préfixe utilisé par la source. Pour une passerelle web, indiquez son adresse et les informations d’accès demandées.",
      "Testez la connexion, puis enregistrez la source. Lancez Tester et découvrir, sélectionnez les capteurs, choisissez leur pièce et importez-les. Vérifiez la date de la première mesure avant de choisir un capteur de référence.",
    ],
    note: "Une connexion réussie confirme que le service répond. Il faut encore recevoir et importer une mesure pour pouvoir l’utiliser.",
  },
  {
    id: "account",
    title: "Protéger l’accès local",
    icon: "Accès local",
    intro:
      "Au premier démarrage, vous pouvez créer un compte administrateur unique ou laisser l’accès libre. Sans compte, toute personne qui peut joindre le serveur peut aussi piloter vos équipements.",
    steps: [
      "Pour ajouter le compte plus tard, ouvrez Réglages → Accès local. Saisissez un identifiant de 3 à 64 caractères.",
      "Choisissez un mot de passe d’au moins 12 caractères, confirmez-le et conservez-le dans votre gestionnaire de mots de passe.",
      "Sélectionnez Activer le compte administrateur. Pour changer ensuite le mot de passe, revenez ici et saisissez le mot de passe actuel avant le nouveau.",
    ],
    note: "Désactiver la protection rend de nouveau la consultation et les commandes accessibles à toute personne qui peut joindre le serveur.",
  },
  {
    id: "updates",
    title: "Vérifier et installer une version",
    icon: "Mises à jour",
    intro:
      "La recherche et l’installation sont deux actions distinctes. Prévoyez une brève interruption du service pendant le redémarrage.",
    steps: [
      "Dans Réglages → Mises à jour, relevez la version installée et le canal de publication. La version affichée en bas de page ouvre les notes de la version.",
      "Cliquez sur Rechercher une mise à jour. Comparez la version proposée à la version installée. Cette vérification ne lance aucune installation.",
      "Pour un paquet compatible, ouvrez l’application directement sur la machine qui héberge ChauffAssistant via localhost. Choisissez Installer et redémarrer puis confirmez. Après reconnexion, contrôlez la version, les capteurs et les zones.",
    ],
    note: "Avec Docker, mettez à jour l’image puis recréez le conteneur en conservant ses volumes et ses paramètres. Le bouton d’installation est réservé aux installations gérées compatibles.",
  },
];
const advanced: Record<string, { title: string; text: string }[]> = {
  overview: [
    {
      title: "Première installation",
      text: "Commencez par Maisons et pièces. Ajoutez vos mineurs et vos capteurs, puis affectez-les aux pièces. Créez ensuite une zone dans Réglages → Thermostats et observez les décisions en simulation avant d’activer le pilotage.",
    },
    {
      title: "Que signifient les quatre indicateurs ?",
      text: "Chauffage additionne les puissances disponibles des mineurs en ligne. Minage indique leur débit en milliers de milliards de calculs par seconde (TH/s). Les deux compteurs comparent mineurs en ligne et capteurs à jour au total enregistré.",
    },
    {
      title: "Courbe et raccourcis",
      text: "Sélectionnez une sonde puis 6 h, 24 h ou 7 jours. Sur téléphone, la courbe suit les pièces. Les boutons − et + préparent une variation de 0,5 °C de la base. Vérifiez les pièces concernées dans la fenêtre puis enregistrez ou annulez.",
    },
    {
      title: "Prises et puissance réelle",
      text: "Une prise de mesure compatible peut afficher les watts, l’énergie cumulée, la tension et le courant. Allumer ou éteindre une prise n’est pas la même action que démarrer ou arrêter le minage.",
    },
  ],
  organization: [
    {
      title: "Maison, pièce ou zone ?",
      text: "Une maison regroupe des pièces. Une pièce situe les appareils. Une zone regroupe les pièces qui suivent le même thermostat. Par exemple, un séjour et une cuisine ouverte peuvent suivre la même sonde. Créez une zone séparée si le bureau doit suivre un autre horaire.",
    },
  ],
  thermostats: [
    {
      title:
        "Pourquoi la pièce et le thermostat affichent-ils des valeurs différentes ?",
      text: "Maisons affiche la moyenne des sondes disponibles dans une pièce. Thermostats utilise le capteur de référence de la zone, appelé master. La consigne active est la température visée. La base est la valeur utilisée hors des plages prioritaires.",
    },
    {
      title: "Puissance actuelle, besoin et prévision",
      text: "La puissance actuelle provient des mineurs. Le besoin est une estimation de la puissance nécessaire. Le maintien compense les pertes. La tendance en °C/h indique si la pièce se réchauffe ou refroidit. La prévision estime sa température à l’horizon indiqué.",
    },
    {
      title: "Pourquoi un mineur attend-il ?",
      text: "Le thermostat tient compte des paliers disponibles et du délai entre commandes. Un besoin élevé peut faire sauter plusieurs paliers. Une décision proposée en simulation ne modifie pas le mineur. Consultez la ligne de chaque équipement pour vérifier le résultat.",
    },
    {
      title: "États et décisions",
      text: "Simulation : décisions proposées uniquement. En chauffe : le système demande de la puissance. À température : maintien autour de la consigne. En attente du capteur : le calcul est suspendu car la température est ancienne. Le délai affiché concerne la sonde de la zone. La ligne En minage indique le débit réellement rapporté par le mineur. En pause : zone ou régulation désactivée. Sécurité : une condition bloque le pilotage. Les décisions par mineur indiquent si la commande est appliquée, stable, temporisée, en erreur ou bloquée.",
    },
    {
      title: "Météo et apprentissage",
      text: "Le besoin thermique dépend du logement, de la température extérieure et des caractéristiques des pièces. L’apprentissage peut rester suspendu si la puissance n’est qu’estimée ou si les mesures manquent ; consultez le motif affiché.",
    },
  ],
  schedule: [
    {
      title: "La zone refuse de s’activer",
      text: "Indiquez une surface positive pour chaque pièce de la zone. Toutes doivent appartenir au même logement et aucune à une autre zone. Affectez la sonde à une de ces pièces. Si plusieurs capteurs sont présents, choisissez explicitement la sonde de température comme master.",
    },
    {
      title: "Une plage horaire est refusée",
      text: "Choisissez des heures de début et de fin différentes. Deux plages du même programme peuvent se toucher, mais pas se chevaucher, même après minuit. Chaque programme accepte 48 plages au maximum. La cible doit rester entre 5 et 26 °C et strictement sous le plafond de température.",
    },
    {
      title: "Que change une hystérésis de 0,3 °C ?",
      text: "Avec une cible de 20 °C, un besoin positif peut faire apparaître En chauffe sous 19,7 °C. À partir de 20,6 °C, la régulation ramène le besoin à zéro. Entre ces seuils, elle peut maintenir de la puissance pour compenser les pertes. Le plafond de température reste une limite séparée.",
    },
    {
      title: "Surface, isolation et autres chauffages",
      text: "La surface et la hauteur décrivent le volume à chauffer. L’isolation influe sur les pertes estimées. L’inertie décrit la quantité de chaleur que la pièce peut stocker. Si un autre chauffage fournit une puissance connue, renseignez-la pour que le modèle en tienne compte. La météo nécessite une localisation.",
    },
    {
      title: "Exemple de nuit à 18 °C",
      text: "Dans Thermostats, ouvrez Programmation sur la zone. Indiquez 20 °C hors programmation, ajoutez une plage de 22 h à 6 h à 18 °C puis enregistrez. À 21 h 59 la base vaut 20 °C. À 22 h la cible passe à 18 °C. À 6 h elle revient à 20 °C. Modifier la base à minuit ne change pas la plage en cours.",
    },
    {
      title: "Comment régler les délais ?",
      text: "L’intervalle minimum espace les commandes. Le temps minimum entre presets limite les changements de profil. Ces deux valeurs sont en secondes. L’horizon de retour indique en combien de minutes le modèle cherche à rattraper l’écart. L’anticipation indique jusqu’où il projette la tendance.",
    },
    {
      title: "Limites et temporisation",
      text: "L’hystérésis évite de commuter autour d’une température unique. La température maximale sert de limite de sécurité. L’intervalle de régulation et la durée de maintien des presets limitent les changements trop fréquents. La reprise et l’anticipation modulent les décisions de chauffage.",
    },
    {
      title: "Presets et puissances mesurées",
      text: "Chargez les presets du mineur, puis associez chaque palier utilisé à sa puissance réellement mesurée en watts. Ces paliers permettent à la régulation de choisir un niveau adapté. Une valeur inventée fausserait le calcul thermique.",
    },
    {
      title: "Logements, pièces et zones",
      text: "Renseignez le type de logement, l’isolation et, si souhaité, la localisation pour la météo. Pour les pièces, indiquez surface, hauteur, chauffage complémentaire et inertie. Une pièce ne peut appartenir qu’à une zone ; choisissez ensuite le capteur master et activez la zone. Une référence automatique est possible lorsqu’un seul capteur convient.",
    },
    {
      title: "Pourquoi ma plage ne change pas la consigne ?",
      text: "Vérifiez l’enregistrement, le fuseau horaire et la priorité des consignes. Une consigne locale fixe masque les plages générales : laissez-la vide si la zone doit suivre le programme général. La plage d’une zone reste prioritaire lorsqu’elle est active.",
    },
  ],
  miners: [
    {
      title: "Créer, modifier et supprimer un preset",
      text: "Un preset est un profil de fonctionnement enregistré sur un mineur compatible. Chargez la liste, sélectionnez un profil puis ouvrez l’éditeur. Vérifiez le nom avant d’enregistrer. Pour supprimer un profil, il doit être inactif et le pilotage manuel doit être disponible. La suppression demande confirmation.",
    },
    {
      title: "Pourquoi les commandes sont-elles grisées ?",
      text: "Vérifiez la connexion, les droits du firmware et la zone qui commande le mineur. Le thermostat peut garder la main sur le démarrage et le choix du profil tout en permettant de préparer des presets. Modifier un profil actif peut interrompre brièvement le minage.",
    },
    {
      title: "Presets, puissance et ventilation",
      text: "Selon les capacités annoncées, la fiche propose une consigne de puissance, le démarrage ou l’arrêt, une ventilation automatique ou manuelle et des presets de performance. Les options non prises en charge restent indisponibles. Le contrôle manuel et la régulation ont des objectifs distincts : vérifiez quel mode pilote le mineur.",
    },
    {
      title: "Identifiants",
      text: "L’authentification sert à autoriser certaines commandes auprès du firmware du mineur. Elle est distincte du compte cloud Chauffagistes et des identifiants du pool.",
    },
  ],
  pools: [
    {
      title: "Quel choix pour chaque mineur ?",
      text: "Pool commune reprend les réglages partagés. Pool personnalisée utilise une destination propre au mineur. Ne pas gérer exclut cet appareil des envois. Le worker est le nom qui identifie votre mineur auprès du pool. Sur un Avalon, les identifiants web donnent accès à l’appareil.",
    },
    {
      title: "Tester sur un seul appareil",
      text: "Sélectionnez Appliquer à côté du nom du mineur et vérifiez le résultat. Redémarrer si nécessaire autorise une interruption du minage. Utilisez Enregistrer et appliquer à tous une fois la configuration validée.",
    },
    {
      title: "Commun, exceptions et application",
      text: "Les réglages communs servent de base. Une exception par mineur remplace cette base pour cet équipement. Vérifiez le retour d’application pour chaque mineur avant de conclure que la configuration est active.",
    },
  ],
  sensors: [
    {
      title: "Partager le dongle ou importer une sonde ?",
      text: "Le partage MQTT diffuse les mesures de votre dongle vers une autre application. Réseau existant fait le trajet inverse et importe des valeurs. Le partage reste facultatif. Pour relier deux serveurs, consultez le chapitre Importer un réseau existant.",
    },
    {
      title: "État et fraîcheur",
      text: "À jour signifie que les relevés sont récents. Obsolète indique un relevé trop ancien ; hors ligne indique une absence de connexion. Vérifiez la pile, la portée et l’appairage. Renommer un capteur ne change pas son identifiant ni son historique.",
    },
    {
      title: "Réglages du coordinateur",
      text: "Le pilote, le débit série et le contrôle de flux dépendent du dongle. La puissance radio est exprimée en dBm ; certaines options, comme la LED, dépendent du pilote. Conservez les valeurs adaptées à votre matériel si vous n’avez pas besoin de les modifier.",
    },
  ],
  history: [
    {
      title: "Combien ai-je consommé ?",
      text: "La puissance en W décrit un instant. À puissance constante, un mineur à 500 W pendant deux heures consomme 1 kWh. Pour connaître la consommation sur une période avec une prise qui cumule les kWh, soustrayez le relevé de départ à celui de fin, à condition que le compteur ne se soit pas réinitialisé.",
    },
    {
      title: "Données et unités",
      text: "Température : °C ; puissance et besoin thermique : W ; débit de minage : TH/s ; énergie cumulée : kWh ; tension : V ; courant : A ; humidité et batterie : %. Une énergie cumulée n’est pas une puissance instantanée. Le CSV contient les relevés et événements de la sélection.",
    },
  ],
  external: [
    {
      title: "Relier deux installations ChauffAssistant",
      text: "Sur la machine reliée au dongle, activez Partager les mesures du dongle via MQTT et définissez un mot de passe. Sur la seconde, choisissez Zigbee2MQTT. Indiquez l’adresse IP de la première machine, le port configuré (1883 par défaut), l’utilisateur capteurs, ce mot de passe et le préfixe chauffassistant/zigbee. Les mesures sont accessibles en lecture seule.",
    },
    {
      title: "MQTT générique ou Zigbee2MQTT ?",
      text: "Un broker est le serveur qui distribue les messages. Un topic est le chemin d’une mesure. Zigbee2MQTT fournit un inventaire automatique. Avec MQTT générique, précisez le topic et le champ contenant la valeur. Par exemple, pour un message contenant une propriété temperature, sélectionnez ce champ pour lire les degrés.",
    },
    {
      title: "Home Assistant, deCONZ ou HTTP",
      text: "Utilisez le connecteur correspondant au service qui détient les mesures. Home Assistant utilise un jeton, deCONZ une clé d’API. Pour HTTP, contrôlez l’adresse et les champs de la réponse dans l’aperçu. Vérifiez que la température correspond bien à celle affichée à la source.",
    },
  ],
  account: [
    {
      title: "Qui doit se connecter ?",
      text: "Le compte protège cette installation. La session expire après huit heures ou au redémarrage. Le mot de passe local est indépendant de ceux du mineur, du pool et du partage MQTT.",
    },
    {
      title: "Pourquoi l’accès à distance est-il grisé ?",
      text: "Cette fonction est en développement. Sur le réseau de la maison, ouvrez l’adresse de ChauffAssistant sur votre téléphone. Aucune association à distance n’est disponible dans cette version.",
    },
  ],
  updates: [
    {
      title: "Disponibilité du chauffage",
      text: "Laissez la machine et le service en marche jour et nuit. Vous pouvez fermer le navigateur. Une mise en veille de la machine, une VM arrêtée ou un conteneur suspendu interrompt la régulation. Vérifiez aussi le démarrage du service après une coupure.",
    },
  ],
};
const troubleshooting: Record<string, string> = {
  overview:
    "Une pièce affiche un tiret ? Vérifiez si un capteur de température en ligne lui est attribué. Une prise qui mesure la puissance ne fournit pas forcément la température ambiante.",
  organization:
    "Un équipement manque dans une pièce ? Cherchez-le parmi les équipements non affectés, vérifiez la maison sélectionnée puis enregistrez l’organisation. Revenez dans Maisons pour contrôler son emplacement.",
  thermostats:
    "La zone indique « Master absent ou mesure périmée » ? Identifiez la sonde dans Mesures et calcul. Vérifiez son dernier relevé dans Capteurs, puis sa pile et les relais Zigbee alimentés. Attendez une mesure récente et vérifiez la décision du mineur. Un arrêt demandé reste à confirmer sur l’équipement.",
  schedule:
    "À 22 h la consigne reste à 20 °C ? Vérifiez le fuseau, l’enregistrement et les plages de la zone. Si les 18 °C sont programmés au niveau général, effacez la consigne locale fixe pour que la zone hérite des horaires généraux.",
  miners:
    "La recherche ne trouve rien ? Vérifiez l’adresse IP du mineur depuis la machine qui héberge ChauffAssistant. Utilisez Rechercher par adresse IP ou réseau. Si la recherche est déjà en cours, suivez sa progression avant de recommencer.",
  pools:
    "Le mineur reste sur l’ancien pool ? Vérifiez son exception individuelle, le résultat de l’envoi et les identifiants du worker. Contrôlez ensuite le pool actif sur le mineur.",
  sensors:
    "Plusieurs capteurs ont disparu après une coupure ? Vérifiez le dongle puis les relais secteur. Réveillez une sonde selon sa notice et surveillez la date du relevé. Évitez de supprimer le réseau ou les associations pendant le diagnostic.",
  external:
    "La liste reste vide ? Vérifiez le préfixe, les droits de lecture et la dernière émission. Réveillez le capteur puis relancez la découverte. Vérifiez aussi si la mesure a déjà été importée.",
  history:
    "Courbe vide ? Choisissez un seul équipement, une mesure qu’il produit et une période plus large. Comparez le tableau aux dates de la courbe. Un trou n’indique pas une consommation nulle.",
  account:
    "Après un redémarrage, reconnectez-vous avec le compte de cette installation. Si la page ne charge pas du tout, vérifiez l’adresse du serveur et sa disponibilité avant de modifier le compte.",
  updates:
    "Bouton grisé ? Vérifiez qu’une nouvelle version a été trouvée depuis cette page, que vous êtes sur localhost et que l’installation accepte les mises à jour signées. Si une installation est déjà lancée, attendez son résultat.",
};
const normalize = (value: string) =>
  value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
export function DocumentationPanel() {
  const [selected, setSelected] = useState("overview");
  const [query, search] = useState("");
  const [zoom, enlarge] = useState(false);
  const terms = normalize(query.trim()).split(/\s+/);
  const results = guides.filter((g) => {
    const body = normalize(
      [
        g.title,
        g.intro,
        ...g.steps,
        g.note,
        ...advanced[g.id].flatMap((t) => [t.title, t.text]),
        troubleshooting[g.id],
      ].join(" "),
    );
    return terms.every((term) => body.includes(term));
  });
  function go(id: string) {
    setSelected(id);
    enlarge(false);
    requestAnimationFrame(() => {
      const heading = document.getElementById("guide-title");
      heading?.focus({ preventScroll: true });
      heading?.scrollIntoView({ block: "start" });
    });
  }
  const guide = guides.find((g) => g.id === selected)!;
  const capture = (
    captures as Record<
      string,
      { width: number; height: number; markers: { x: number; y: number }[] }
    >
  )[guide.id];
  return (
    <div className="documentation-layout">
      <nav className="guide-nav" aria-label="Chapitres de documentation">
        <p className="eyebrow">Guide d’utilisation</p>
        <label className="guide-search">
          Rechercher dans le guide
          <input
            id="guide-search"
            type="search"
            value={query}
            onChange={(e) => search(e.target.value)}
            placeholder="Consigne, MQTT…"
          />
        </label>
        {query && (
          <p role="status">
            {results.length
              ? results.length + " chapitre(s)"
              : "Aucun résultat. Essayez un autre mot."}
          </p>
        )}
        {results.map((g) => (
          <button
            key={g.id}
            aria-current={selected === g.id ? "true" : undefined}
            onClick={() => go(g.id)}
          >
            <Icon name={g.icon} />
            <span>{g.title}</span>
          </button>
        ))}
      </nav>
      <article
        key={guide.id}
        className="guide-article"
        aria-labelledby="guide-title"
      >
        <button
          className="outline guide-return"
          onClick={() => {
            search("");
            document.getElementById("guide-search")?.focus();
          }}
        >
          Tous les chapitres
        </button>
        <h2 id="guide-title" tabIndex={-1}>
          <Icon name={guide.icon} />
          {guide.title}
        </h2>
        <p className="guide-lead">{guide.intro}</p>
        <ol className="guide-steps">
          {guide.steps.map((step, i) => (
            <li key={step}>
              <span className="step-number" aria-hidden="true">
                {i + 1}
              </span>
              <p>{step}</p>
            </li>
          ))}
        </ol>
        <aside className="guide-note">
          <strong>À retenir</strong>
          <p>{guide.note}</p>
        </aside>
        {capture && (
          <figure className="guide-figure">
            <button
              className="outline"
              aria-pressed={zoom}
              onClick={() => enlarge(!zoom)}
            >
              {zoom ? "Réduire la capture" : "Agrandir la capture"}
            </button>
            <div
              className={"guide-scroll" + (zoom ? " enlarged" : "")}
              tabIndex={0}
              role="region"
              aria-label="Capture annotée, défilement horizontal et vertical"
            >
              <div className="annotated-capture">
                <img
                  src={`/documentation/${guide.id}.png`}
                  alt={`Exemple de l’écran : ${guide.title}. Les repères numérotés sont expliqués au-dessus de l’image.`}
                  width={capture.width}
                  height={capture.height}
                />
                <svg
                  viewBox={`0 0 ${capture.width} ${capture.height}`}
                  aria-hidden="true"
                >
                  <defs>
                    <marker
                      id={`arrow-${guide.id}`}
                      markerWidth="8"
                      markerHeight="8"
                      refX="7"
                      refY="3"
                      orient="auto"
                    >
                      <path d="M0 0 L0 6 L8 3Z" fill="#ffb45f" />
                    </marker>
                  </defs>
                  {capture.markers.map((m, i) => (
                    <g key={i}>
                      <line
                        x1={m.x - 60}
                        y1={m.y - 42}
                        x2={m.x}
                        y2={m.y}
                        stroke="#171b20"
                        strokeWidth="8"
                      />
                      <line
                        x1={m.x - 60}
                        y1={m.y - 42}
                        x2={m.x}
                        y2={m.y}
                        stroke="#ffb45f"
                        strokeWidth="4"
                        markerEnd={`url(#arrow-${guide.id})`}
                      />
                      <circle
                        cx={m.x - 60}
                        cy={m.y - 42}
                        r="18"
                        fill="#ffb45f"
                        stroke="#171b20"
                        strokeWidth="3"
                      />
                      <text
                        x={m.x - 60}
                        y={m.y - 36}
                        textAnchor="middle"
                        fill="#171b20"
                        fontSize="18"
                        fontWeight="700"
                      >
                        {i + 1}
                      </text>
                    </g>
                  ))}
                </svg>
              </div>
            </div>
            <figcaption>
              Exemple avec des données de démonstration. Les flèches et repères
              correspondent aux étapes ci-dessus.
            </figcaption>
          </figure>
        )}
        <div className="guide-more">
          {(advanced[guide.id] || []).map((topic) => (
            <section key={topic.title}>
              <h3>{topic.title}</h3>
              <p>{topic.text}</p>
            </section>
          ))}
        </div>
        <section className="guide-note">
          <h3>En cas de problème</h3>
          <p>{troubleshooting[guide.id]}</p>
        </section>
        <div className="guide-actions">
          <button
            className="outline"
            onClick={() => {
              search("");
              const field = document.getElementById("guide-search");
              field?.focus();
              field?.scrollIntoView({ block: "center" });
            }}
          >
            Retour au sommaire
          </button>
          {guides.indexOf(guide) < guides.length - 1 && (
            <button
              className="outline"
              onClick={() => go(guides[guides.indexOf(guide) + 1].id)}
            >
              Suite · {guides[guides.indexOf(guide) + 1].title} →
            </button>
          )}
        </div>
      </article>
    </div>
  );
}
