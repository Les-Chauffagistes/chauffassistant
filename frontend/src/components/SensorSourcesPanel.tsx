import { useEffect, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { Installation } from "../models/installation";
import type { Sensor, ZigbeeStatus } from "../models/equipment";
import { CoordinatorPanel } from "./CoordinatorPanel";
import { PlugControls } from "./Dashboard";

type Rule = {
  id: string;
  name: string;
  topic: string;
  temperature: string;
  humidity: string;
  battery: string;
  timestamp: string;
  available: string;
  unit: string;
  physical_id: string;
};
type Source = {
  id: string;
  name: string;
  connector: string;
  enabled: boolean;
  connected: boolean;
  error: string;
  sensor_count: number;
  imports: string[];
  host?: string;
  port?: number;
  tls?: boolean;
  base_topic?: string;
  url?: string;
  username?: string;
  password_set?: boolean;
  token_set?: boolean;
  interval?: number;
  rules?: Rule[];
};
type Sample = {
  id?: string;
  external_id: string;
  name: string;
  temperature: number | null;
  humidity: number | null;
  battery: number | null;
  last_seen: string;
  available: boolean;
  duplicate?: boolean;
  imported?: boolean;
};
type MqttShare = {
  enabled: boolean;
  port: number;
  password_set: boolean;
  username: string;
  topic: string;
  listening: boolean;
  error: string;
};

function MqttShareForm({
  config, busy, onSave, setup = false,
}: {
  config?: MqttShare;
  busy: boolean;
  onSave: (value: { enabled: boolean; port: number; password: string }) => void;
  setup?: boolean;
}) {
  const [enabled, setEnabled] = useState(config?.enabled ?? false);
  const [port, setPort] = useState(String(config?.port ?? 1883));
  const [password, setPassword] = useState("");
  return (
    <form onSubmit={(event) => {
      event.preventDefault();
      onSave({ enabled, port: Number(port), password });
      setPassword("");
    }}>
      <label className="check-label">
        <input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} />
        {" "}Partager les mesures du dongle via MQTT
      </label>
      {enabled && (
        <>
          <p>ChauffAssistant héberge le broker. Les autres installations consultent les mesures sur le réseau local.</p>
          <div className="two">
            <label>Port MQTT
              <input type="number" min="1024" max="65535" required value={port} onChange={(event) => setPort(event.target.value)} />
            </label>
            <label>Mot de passe MQTT
              <input type="password" autoComplete="new-password" minLength={12} maxLength={128}
                required={!config?.password_set} value={password}
                placeholder={config?.password_set ? "Laisser vide pour conserver" : undefined}
                onChange={(event) => setPassword(event.target.value)} />
            </label>
          </div>
          <p className="muted">Utilisateur <code>{config?.username || "capteurs"}</code> · Préfixe <code>{config?.topic || "chauffassistant/zigbee"}</code></p>
        </>
      )}
      {config?.error && <p role="status">{config.error}</p>}
      {config?.listening && <p className="notice">Partage MQTT actif sur le port {config.port}.</p>}
      <button className="outline" type="submit" disabled={busy}>
        {setup ? "Configurer le dongle dédié" : "Enregistrer le partage MQTT"}
      </button>
    </form>
  );
}

type View = {
  dedicated: ZigbeeStatus & { enabled: boolean; mqtt?: MqttShare };
  sources: Source[];
};
const methods: Record<string, string> = {
  mqtt: "MQTT générique",
  zigbee2mqtt: "Zigbee2MQTT",
  "home-assistant": "Home Assistant",
  deconz: "deCONZ / Phoscon",
  http: "API HTTP personnalisée",
};
const rule = (): Rule => ({
  id: "probe-" + Math.random().toString(36).slice(2, 12),
  name: "Température",
  topic: "maison/temperature",
  temperature: "temperature",
  humidity: "",
  battery: "",
  timestamp: "",
  available: "",
  unit: "C",
  physical_id: "",
});
const display = (value: number | null, unit = "") =>
  value == null
    ? "—"
    : `${value.toLocaleString("fr-FR", { maximumFractionDigits: 2 })}${unit}`;

