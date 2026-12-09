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
      "Ouvrez Mesures et calcul pour comprendre le besoin thermique, les mesures et les décisions. Une donnée indisponible ne doit pas être interprétée comme zéro.",
    ],
    note: "Après 15 minutes sans mesure, le thermostat demande l’arrêt par défaut. Si un délai plus long est configuré, il peut conserver le réglage en cours pendant l’attente. La régulation reprend dès la réception d’une mesure valide.",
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
    title: "Connecter les sources de capteurs",
    icon: "Capteurs",
    intro:
      "Dans Réglages → Capteurs, choisissez entre un dongle Zigbee dédié et un réseau existant. Plusieurs sources peuvent cohabiter.",
    steps: [
      "Pour un réseau dédié, choisissez votre dongle USB, vérifiez sa connexion, puis autorisez l’appairage pendant 60 secondes avant d’associer les capteurs. Le canal et les appareils déjà configurés sont conservés.",
      "Pour un réseau existant, choisissez MQTT générique, Zigbee2MQTT, Home Assistant, deCONZ ou HTTP. Testez la connexion, découvrez les capteurs, puis sélectionnez les mesures à importer et leur pièce. Aucun réappairage ni modification du réseau externe n’est effectué.",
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
    id: "cloud",
    title: "Associer l’accès à distance",
    icon: "Accès cloud",
    intro:
      "L’accès à distance est en cours de développement.",
    steps: [
      "Connectez votre compte Chauffagistes dans l’application mobile et récupérez un code d’association.",
      "Vérifiez l’adresse du cloud, donnez un nom à l’installation et saisissez le code. Il expire après 10 minutes.",
      "Après association, vérifiez l’état de connexion. Le bouton de désactivation coupe l’accès cloud de cette installation après confirmation.",
    ],
    note: "Le fonctionnement local et la régulation continuent sans Internet. La connexion cloud exige une connexion Internet et un service cloud disponible.",
  },
];
const advanced: Record<string, { title: string; text: string }[]> = {
  overview: [
    {
      title: "Prises et puissance réelle",
      text: "Une prise de mesure compatible peut afficher les watts, l’énergie cumulée, la tension et le courant. Allumer ou éteindre une prise n’est pas la même action que démarrer ou arrêter le minage.",
    },
  ],
  thermostats: [
    {
      title: "États et décisions",
      text: "Simulation : décisions proposées uniquement. En chauffe : le système demande de la puissance. À température : maintien autour de la consigne. En pause : zone ou régulation désactivée. Sécurité : une condition bloque le pilotage. Les décisions par mineur indiquent si la commande est appliquée, stable, temporisée, en erreur ou bloquée.",
    },
    {
      title: "Météo et apprentissage",
      text: "Le besoin thermique dépend du logement, de la température extérieure et des caractéristiques des pièces. L’apprentissage peut rester suspendu si la puissance n’est qu’estimée ou si les mesures manquent ; consultez le motif affiché.",
    },
  ],
  schedule: [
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
      title: "Commun, exceptions et application",
      text: "Les réglages communs servent de base. Une exception par mineur remplace cette base pour cet équipement. Vérifiez le retour d’application pour chaque mineur avant de conclure que la configuration est active.",
    },
  ],
  sensors: [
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
      title: "Données et unités",
      text: "Température : °C ; puissance et besoin thermique : W ; débit de minage : TH/s ; énergie cumulée : kWh ; tension : V ; courant : A ; humidité et batterie : %. Une énergie cumulée n’est pas une puissance instantanée. Le CSV contient les relevés et événements de la sélection.",
    },
  ],
  cloud: [
    {
      title: "Local ou distant",
      text: "Sur le réseau de la maison, l’application peut joindre directement le serveur local. À distance, elle utilise le cloud lorsque le compte y a accès et que l’installation est associée. Une coupure Internet n’empêche pas la régulation locale ; elle peut empêcher la consultation distante.",
    },
  ],
};
export function DocumentationPanel() {
  const [selected, setSelected] = useState("overview");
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
        {guides.map((g) => (
          <button
            key={g.id}
            aria-current={selected === g.id ? "true" : undefined}
            onClick={() => setSelected(g.id)}
          >
            <Icon name={g.icon} />
            <span>{g.title}</span>
          </button>
        ))}
      </nav>
      <article className="guide-article" aria-labelledby="guide-title">
        <p className="eyebrow">Comprendre · Configurer · Utiliser</p>
        <h2 id="guide-title">
          <Icon name={guide.icon} />
          {guide.title}
        </h2>
        <p className="guide-lead">{guide.intro}</p>
        {capture && (
          <figure className="guide-figure">
            <a
              href={`/documentation/${guide.id}.png`}
              target="_blank"
              rel="noreferrer"
              aria-label={`Agrandir la capture : ${guide.title} (nouvel onglet)`}
            >
              <div className="annotated-capture">
                <img
                  src={`/documentation/${guide.id}.png`}
                  alt={`Exemple de l’écran : ${guide.title}. Les repères numérotés sont expliqués sous l’image.`}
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
            </a>
            <figcaption>
              Données de démonstration · Sélectionnez l’image pour l’agrandir.
              Les flèches et repères correspondent aux étapes ci-dessous.
            </figcaption>
          </figure>
        )}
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
        <div className="guide-more">
          {(advanced[guide.id] || []).map((topic) => (
            <section key={topic.title}>
              <h3>{topic.title}</h3>
              <p>{topic.text}</p>
            </section>
          ))}
        </div>
        <details className="guide-troubleshooting">
          <summary>En cas de problème</summary>
          <p>
            Commencez par Actualiser. Vérifiez que le serveur local est
            joignable, puis consultez l’état de l’équipement dans les réglages.
            Une mesure périmée demande de vérifier le capteur. Si un
            enregistrement échoue, lisez le message affiché et corrigez les
            champs concernés avant de réessayer.
          </p>
          <p>
            Pour naviguer au clavier : Tab et Maj + Tab, Entrée pour activer,
            flèches pour les listes et le curseur des courbes. Le lien « Aller
            au contenu principal » est accessible dès le début de la page.
          </p>
        </details>
      </article>
    </div>
  );
}
