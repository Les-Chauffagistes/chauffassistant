"use client";

import { AppFooter } from "./components/AppFooter";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Equipment, Installation } from "./models/installation";
import type { Miner, Sensor, ZigbeeStatus } from "./models/equipment";
import { api } from "./lib/api";
import { DocumentationPanel } from "./components/DocumentationPanel";
import { Icon } from "./components/Icon";
import { Dashboard } from "./components/Dashboard";
import { InstallationPanel } from "./components/InstallationPanel";
import { HeatingPanel } from "./components/HeatingPanel";
import { PoolsPanel } from "./components/PoolsPanel";
import { HistoryPanel } from "./components/HistoryPanel";
import { SensorSourcesPanel } from "./components/SensorSourcesPanel";
import { UpdatesPanel } from "./components/UpdatesPanel";
import { MinersPanel } from "./components/MinersPanel";
import { LocalAccountPanel, LocalLogout } from "./components/LocalAuth";
const searchText = (value: string) =>
  value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
const settingsSections = [
  {
    name: "Accès local",
    group: "Application",
    description:
      "Protégez le serveur avec un compte administrateur ou modifiez son mot de passe.",
  },
  {
    name: "Mises à jour",
    group: "Application",
    description:
      "Recherchez une version récente et mettez à jour votre serveur local.",
  },
  {
    name: "Maisons et pièces",
    group: "Votre installation",
    description:
      "Organisez vos maisons et pièces, puis attribuez les équipements à leur emplacement.",
  },
  {
    name: "Thermostats",
    group: "Votre installation",
    description:
      "Choisissez les capteurs de référence, les températures et les horaires de chauffage.",
  },
  {
    name: "Mineurs",
    group: "Vos équipements",
    description:
      "Retrouvez les mineurs du réseau et réglez leur fonctionnement.",
  },
  {
    name: "Pools",
    group: "Vos équipements",
    description:
      "Configurez les serveurs de minage et les identifiants utilisés par vos mineurs.",
  },
  {
    name: "Capteurs",
    group: "Vos équipements",
    description:
      "Associez vos capteurs Zigbee et gérez leur connexion à l’installation.",
  },
  {
    name: "Accès à distance",
    group: "Connexion",
    disabled: true,
    description: "En cours de développement.",
  },
];
const pageDescriptions: Record<string, string> = {
  Documentation:
    "Des guides illustrés pour comprendre et configurer votre installation, étape par étape.",
  Maisons:
    "La température et les équipements de votre installation, en un coup d’œil.",
  Thermostats: "Suivez la température et ajustez le confort de chaque zone.",
  Historique:
    "Consultez les mesures et comprenez le fonctionnement de votre installation.",
  Réglages:
    "Configurez votre installation, vos équipements et votre accès à distance.",
};
export default function App({ version }: { version: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const previousPage = useRef("Maisons");

  const [layout, setLayout] = useState<Installation>({
      houses: [],
      rooms: [],
      assignments: [],
    }),
    [miners, setMiners] = useState<Miner[]>([]),
    [sensors, setSensors] = useState<Sensor[]>([]),
    [zigbee, setZigbee] = useState<ZigbeeStatus>({
      connected: false,
      state: "offline",
      transport: "usb",
      permit_join: false,
      sensor_count: 0,
      adapter: "ember",
    }),
    [page, setPage] = useState("Maisons"),
    [tab, setTab] = useState("Maisons et pièces"),
    [history, setHistory] = useState({ id: "", kind: "" }),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  const [query, search] = useState("");
  const categories = settingsSections.filter((item) =>
    searchText(item.name + " " + item.group + " " + item.description).includes(
      searchText(query.trim()),
    ),
  );
  useEffect(() => {
    search("");
  }, [page]);
  const settingsMenu = useRef<HTMLElement>(null);
  const settingsHeading = useRef<HTMLHeadingElement>(null);

  function chooseSettings(name: string) {
    setTab(name);
    search("");
    setMessage("");
    setError("");
    if (window.matchMedia("(max-width: 760px)").matches) {
      requestAnimationFrame(() => {
        settingsHeading.current?.focus({ preventScroll: true });
        document
          .getElementById("settings-content")
          ?.scrollIntoView({ block: "start" });
      });
    }
  }

  const refresh = useCallback(async () => {
    setBusy(true);
    try {
      const results = await Promise.allSettled([
        api<Miner[]>("/api/v1/devices").then(setMiners),
        api<Sensor[]>("/api/v1/sensors").then(setSensors),
        api<ZigbeeStatus>("/api/v1/zigbee/status").then(setZigbee),
        api<Installation>("/api/v1/installation").then(setLayout),
      ]);
      const failures = results.filter(
        (r): r is PromiseRejectedResult => r.status === "rejected",
      );
      if (failures.length)
        throw new Error(failures.map((r) => String(r.reason)).join(" · "));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
    const source = new EventSource("/api/v1/sensors/events");
    source.addEventListener("update", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        setSensors(data.sensors);
        setZigbee(data.status);
      } catch {
        /* A malformed event must not replace the last valid readings. */
      }
    });
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 30000);
    return () => {
      source.close();
      clearInterval(timer);
    };
  }, [refresh]);
  async function action(fn: () => Promise<void>, success = "") {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await fn();
      if (success) setMessage(success);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const command = async (id: string, name: string, body: object) =>
    action(async () => {
      await api(`/api/v1/devices/${id}/${name}`, "PUT", body);
      setMiners(await api("/api/v1/devices"));
    });
  const switchPlug = (id: string, state: string) =>
    void action(async () => {
      await api(`/api/v1/sensors/${id}/switch`, "PUT", { state });
      setSensors(await api("/api/v1/sensors"));
    });
  useEffect(() => {
    if (previousPage.current !== page) heading.current?.focus();
    previousPage.current = page;
  }, [page]);
  const settings = () => {
    setTab("Maisons et pièces");
    setPage("Réglages");
    setMessage("");
  };
  const heatingSettings = () => {
    setTab("Thermostats");
    setPage("Réglages");
    setMessage("");
  };
  const openHistory = (id: string, kind: string) => {
    setHistory({ id, kind });
    setPage("Historique");
    setMessage("");
  };
  const refreshMiners = useCallback(async () => {
    setMiners(await api<Miner[]>("/api/v1/devices"));
  }, []);
  const equipment = miners as Equipment[];
  const hasPower = miners.some((m) => m.online && m.status.power_available),
    hasHash = miners.some((m) => m.online && m.status.hashrate_available),
    power = miners.reduce(
      (s, m) =>
        s + (m.online && m.status.power_available ? m.status.power_watts : 0),
      0,
    ),
    hash = miners.reduce(
      (s, m) =>
        s +
        (m.online && m.status.hashrate_available ? m.status.hashrate_ths : 0),
      0,
    );
  return (
    <div className="layout">
      <a className="skip-link" href="#contenu">
        Aller au contenu principal
      </a>
      <aside>
        <a className="brand app-brand" href="/">
          <span className="brand-mark">
            <img src="/chauffassistant.png" alt="ChauffAssistant" />
          </span>
          <small>
            <img src="/chauffagistes.png" alt="" /> by Les Chauffagistes
          </small>
        </a>
        <nav className="main-nav" aria-label="Navigation principale">
          {[
            "Maisons",
            "Thermostats",
            "Historique",
            "Réglages",
            "Documentation",
          ].map((item) => (
            <button
              key={item}
              aria-label={item}
              className={page === item ? "active" : ""}
              aria-current={page === item ? "page" : undefined}
              onClick={() => {
                setPage(item);
                setError("");
                setMessage("");
                void refresh();
              }}
            >
              <Icon name={item} />
              <span className="nav-label">{item}</span>
              <span className="nav-short-label" aria-hidden="true">
                {item === "Documentation" ? "Doc" : item}
              </span>
            </button>
          ))}
        </nav>
        <LocalLogout />
      </aside>
      <main id="contenu" tabIndex={-1}>
        <header>
          <div>
            <p className="eyebrow">
              {page === "Maisons" ? "Vue d’ensemble" : "ChauffAssistant"}
            </p>
            <h1 ref={heading} tabIndex={-1}>
              {page}
            </h1>
            <p className="page-description">{pageDescriptions[page]}</p>
          </div>
          <button
            className="outline"
            disabled={busy}
            onClick={() => void refresh()}
          >
            <Icon name="Actualiser" />
            Actualiser
          </button>
        </header>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="notice">
            {message}
          </p>
        )}
        {page === "Maisons" && (
          <>
            <section className="stats" aria-label="Installation">
              <article>
                <p>
                  <Icon name="Chauffage" />
                  Chauffage
                </p>
                <strong>
                  {hasPower ? (power / 1000).toFixed(2) : "—"} <small>kW</small>
                </strong>
                {miners.some(
                  (m) =>
                    m.online &&
                    m.status.power_available &&
                    m.status.power_estimated,
                ) && <span>Puissance estimée</span>}
              </article>
              <article>
                <p>
                  <Icon name="Minage" />
                  Minage
                </p>
                <strong>
                  {hasHash ? hash.toFixed(1) : "—"} <small>TH/s</small>
                </strong>
              </article>
              <article>
                <p>
                  <Icon name="Mineurs en ligne" />
                  Mineurs en ligne
                </p>
                <strong>
                  {miners.filter((m) => m.online).length}{" "}
                  <small>/ {miners.length}</small>
                </strong>
              </article>
              <article>
                <p>
                  <Icon name="Capteurs à jour" />
                  Capteurs à jour
                </p>
                <strong>
                  {sensors.filter((s) => s.state === "online").length}{" "}
                  <small>/ {sensors.length}</small>
                </strong>
              </article>
            </section>
            <Dashboard
              layout={layout}
              miners={equipment}
              sensors={sensors}
              busy={busy}
              onSwitch={switchPlug}
              onSettings={settings}
              onHistory={openHistory}
            />
          </>
        )}
        {page === "Thermostats" && (
          <HeatingPanel
            layout={layout}
            miners={equipment}
            sensors={sensors}
            onConfigure={heatingSettings}
          />
        )}
        {page === "Documentation" && <DocumentationPanel />}
        {page === "Historique" && (
          <HistoryPanel
            key={history.id + "/" + history.kind}
            layout={layout}
            miners={equipment}
            sensors={sensors}
            initialID={history.id}
            initialKind={history.kind}
          />
        )}
        {page === "Réglages" && (
          <div className="settings-layout">
            <nav
              className="settings-nav tabs"
              ref={settingsMenu}
              tabIndex={-1}
              aria-label="Catégories des réglages"
            >
              <label className="settings-search">
                Trouver un réglage
                <input
                  type="search"
                  placeholder="Zigbee, mot de passe…"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
              </label>
              {!categories.length && (
                <p role="status">Aucune catégorie trouvée.</p>
              )}
              {categories.map((item, index) => (
                <div key={item.name}>
                  {(index === 0 ||
                    categories[index - 1].group !== item.group) && (
                    <p className="settings-group">{item.group}</p>
                  )}
                  <button
                    className={tab === item.name ? "active" : ""}
                    aria-current={tab === item.name ? "true" : undefined}
                    disabled={item.disabled}
                    title={item.disabled ? item.description : undefined}
                    aria-controls="settings-content"
                    onClick={() => chooseSettings(item.name)}
                  >
                    <span className="settings-label">
                      <Icon name={item.name} />
                      {item.name}
                      {item.disabled && <small>En développement</small>}
                    </span>
                    <span aria-hidden="true">→</span>
                  </button>
                </div>
              ))}
              <p className="settings-help">
                Les réglages sont enregistrés avec le bouton de chaque section.
              </p>
            </nav>
            <section
              id="settings-content"
              className="settings-content"
              aria-label={tab}
            >
              <div className="settings-intro">
                <button
                  className="outline settings-back"
                  onClick={() => {
                    settingsMenu.current?.focus();
                    settingsMenu.current?.scrollIntoView();
                  }}
                >
                  ← Catégories des réglages
                </button>
                <h2 className="eyebrow" ref={settingsHeading} tabIndex={-1}>
                  <Icon name={tab} /> Réglages / {tab}
                </h2>
                <p>
                  {
                    settingsSections.find((item) => item.name === tab)
                      ?.description
                  }
                </p>
              </div>
              {tab === "Maisons et pièces" && (
                <InstallationPanel
                  layout={layout}
                  miners={equipment}
                  sensors={sensors}
                  busy={busy}
                  onSave={(value) =>
                    void action(
                      async () =>
                        setLayout(
                          await api("/api/v1/installation", "PUT", value),
                        ),
                      "Organisation enregistrée.",
                    )
                  }
                />
              )}
              {tab === "Thermostats" && (
                <HeatingPanel
                  layout={layout}
                  miners={equipment}
                  sensors={sensors}
                  configure
                />
              )}
              {tab === "Accès local" && <LocalAccountPanel />}
              {tab === "Mises à jour" && <UpdatesPanel />}
              {tab === "Pools" && <PoolsPanel miners={equipment} />}
              {tab === "Mineurs" && (
                <MinersPanel
                  miners={miners}
                  busy={busy}
                  onCommand={command}
                  onRefresh={refreshMiners}
                />
              )}
              {tab === "Capteurs" && (
                <SensorSourcesPanel
                  sensors={sensors}
                  status={zigbee}
                  layout={layout}
                  onRefresh={refresh}
                  onSwitch={switchPlug}
                />
              )}
            </section>
          </div>
        )}
        <AppFooter version={version} />
      </main>
    </div>
  );
}