function SourceForm({
  initial,
  onSave,
  onCancel,
}: {
  initial?: Source;
  onSave: () => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name || "Ma source de capteurs");
  const [connector, setConnector] = useState(initial?.connector || "mqtt");
  const [host, setHost] = useState(initial?.host || "");
  const [port, setPort] = useState(initial?.port || 1883);
  const [tls, setTls] = useState(initial?.tls || false);
  const [url, setUrl] = useState(initial?.url || "");
  const [username, setUsername] = useState(initial?.username || "");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [clear, setClear] = useState(false);
  const [base, setBase] = useState(initial?.base_topic || "zigbee2mqtt");
  const [interval, setIntervalValue] = useState(initial?.interval || 30);
  const [rules, setRules] = useState<Rule[]>(
    initial?.rules?.length
      ? initial.rules.map((r) => ({ ...rule(), ...r }))
      : [rule()],
  );
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<Sample[] | null>(null);
  const mqtt = connector === "mqtt" || connector === "zigbee2mqtt";
  const generic = connector === "mqtt" || connector === "http";
  function config() {
    return {
      name,
      connector,
      enabled,
      username,
      password,
      token,
      interval,
      clear_credentials: clear,
      ...(mqtt ? { host, port, tls, base_topic: base } : { url }),
      ...(generic ? { rules } : {}),
    };
  }
  function editRule(index: number, patch: Partial<Rule>) {
    setRules((values) =>
      values.map((r, i) => (i === index ? { ...r, ...patch } : r)),
    );
  }
  async function test() {
    setBusy(true);
    setError("");
    setPreview(null);
    try {
      const result = await api<{ connected: boolean; sensors: Sample[] }>(
        "/api/v1/sensor-sources/test",
        "POST",
        { ...config(), ...(initial ? { id: initial.id } : {}) },
      );
      setPreview(result.sensors);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connexion impossible");
    } finally {
      setBusy(false);
    }
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(
        "/api/v1/sensor-sources" + (initial ? "/" + initial.id : ""),
        initial ? "PUT" : "POST",
        config(),
      );
      await onSave();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enregistrement impossible");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="sensor-source-form device" onSubmit={save}>
      <h3>{initial ? "Modifier la source" : "Connecter un réseau existant"}</h3>
      <p>
        La passerelle ou le système domotique doit exposer une API ou un broker
        MQTT. ChauffAssistant ne modifie pas sa configuration.
      </p>
      <div className="two">
        <label>
          Nom de la source
          <input
            required
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label>
          Méthode de connexion
          <select
            value={connector}
            disabled={!!initial}
            onChange={(e) => {
              setConnector(e.target.value);
              setPreview(null);
            }}
          >
            {Object.entries(methods).map(([id, label]) => (
              <option value={id} key={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {mqtt ? (
        <>
          <div className="two">
            <label>
              Adresse du broker
              <input
                required
                placeholder="192.168.1.10"
                value={host}
                onChange={(e) => setHost(e.target.value)}
              />
            </label>
            <label>
              Port MQTT
              <input
                type="number"
                min={1}
                max={65535}
                required
                value={port}
                onChange={(e) => setPort(Number(e.target.value))}
              />
            </label>
          </div>
          <label className="source-checkbox">
            <input
              type="checkbox"
              checked={tls}
              onChange={(e) => {
                setTls(e.target.checked);
                if (port === 1883 || port === 8883)
                  setPort(e.target.checked ? 8883 : 1883);
              }}
            />{" "}
            Connexion TLS avec vérification du certificat
          </label>
          {connector === "zigbee2mqtt" && (
            <>
              <label>
                Préfixe des topics Zigbee2MQTT
                <input
                  required
                  value={base}
                  onChange={(e) => setBase(e.target.value)}
                />
              </label>
              <p>
                La découverte lit les appareils et leurs mesures. Pour utiliser
                les mesures conservées par MQTT, activez « last_seen » dans
                votre propre installation Zigbee2MQTT.
              </p>
            </>
          )}
        </>
      ) : (
        <>
          <label>
            {connector === "http"
              ? "URL de l’API à lire"
              : "Adresse du serveur ou de la passerelle"}
            <input
              required
              type="url"
              placeholder={
                connector === "home-assistant"
                  ? "http://homeassistant.local:8123"
                  : "http://192.168.1.10"
              }
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </label>
          <label>
            Rafraîchissement de secours (secondes)
            <input
              type="number"
              required
              min={5}
              max={900}
              value={interval}
              onChange={(e) => setIntervalValue(Number(e.target.value))}
            />
          </label>
        </>
      )}
      {(mqtt || connector === "http") && (
        <div className="two">
          <label>
            Utilisateur (facultatif)
            <input
              autoComplete="off"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <label>
            Mot de passe
            <input
              type="password"
              autoComplete="new-password"
              placeholder={
                initial?.password_set
                  ? "Enregistré : laisser vide pour conserver"
                  : "Facultatif"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
        </div>
      )}
      {!mqtt && (
        <label>
          {connector === "deconz" ? "Clé API deCONZ" : "Token d’accès"}
          <input
            type="password"
            autoComplete="new-password"
            required={connector !== "http" && !initial?.token_set}
            placeholder={
              initial?.token_set
                ? "Enregistré : laisser vide pour conserver"
                : connector === "http"
                  ? "Facultatif (Bearer)"
                  : "Token existant du serveur"
            }
            value={token}
            onChange={(e) => setToken(e.target.value)}
          />
        </label>
      )}
      {initial && (
        <label className="source-checkbox">
          <input
            type="checkbox"
            checked={clear}
            onChange={(e) => setClear(e.target.checked)}
          />{" "}
          Remplacer les accès enregistrés (les champs vides seront effacés)
        </label>
      )}
      {generic && (
        <section aria-label="Correspondance des mesures">
          <h4>Capteurs et valeurs à lire</h4>
          <p>
            Un chemin indique une clé du message JSON : par exemple «
            temperature » ou « capteurs.salon.temperature ». Laissez le chemin
            de température vide pour une valeur simple. Aucun script n’est
            exécuté.
          </p>
          {rules.map((r, index) => (
            <fieldset key={r.id}>
              <legend>Capteur {index + 1}</legend>
              <label>
                Nom de la mesure
                <input
                  required
                  value={r.name}
                  onChange={(e) => editRule(index, { name: e.target.value })}
                />
              </label>
              {mqtt && (
                <div>
                  <label>
                    Topic MQTT
                    <input
                      required
                      aria-describedby={`topic-help-${r.id}`}
                      value={r.topic}
                      onChange={(e) =>
                        editRule(index, { topic: e.target.value })
                      }
                    />
                  </label>
                  <small id={`topic-help-${r.id}`}>
                    Les filtres + et # sont acceptés ; chaque topic reçu devient
                    un capteur distinct.
                  </small>
                </div>
              )}
              <div className="two">
                <label>
                  Chemin de température
                  <input
                    value={r.temperature}
                    onChange={(e) =>
                      editRule(index, { temperature: e.target.value })
                    }
                  />
                </label>
                <label>
                  Unité reçue
                  <select
                    value={r.unit}
                    onChange={(e) => editRule(index, { unit: e.target.value })}
                  >
                    <option value="C">Celsius (°C)</option>
                    <option value="F">Fahrenheit (°F)</option>
                    <option value="K">Kelvin (K)</option>
                  </select>
                </label>
              </div>
              <details>
                <summary>Autres mesures et fiabilité</summary>
                <div className="two">
                  {(
                    [
                      ["humidity", "Chemin d’humidité"],
                      ["battery", "Chemin de batterie"],
                      ["timestamp", "Chemin de date de mesure"],
                      ["available", "Chemin de disponibilité"],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key}>
                      {label}
                      <input
                        value={r[key]}
                        onChange={(e) =>
                          editRule(index, { [key]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    Adresse IEEE du capteur (facultatif)
                    <input
                      placeholder="0x00124b0000000001"
                      value={r.physical_id}
                      onChange={(e) =>
                        editRule(index, { physical_id: e.target.value })
                      }
                    />
                    <small>
                      Permet de reconnaître un même capteur exposé par plusieurs
                      sources.
                    </small>
                  </label>
                </div>
                <p>
                  La date peut être au format ISO 8601 ou un timestamp Unix. Les
                  messages MQTT conservés sans date ne sont jamais considérés
                  comme des mesures fraîches.
                </p>
              </details>
              {rules.length > 1 && (
                <button
                  type="button"
                  className="outline"
                  onClick={() =>
                    setRules((values) => values.filter((_, i) => i !== index))
                  }
                >
                  Retirer cette correspondance
                </button>
              )}
            </fieldset>
          ))}
          <button
            type="button"
            className="outline"
            disabled={rules.length >= 32}
            onClick={() => setRules((values) => [...values, rule()])}
          >
            Ajouter un capteur à lire
          </button>
        </section>
      )}
      <label className="source-checkbox">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => setEnabled(e.target.checked)}
        />{" "}
        Activer cette source
      </label>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {preview && (
        <div role="status" className="notice">
          <p>
            Connexion réussie. {preview.length} capteur(s) reçu(s).{" "}
            {preview.length === 0 &&
              "En attente de messages ; vous pouvez enregistrer la source et réessayer la découverte."}
          </p>
          {preview.map((s) => (
            <p key={s.external_id}>
              {s.name} : {display(s.temperature, " °C")} · dernière mesure :{" "}
              {s.last_seen || "date inconnue"}
            </p>
          ))}
        </div>
      )}
      <div className="actions">
        <button
          type="button"
          className="outline"
          disabled={busy}
          onClick={() => void test()}
        >
          {busy ? "Connexion…" : "Tester la connexion"}
        </button>
        <button type="submit" disabled={busy}>
          Enregistrer la source
        </button>
        <button
          type="button"
          className="outline"
          disabled={busy}
          onClick={onCancel}
        >
          Annuler
        </button>
      </div>
    </form>
  );
}

export function SensorSourcesPanel({
  sensors,
  status,
  layout,
  onRefresh,
  onSwitch,
}: {
  sensors: Sensor[];
  status: ZigbeeStatus;
  layout: Installation;
  onRefresh: () => Promise<void>;
  onSwitch: (id: string, state: string) => void;
}) {
  const [view, setView] = useState<View | null>(null);
  const [adding, setAdding] = useState(false);
  const [mode, setMode] = useState("existing");
  const [editing, setEditing] = useState<Source | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [previewId, setPreviewId] = useState("");
  const [candidates, setCandidates] = useState<Sample[]>([]);
  const [selection, setSelection] = useState<string[]>([]);
  const [room, setRoom] = useState("");
  const [names, setNames] = useState<Record<string, string>>({});
  async function load() {
    const data = await api<View>("/api/v1/sensor-sources");
    setView(data);
  }
  useEffect(() => {
    void load().catch((e) => setError(String(e)));
    const timer = window.setInterval(() => {
      void load().catch(() => {});
      if (previewId)
        void api<Sample[]>(`/api/v1/sensor-sources/${previewId}/candidates`)
          .then(setCandidates)
          .catch(() => {});
    }, 5000);
    return () => window.clearInterval(timer);
  }, [previewId]);
  async function action(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await fn();
      await load();
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Opération impossible");
    } finally {
      setBusy(false);
    }
  }
  async function discover(source: Source) {
    await action(async () => {
      const data = await api<Sample[]>(
        `/api/v1/sensor-sources/${source.id}/discover`,
        "POST",
        {},
      );
      setPreviewId(source.id);
      setCandidates(data);
      setSelection(source.imports);
    });
  }
  return (
    <>
      <section className="device">
        <div className="section-head">
          <div>
            <h2>Sources de capteurs</h2>
            <p>
              Un dongle dédié, un réseau existant ou plusieurs sources réunis
              dans vos pièces.
            </p>
          </div>
          <button
            onClick={() => {
              setAdding(true);
              setEditing(null);
            }}
          >
            Ajouter une source de capteurs
          </button>
        </div>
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
        {adding && !editing && (
          <fieldset>
            <legend>Comment souhaitez-vous connecter vos capteurs ?</legend>
            <label className="source-checkbox">
              <input
                type="radio"
                name="source-mode"
                checked={mode === "dedicated"}
                onChange={() => setMode("dedicated")}
              />{" "}
              Réseau Zigbee dédié — brancher un dongle USB et appairer des
              capteurs.
            </label>
            <label className="source-checkbox">
              <input
                type="radio"
                name="source-mode"
                checked={mode === "existing"}
                onChange={() => setMode("existing")}
              />{" "}
              Réseau existant — lire une installation domotique ou une
              passerelle.
            </label>
          </fieldset>
        )}
        {adding && !editing && mode === "dedicated" && (
          <div>
            <p>
              Le coordinateur utilise le réseau et les appareils déjà configurés
              ; aucun nouveau réseau n’est créé à leur place.
            </p>
            <MqttShareForm setup config={view?.dedicated.mqtt} busy={busy} onSave={(mqtt) =>
              void action(async () => {
                await api("/api/v1/sensor-sources/dedicated", "PUT", { enabled: true, mqtt });
                setAdding(false);
              })
            } />
            <button className="outline" onClick={() => setAdding(false)}>
              Annuler
            </button>
          </div>
        )}
        {(editing || (adding && mode === "existing")) && (
          <SourceForm
            key={editing?.id || "new"}
            initial={editing || undefined}
            onCancel={() => {
              setAdding(false);
              setEditing(null);
            }}
            onSave={async () => {
              await load();
              setAdding(false);
              setEditing(null);
              setMessage(
                "Source enregistrée. Lancez la découverte puis choisissez les capteurs à importer.",
              );
            }}
          />
        )}
      </section>
      {view && (
        <section className="device">
          <div className="section-head">
            <h3>Réseau Zigbee dédié</h3>
            <button
              className="outline"
              disabled={busy}
              onClick={() => {
                if (
                  !view.dedicated.enabled ||
                  window.confirm(
                    "Désactiver le dongle dédié ? Ses mesures deviendront indisponibles pour le chauffage. Le réseau sauvegardé sera conservé.",
                  )
                )
                  void action(async () => {
                    await api("/api/v1/sensor-sources/dedicated", "PUT", {
                      enabled: !view.dedicated.enabled,
                    });
                  });
              }}
            >
              {view.dedicated.enabled
                ? "Désactiver le dongle"
                : "Activer le dongle"}
            </button>
          </div>
          {view.dedicated.enabled ? (
            <>
              <CoordinatorPanel status={status} />
              {!(adding && mode === "dedicated") && (
                <MqttShareForm key={String(view.dedicated.mqtt?.enabled)} config={view.dedicated.mqtt} busy={busy} onSave={(mqtt) =>
                  void action(async () => {
                    await api("/api/v1/sensor-sources/dedicated", "PUT", { enabled: true, mqtt });
                    setMessage("Réglages du partage MQTT enregistrés.");
                  })
                } />
              )}
              <p>{status.notice || status.error}</p>
              <div className="actions">
                <button
                  className="outline"
                  disabled={busy || !status.connected}
                  onClick={() =>
                    void action(async () => {
                      await api("/api/v1/zigbee/permit-join", "POST", {
                        seconds: 60,
                      });
                      setMessage("Appairage autorisé pendant 60 secondes.");
                    })
                  }
                >
                  Autoriser l’appairage
                </button>
                <button
                  className="outline"
                  disabled={busy || !status.connected}
                  onClick={() =>
                    void action(async () => {
                      await api("/api/v1/zigbee/permit-join", "POST", {
                        seconds: 0,
                      });
                      setMessage("Appairage fermé.");
                    })
                  }
                >
                  Fermer l’appairage
                </button>
              </div>
            </>
          ) : (
            <p>
              Dongle désactivé. Son réseau et ses associations sont conservés.
            </p>
          )}
        </section>
      )}
      {view?.sources.map((source) => (
        <section className="device" key={source.id}>
          <div className="section-head">
            <div>
              <h3>{source.name}</h3>
              <p>
                {methods[source.connector]} ·{" "}
                {!source.enabled
                  ? "Désactivée"
                  : source.connected
                    ? "Connectée"
                    : "Déconnectée"}{" "}
                · {source.imports.length} capteur(s) importé(s)
              </p>
            </div>
            <div className="actions">
              <button
                className="outline"
                disabled={busy}
                onClick={() => void discover(source)}
              >
                Tester et découvrir
              </button>
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  setAdding(false);
                  setEditing(source);
                }}
              >
                Modifier
              </button>
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  if (
                    window.confirm(
                      "Supprimer cette source ? Ses capteurs seront retirés de ChauffAssistant, sans modification du réseau externe. Le chauffage se mettra en sécurité s’il perd sa mesure de référence.",
                    )
                  )
                    void action(async () => {
                      await api(
                        `/api/v1/sensor-sources/${source.id}`,
                        "DELETE",
                      );
                      if (previewId === source.id) setPreviewId("");
                    });
                }}
              >
                Supprimer la source
              </button>
            </div>
          </div>
          {source.error && <p className="error">{source.error}</p>}
          {previewId === source.id && (
            <div>
              <h4>Choisir les capteurs de {source.name}</h4>
              <p>
                Seuls les capteurs sélectionnés sont utilisés dans
                ChauffAssistant. Les commandes de la passerelle externe restent
                inchangées.
              </p>
              {!candidates.length && (
                <p role="status">
                  Aucune mesure reçue. Vérifiez les topics et réveillez les
                  capteurs sur pile.
                </p>
              )}
              {candidates.map((s) => (
                <label
                  className="source-checkbox source-candidate"
                  key={s.external_id}
                >
                  <input
                    type="checkbox"
                    disabled={s.duplicate && !s.imported}
                    checked={selection.includes(s.external_id)}
                    onChange={(e) =>
                      setSelection((ids) =>
                        e.target.checked
                          ? [...ids, s.external_id]
                          : ids.filter((id) => id !== s.external_id),
                      )
                    }
                  />
                  <span>
                    <strong>{s.name}</strong> — {display(s.temperature, " °C")}{" "}
                    · humidité {display(s.humidity, " %")} · batterie{" "}
                    {display(s.battery, " %")}
                    <small>
                      {s.last_seen
                        ? new Date(s.last_seen).toLocaleString("fr-FR")
                        : "Date inconnue : mesure non utilisable pour chauffer"}
                      {s.duplicate && " · Déjà disponible via une autre source"}
                      {!s.available && " · Indisponible"}
                    </small>
                  </span>
                </label>
              ))}
              <label>
                Associer la sélection à une pièce
                <select value={room} onChange={(e) => setRoom(e.target.value)}>
                  <option value="">Conserver les associations actuelles</option>
                  {layout.rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={busy}
                onClick={() =>
                  void action(async () => {
                    await api(
                      `/api/v1/sensor-sources/${source.id}/imports`,
                      "PUT",
                      { ids: selection, room_id: room },
                    );
                    setMessage(
                      "Sélection importée. Les capteurs sont disponibles dans les pièces et les thermostats.",
                    );
                  })
                }
              >
                Enregistrer les capteurs sélectionnés
              </button>
            </div>
          )}
        </section>
      ))}
      <section className="device">
        <h2>Capteurs de l’installation</h2>
        {sensors.length === 0 && <p>Aucun capteur importé ou appairé.</p>}
        {sensors.map((s) => (
          <article className="device" key={s.id}>
            <h3>{s.name}</h3>
            <p>
              {s.source_name || "Réseau Zigbee dédié"} · {s.model} · {s.state} ·{" "}
              {display(s.temperature, " °C")}
            </p>
            <label>
              Nom du capteur
              <input
                value={names[s.id] ?? s.name}
                onChange={(e) =>
                  setNames((values) => ({ ...values, [s.id]: e.target.value }))
                }
              />
            </label>
            <div className="actions">
              <button
                className="outline"
                disabled={busy}
                onClick={() =>
                  void action(async () => {
                    await api(`/api/v1/sensors/${s.id}/name`, "PUT", {
                      name: names[s.id] ?? s.name,
                    });
                  })
                }
              >
                {s.source_id && s.source_id !== "dedicated"
                  ? "Renommer dans ChauffAssistant"
                  : "Renommer"}
              </button>
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  if (
                    window.confirm(
                      s.source_id && s.source_id !== "dedicated"
                        ? "Retirer ce capteur de ChauffAssistant ? Il restera dans son réseau externe."
                        : "Supprimer ce capteur du réseau Zigbee dédié ? Un nouvel appairage sera nécessaire.",
                    )
                  )
                    void action(async () => {
                      await api(`/api/v1/sensors/${s.id}`, "DELETE");
                    });
                }}
              >
                Retirer le capteur
              </button>
            </div>
            <PlugControls item={s} busy={busy} onSwitch={onSwitch} />
          </article>
        ))}
      </section>
    </>
  );
}
