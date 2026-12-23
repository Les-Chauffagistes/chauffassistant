import { ZoneDialog } from "./Overview";
import { Icon } from "./Icon";
import { useEffect, useState } from "react";
import type { Installation, Equipment } from "../models/installation";
import { createID } from "../lib/id";
import { api, clone } from "../lib/api";
import type {
  Config,
  State,
  Zone,
  Place,
  Building,
  Profile,
} from "../models/heating";
import { ScheduleEditor } from "./ScheduleEditor";
import { ZoneReading, zoneLabel, minerReading } from "./ZoneReading";
const decisions: Record<string, string> = {
  suggested: "Proposé",
  applied: "Appliqué",
  stopped: "Arrêt confirmé",
  unchanged: "Stable",
  waiting: "Temporisation",
  error: "Erreur",
  blocked: "Bloqué",
  manual: "Manuel",
  offline: "Hors ligne",
};
function fill(value: Config, layout: Installation): Config {
  const c = clone(value);
  c.schedule ??= [];
  c.timezone ??= "Europe/Paris";
  c.preset_profiles ??= {};
  c.preset_hold_seconds ??= 600;
  c.recovery_minutes ??= 120;
  c.anticipation_minutes ??= 15;
  for (const z of c.zones) z.schedule ??= [];
  for (const h of layout.houses)
    c.buildings[h.id] ??= {
      kind: "house",
      insulation: "average",
      location: "",
      latitude: null,
      longitude: null,
      weather: false,
    };
  for (const r of layout.rooms)
    c.rooms[r.id] ??= {
      area: 0,
      height: 2.5,
      other_heating: "none",
      other_watts: 0,
      other_known: true,
      inertia: 12,
    };
  return c;
}
export function HeatingPanel({
  layout,
  sensors,
  miners,
  configure = false,
  onConfigure,
}: {
  layout: Installation;
  sensors: Equipment[];
  miners: Equipment[];
  configure?: boolean;
  onConfigure?: () => void;
}) {
  const [editing, edit] = useState<{
    zone: Zone;
    config: Config;
    delta: number;
  } | null>(null);
  const [revision, reload] = useState(0);
  const [config, setConfig] = useState<Config | null>(null),
    [states, setStates] = useState<State[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [searches, setSearches] = useState<Record<string, Place[]>>({}),
    [available, setAvailable] = useState<
      Record<string, { id: string; name: string }[]>
    >({}),
    [selectedHouse, setSelectedHouse] = useState("");
  useEffect(() => {
    let alive = true;
    async function load() {
      try {
        const data = await api<{ config: Config; zones: State[] }>(
          "/api/v1/heating",
        );
        if (alive) {
          setStates(data.zones);
          setConfig((old) =>
            old && configure ? fill(old, layout) : fill(data.config, layout),
          );
        }
      } catch (e) {
        if (alive) setError(String(e));
      }
    }
    void load();
    const timer = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [layout, configure, revision]);
  function update(fn: (c: Config) => void) {
    setConfig((old) => {
      if (!old) return old;
      const c = clone(old);
      fn(c);
      return c;
    });
  }
  async function save() {
    if (!config) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const saved = await api<Config>("/api/v1/heating", "PUT", config);
      setConfig(fill(saved, layout));
      setMessage(
        "Régulation enregistrée. Les décisions sont réévaluées toutes les 30 secondes.",
      );
      setStates((await api<{ zones: State[] }>("/api/v1/heating")).zones);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function presets(m: Equipment) {
    setError("");
    try {
      const choices = m.capabilities?.set_heat_mode
        ? m.capabilities.heat_levels || []
        : (
            await api<
              {
                id: string;
                name: string;
                applicable: boolean;
                tuner_enabled: boolean;
              }[]
            >(`/api/v1/devices/${encodeURIComponent(m.id)}/presets`)
          ).filter((p) => p.applicable && !p.tuner_enabled);
      setAvailable((v) => ({ ...v, [m.id]: choices }));
    } catch (e) {
      setError(String(e));
    }
  }
  async function search(id: string) {
    if (!config) return;
    setBusy(true);
    try {
      setSearches((v) => ({ ...v, [id]: [] }));
      const places = await api<Place[]>(
        "/api/v1/heating/locations?q=" +
          encodeURIComponent(config.buildings[id].location),
      );
      setSearches((v) => ({ ...v, [id]: places }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const probes = (z: Zone) =>
    sensors.filter((s) =>
      layout.assignments.some(
        (a) =>
          a.kind === "sensor" &&
          a.id === s.id &&
          z.room_ids.includes(a.room_id),
      ),
    );
  const zoneChange = (id: string, patch: Partial<Zone>) =>
    update((c) => Object.assign(c.zones.find((z) => z.id === id)!, patch));
  const buildingChange = (id: string, patch: Partial<Building>) =>
    update((c) => Object.assign(c.buildings[id], patch));
  const roomChange = (id: string, patch: Partial<Profile>) =>
    update((c) => Object.assign(c.rooms[id], patch));
  const saveButton = (
    <button className="primary" disabled={busy} onClick={() => void save()}>
      Enregistrer la régulation
    </button>
  );
  return (
    <section className="heating-panel">
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      {!config ? (
        <p>Chargement des thermostats…</p>
      ) : !configure ? (
        <>
          {editing && (
            <ZoneDialog
              {...editing}
              rooms={layout.rooms
                .filter((r) => editing.zone.room_ids.includes(r.id))
                .map((r) => r.name)
                .join(", ")}
              close={(saved) => {
                edit(null);
                if (saved) {
                  setMessage(editing.zone.name + " · Réglage enregistré");
                  reload((n) => n + 1);
                }
              }}
            />
          )}
          <div className="climate-head">
            <div className="thermostat-strip">
              <div className="setpoint">
                <span>Consigne globale</span>
                <strong>
                  {config.target.toFixed(1)}
                  <small> °C</small>
                </strong>
              </div>
              <span>
                {!config.enabled
                  ? "En pause"
                  : config.mode === "control"
                    ? "Pilotage actif"
                    : "Simulation"}
              </span>
              <button className="outline" onClick={onConfigure}>
                <Icon name="Réglages" /> Régler
              </button>
            </div>
            <div className="thermal-summary">
              <span>
                Puissance actuelle{" "}
                <b>
                  {states.some((z) => z.power_available)
                    ? (
                        states.reduce((s, z) => s + z.power_watts, 0) / 1000
                      ).toFixed(2)
                    : "—"}{" "}
                  kW
                </b>
              </span>
              <span>
                Besoin{" "}
                <b>
                  {states.some((z) => z.demand_watts == null)
                    ? "Calcul suspendu"
                    : (
                        states.reduce((s, z) => s + (z.demand_watts ?? 0), 0) /
                        1000
                      ).toFixed(2) + " kW"}
                </b>
              </span>
            </div>
          </div>
          {(config.schedule.length > 0 ||
            config.zones.some((z) => z.schedule.length)) && (
            <p className="muted">
              Programmation quotidienne · {config.timezone}. La consigne
              appliquée est affichée dans chaque zone.
            </p>
          )}
          {!config.zones.length && (
            <div className="empty">
              <h3>Aucune zone</h3>
              <button className="primary" onClick={onConfigure}>
                Créer une zone
              </button>
            </div>
          )}
          <div className="thermal-zones">
            {states.map((z) => {
              const zone = config.zones.find((item) => item.id === z.id);
              const base = zone?.target ?? config.target;
              return (
                <article key={z.id} className={"thermal-zone " + z.state}>
                  <div className="zone-overview">
                    <div className="zone-name">
                      <h3>
                        <Icon name="Thermostats" /> {z.name}
                      </h3>
                      <span className="zone-status">{zoneLabel(z)}</span>
                    </div>
                    <div className="zone-temperature">
                      <strong>
                        {z.temperature == null ? "—" : z.temperature.toFixed(1)}
                        <small> °C</small>
                      </strong>
                      <span>
                        Consigne active <b>{z.target.toFixed(1)} °C</b>
                      </span>
                    </div>
                    <div className="zone-demand">
                      <span>Besoin</span>
                      <strong>
                        {z.demand_watts == null
                          ? "Calcul suspendu"
                          : Math.round(z.demand_watts) + " W"}
                      </strong>
                    </div>
                  </div>
                  <ZoneReading
                    zone={z}
                    sensor={sensors.find((s) => s.id === z.master_id)}
                    simulation={config.mode === "observe"}
                  />
                  {zone && (
                    <div className="zone-actions">
                      <button
                        className="outline"
                        aria-label={"Diminuer la consigne de " + zone.name}
                        disabled={base <= 5}
                        onClick={() => edit({ zone, config, delta: -0.5 })}
                      >
                        −
                      </button>
                      <button
                        className="outline"
                        onClick={() => edit({ zone, config, delta: 0 })}
                      >
                        Base · {base} °C
                      </button>
                      <button
                        className="outline"
                        aria-label={"Augmenter la consigne de " + zone.name}
                        disabled={base >= 26}
                        onClick={() => edit({ zone, config, delta: 0.5 })}
                      >
                        +
                      </button>
                      <button
                        className="outline"
                        onClick={() => edit({ zone, config, delta: 0 })}
                      >
                        Programmation
                      </button>
                    </div>
                  )}
                  {z.state !== "waiting_sensor" && (
                    <p
                      className={
                        ["safe", "blocked"].includes(z.state)
                          ? "zone-alert"
                          : "muted"
                      }
                      role={
                        ["safe", "blocked"].includes(z.state)
                          ? "status"
                          : undefined
                      }
                    >
                      {z.reason}
                    </p>
                  )}
                  {z.forecast_temperature != null && (
                    <div className="prediction-metrics">
                      <span>
                        Maintien estimé{" "}
                        <b>{Math.round(z.maintenance_watts || 0)} W</b>
                      </span>
                      <span>
                        Tendance{" "}
                        <b>{(z.trend_c_per_hour || 0).toFixed(2)} °C/h</b>
                      </span>
                      <span>
                        Prévision à {config.anticipation_minutes} min{" "}
                        <b>{z.forecast_temperature.toFixed(1)} °C</b>
                      </span>
                    </div>
                  )}
                  {z.decisions.map((d) => {
                    const miner = miners.find((m) => m.id === d.id);
                    const waiting =
                      z.demand_watts === null && d.status === "waiting";
                    return (
                      <div className="equipment-row miner-reading" key={d.id}>
                        <span>
                          <strong>{d.name || d.id}</strong>
                          <small className="miner-live">
                            {minerReading(miner)}
                          </small>
                          <small>
                            Thermostat ·{" "}
                            <span>
                              {waiting
                                ? "Aucune nouvelle commande"
                                : decisions[d.status] || d.status}
                            </span>
                            {d.preset ? " · " + d.preset : ""}
                            {!waiting &&
                            !["manual", "offline", "error", "blocked"].includes(
                              d.status,
                            ) &&
                            d.watts != null
                              ? " · " + Math.round(d.watts) + " W"
                              : ""}
                          </small>
                          {d.reason && <small>{d.reason}</small>}
                          {d.error && (
                            <small className="decision-error">{d.error}</small>
                          )}
                        </span>
                      </div>
                    );
                  })}
                  <details className="disclosure">
                    <summary>Mesures et calcul</summary>
                    <dl className="technical-list">
                      <div>
                        <dt>Référence</dt>
                        <dd>
                          {sensors.find((s) => s.id === z.master_id)?.name ||
                            "À sélectionner"}
                        </dd>
                      </div>
                      <div>
                        <dt>Extérieur</dt>
                        <dd>
                          {z.weather.temperature == null
                            ? "—"
                            : z.weather.temperature.toFixed(1) + " °C"}
                        </dd>
                      </div>
                      <div>
                        <dt>Pertes estimées</dt>
                        <dd>{z.loss_wk.toFixed(1)} W/°C</dd>
                      </div>
                      <div>
                        <dt>Calibration</dt>
                        <dd>
                          {z.learning_windows
                            ? z.learning_windows + " fenêtres"
                            : "Estimation initiale"}
                        </dd>
                      </div>
                    </dl>
                    <p>{z.learning_reason}</p>
                    {z.weather.error && <p>{z.weather.error}</p>}
                  </details>
                </article>
              );
            })}
          </div>
          <p className="source-note">
            Météo :{" "}
            <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
              Open-Meteo
            </a>
          </p>
        </>
      ) : (
        <>
          <div className="section-head">
            <h2>Thermostats</h2>
            {saveButton}
          </div>
          <article className="device">
            <div className="grid two">
              <div>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={config.enabled}
                    onChange={(e) =>
                      update((c) => {
                        c.enabled = e.target.checked;
                      })
                    }
                  />{" "}
                  Activer les thermostats
                </label>
                <label>
                  Fonctionnement
                  <select
                    value={config.mode}
                    onChange={(e) =>
                      update((c) => {
                        c.mode = e.target.value;
                      })
                    }
                  >
                    <option value="observe">
                      Simulation · observer les puissances proposées
                    </option>
                    <option value="control">
                      Pilotage réel · appliquer aux mineurs compatibles
                    </option>
                  </select>
                </label>
                <label>
                  Consigne globale (°C)
                  <input
                    type="number"
                    min={5}
                    max={26}
                    step={0.1}
                    value={config.target}
                    onChange={(e) =>
                      update((c) => {
                        c.target = Number(e.target.value);
                      })
                    }
                  />
                </label>
              </div>
              <details className="disclosure advanced">
                <summary>Limites et temporisation</summary>
                {(
                  [
                    {
                      key: "band",
                      label: "Hystérésis (°C)",
                      min: 0.1,
                      max: 2,
                      step: 0.1,
                    },
                    {
                      key: "max_temperature",
                      label: "Plafond de sécurité ambiant (°C)",
                      min: 15,
                      max: 35,
                      step: 0.5,
                    },
                    {
                      key: "interval_seconds",
                      label: "Intervalle minimum de commande (secondes)",
                      min: 60,
                      max: 3600,
                      step: 30,
                    },
                    {
                      key: "preset_hold_seconds",
                      label: "Temps minimum entre presets (secondes)",
                      min: 60,
                      max: 3600,
                      step: 60,
                    },
                    {
                      key: "recovery_minutes",
                      label: "Horizon de retour à la consigne (minutes)",
                      min: 30,
                      max: 360,
                      step: 15,
                    },
                    {
                      key: "anticipation_minutes",
                      label: "Anticipation de la température (minutes)",
                      min: 1,
                      max: 30,
                      step: 1,
                    },
                  ] as const
                ).map((field) => (
                  <label key={field.key}>
                    {field.label}
                    <input
                      aria-label={field.label}
                      type="number"
                      min={field.min}
                      max={field.max}
                      step={field.step}
                      value={config[field.key]}
                      onChange={(e) =>
                        update((c) => {
                          c[field.key] = Number(e.target.value);
                        })
                      }
                    />
                  </label>
                ))}
              </details>
            </div>
            <p className="muted">
              Désactiver le thermostat arrête les mineurs pilotés.
            </p>
          </article>
          <article className="device">
            <h3>Horaires du thermostat</h3>
            <label>
              Fuseau horaire
              <input
                value={config.timezone}
                onChange={(e) =>
                  update((c) => {
                    c.timezone = e.target.value;
                  })
                }
                placeholder="Europe/Paris"
              />
            </label>
            <ScheduleEditor
              value={config.schedule}
              fallback={config.target}
              onChange={(slots) =>
                update((c) => {
                  c.schedule = slots;
                })
              }
            />
          </article>
          <h2 className="thermal-heading">Presets et puissances mesurées</h2>
          <p className="muted">
            Renseignez les consommations stabilisées à la prise pour chaque
            palier.
          </p>
          {miners.map((m) => (
            <article className="device" key={m.id}>
              <div className="section-head">
                <h3>{m.name}</h3>
                <button
                  className="outline"
                  disabled={!m.online || busy}
                  onClick={() => void presets(m)}
                >
                  Charger les presets de {m.name}
                </button>
              </div>
              {(config.preset_profiles[m.id] || []).map((level, index) => (
                <div className="preset-calibration" key={index}>
                  <label>
                    Preset de {m.name} {index + 1}
                    <select
                      value={level.id}
                      onChange={(e) =>
                        update((c) => {
                          c.preset_profiles[m.id][index].id = e.target.value;
                        })
                      }
                    >
                      {[
                        ...(available[m.id] || []),
                        ...((available[m.id] || []).some(
                          (p) => p.id === level.id,
                        )
                          ? []
                          : [{ id: level.id, name: level.id }]),
                      ].map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Puissance mesurée de {m.name} {index + 1} (W)
                    <input
                      type="number"
                      min={1}
                      max={100000}
                      value={level.watts}
                      onChange={(e) =>
                        update((c) => {
                          c.preset_profiles[m.id][index].watts = Number(
                            e.target.value,
                          );
                        })
                      }
                    />
                  </label>
                  <button
                    className="outline danger"
                    onClick={() =>
                      update((c) => {
                        c.preset_profiles[m.id].splice(index, 1);
                      })
                    }
                  >
                    Retirer ce palier
                  </button>
                </div>
              ))}
              <button
                className="outline"
                disabled={!available[m.id]?.length}
                onClick={() =>
                  update((c) => {
                    const levels = (c.preset_profiles[m.id] ??= []);
                    const p = available[m.id]?.find(
                      (p) => !levels.some((x) => x.id === p.id),
                    );
                    if (p) levels.push({ id: p.id, watts: 0 });
                  })
                }
              >
                Ajouter un palier pour {m.name}
              </button>
            </article>
          ))}
          <h2 className="thermal-heading">Logements</h2>
          {layout.houses.map((h) => {
            const b = config.buildings[h.id];
            if (!b) return null;
            return (
              <article className="device thermal-building" key={h.id}>
                <h3>{h.name}</h3>
                <div className="grid two">
                  <label>
                    Type
                    <select
                      value={b.kind}
                      onChange={(e) =>
                        buildingChange(h.id, { kind: e.target.value })
                      }
                    >
                      <option value="house">Maison</option>
                      <option value="apartment">Appartement</option>
                    </select>
                  </label>
                  <label>
                    Isolation estimée
                    <select
                      value={b.insulation}
                      onChange={(e) =>
                        buildingChange(h.id, { insulation: e.target.value })
                      }
                    >
                      <option value="good">Bonne</option>
                      <option value="average">Moyenne</option>
                      <option value="poor">Faible</option>
                    </select>
                  </label>
                </div>
                <div className="location-search">
                  <label>
                    Localité
                    <input
                      value={b.location}
                      onChange={(e) =>
                        buildingChange(h.id, { location: e.target.value })
                      }
                    />
                  </label>
                  <button
                    className="outline"
                    disabled={busy}
                    onClick={() => void search(h.id)}
                  >
                    Rechercher
                  </button>
                </div>
                {(searches[h.id] || []).map((p, index) => (
                  <button
                    className="equipment-row"
                    key={index}
                    onClick={() => {
                      buildingChange(h.id, {
                        location: [p.name, p.admin1, p.country]
                          .filter(Boolean)
                          .join(", "),
                        latitude: p.latitude,
                        longitude: p.longitude,
                      });
                      setSearches((v) => ({ ...v, [h.id]: [] }));
                    }}
                  >
                    {p.name} · {p.admin1} · {p.country}
                  </button>
                ))}
                <details className="disclosure">
                  <summary>Coordonnées</summary>
                  <div className="grid two">
                    {(["latitude", "longitude"] as const).map((key) => (
                      <label key={key}>
                        {key === "latitude" ? "Latitude" : "Longitude"}
                        <input
                          type="number"
                          step={0.00001}
                          value={b[key] ?? ""}
                          onChange={(e) =>
                            buildingChange(h.id, {
                              [key]:
                                e.target.value === ""
                                  ? null
                                  : Number(e.target.value),
                            })
                          }
                        />
                      </label>
                    ))}
                  </div>
                </details>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={b.weather}
                    onChange={(e) =>
                      buildingChange(h.id, { weather: e.target.checked })
                    }
                  />{" "}
                  Utiliser la météo de cette localisation
                </label>
              </article>
            );
          })}
          <h2 className="thermal-heading">Pièces</h2>
          <div className="grid two">
            {layout.rooms.map((r) => {
              const p = config.rooms[r.id];
              if (!p) return null;
              return (
                <article className="device" key={r.id}>
                  <h3>{r.name}</h3>
                  <div className="grid two">
                    <label>
                      Surface (m²)
                      <input
                        type="number"
                        min={1}
                        max={2000}
                        step={0.5}
                        value={p.area}
                        onChange={(e) =>
                          roomChange(r.id, { area: Number(e.target.value) })
                        }
                      />
                    </label>
                    <label>
                      Hauteur (m)
                      <input
                        type="number"
                        min={1.8}
                        max={10}
                        step={0.1}
                        value={p.height}
                        onChange={(e) =>
                          roomChange(r.id, { height: Number(e.target.value) })
                        }
                      />
                    </label>
                  </div>
                  <label>
                    Autre chauffage
                    <select
                      value={p.other_heating}
                      onChange={(e) =>
                        roomChange(r.id, {
                          other_heating: e.target.value,
                          other_watts: 0,
                          other_known: e.target.value === "none",
                        })
                      }
                    >
                      {[
                        ["none", "Aucun"],
                        ["electric", "Radiateur électrique"],
                        ["heatpump", "Pompe à chaleur"],
                        ["central", "Chauffage central"],
                        ["wood", "Bois / poêle"],
                        ["other", "Autre"],
                      ].map(([v, label]) => (
                        <option key={v} value={v}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  {p.other_heating !== "none" && (
                    <>
                      <label>
                        Chaleur réellement apportée estimée (W)
                        <input
                          type="number"
                          value={p.other_watts}
                          onChange={(e) =>
                            roomChange(r.id, {
                              other_watts: Number(e.target.value),
                            })
                          }
                        />
                      </label>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={p.other_known}
                          onChange={(e) =>
                            roomChange(r.id, { other_known: e.target.checked })
                          }
                        />{" "}
                        Apport connu et constant pendant l’apprentissage
                      </label>
                    </>
                  )}
                  <details className="disclosure">
                    <summary>Inertie thermique</summary>
                    <label>
                      Inertie estimée (Wh/m³/°C)
                      <input
                        type="number"
                        min={5}
                        max={100}
                        value={p.inertia}
                        onChange={(e) =>
                          roomChange(r.id, { inertia: Number(e.target.value) })
                        }
                      />
                    </label>
                  </details>
                </article>
              );
            })}
          </div>
          <div className="section-head thermal-heading">
            <h2>Zones</h2>
            <select
              value={selectedHouse}
              onChange={(e) => setSelectedHouse(e.target.value)}
            >
              <option value="">Premier logement</option>
              {layout.houses.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name}
                </option>
              ))}
            </select>
            <button
              className="outline"
              disabled={!layout.rooms.length}
              onClick={() =>
                update((c) => {
                  const h = selectedHouse || layout.houses[0]?.id;
                  if (!h) return;
                  const room = layout.rooms.find(
                    (r) =>
                      r.house_id === h &&
                      !c.zones.some((z) => z.room_ids.includes(r.id)),
                  );
                  c.zones.push({
                    id: createID(),
                    name: room?.name || "Nouvelle zone",
                    house_id: h,
                    room_ids: room ? [room.id] : [],
                    master_id: "",
                    enabled: false,
                    target: null,
                    schedule: [],
                  });
                })
              }
            >
              + Ajouter une zone
            </button>
          </div>
          {config.zones.map((z) => (
            <article className="device thermal-building" key={z.id}>
              <div className="section-head">
                <label>
                  Nom de la zone
                  <input
                    value={z.name}
                    onChange={(e) => zoneChange(z.id, { name: e.target.value })}
                  />
                </label>
                <button
                  className="outline danger"
                  onClick={() =>
                    update((c) => {
                      c.zones = c.zones.filter((v) => v.id !== z.id);
                    })
                  }
                >
                  Retirer
                </button>
              </div>
              <div className="grid two">
                <div>
                  <fieldset>
                    <legend>Pièces de la zone</legend>
                    {layout.rooms
                      .filter((r) => r.house_id === z.house_id)
                      .map((r) => (
                        <label className="check" key={r.id}>
                          <input
                            type="checkbox"
                            checked={z.room_ids.includes(r.id)}
                            disabled={config.zones.some(
                              (other) =>
                                other.id !== z.id &&
                                other.room_ids.includes(r.id),
                            )}
                            onChange={(e) =>
                              zoneChange(z.id, {
                                room_ids: e.target.checked
                                  ? [...z.room_ids, r.id]
                                  : z.room_ids.filter((id) => id !== r.id),
                                master_id: "",
                              })
                            }
                          />{" "}
                          {r.name}
                        </label>
                      ))}
                  </fieldset>
                  <label>
                    Capteur master
                    <select
                      value={z.master_id}
                      onChange={(e) =>
                        zoneChange(z.id, { master_id: e.target.value })
                      }
                    >
                      <option value="">
                        {probes(z).length === 1
                          ? "Automatique : " + probes(z)[0].name
                          : "Choisir la référence"}
                      </option>
                      {probes(z).map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div>
                  <label>
                    Consigne locale (°C)
                    <input
                      type="number"
                      min={5}
                      max={26}
                      step={0.1}
                      value={z.target ?? ""}
                      onChange={(e) =>
                        zoneChange(z.id, {
                          target:
                            e.target.value === ""
                              ? null
                              : Number(e.target.value),
                        })
                      }
                      placeholder={"Globale : " + config.target + " °C"}
                    />
                  </label>
                  <ScheduleEditor
                    value={z.schedule}
                    fallback={z.target ?? config.target}
                    onChange={(slots) => zoneChange(z.id, { schedule: slots })}
                  />
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={z.enabled}
                      onChange={(e) =>
                        zoneChange(z.id, { enabled: e.target.checked })
                      }
                    />{" "}
                    Réguler cette zone
                  </label>
                </div>
              </div>
            </article>
          ))}
          {saveButton}
        </>
      )}
    </section>
  );
}
