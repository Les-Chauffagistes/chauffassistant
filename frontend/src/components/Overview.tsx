import { useEffect, useRef, useState } from "react";
import type { Config, State, Zone } from "../models/heating";
import type { Equipment } from "../models/installation";
import { api } from "../lib/api";
import { HistoryChart, type ChartSample } from "./HistoryChart";
import { ScheduleEditor } from "./ScheduleEditor";

type Heating = { config: Config; zones: State[] };
const endpoint = "/api/v1/heating";
export function useHeatingOverview(refreshing: boolean) {
  const [data, set] = useState<Heating>();
  const [error, fail] = useState("");
  const [revision, reload] = useState(0);
  useEffect(() => {
    if (refreshing) return;
    let alive = true;
    async function read() {
      try {
        const response = await api<Heating>(endpoint);
        if (alive) {
          set(response);
          fail("");
        }
      } catch (e) {
        if (alive) {
          fail(String(e));
          set(undefined);
        }
      }
    }
    void read();
    const timer = setInterval(read, 30000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [refreshing, revision]);
  return { data, error, refresh: () => reload((v) => v + 1) };
}
const modes: Record<string, string> = {
  off: "En pause",
  blocked: "À configurer",
  safe: "Sécurité",
  observe: "Simulation",
  holding: "À température",
  heating: "En chauffe",
};
export function RoomTarget({
  zone,
  heating,
  edit,
}: {
  zone: Zone;
  heating: Heating;
  edit: (delta: number) => void;
}) {
  const state = heating.zones.find((s) => s.id === zone.id);
  const base = zone.target ?? heating.config.target;
  return (
    <div className="target-box">
      <div>
        <strong>{zone.name}</strong> ·{" "}
        <span>
          {!zone.enabled || !heating.config.enabled
            ? "En pause"
            : (modes[state?.state ?? ""] ?? "En attente")}
        </span>
      </div>
      <div className="target-buttons">
        <button
          className="outline"
          aria-label={"Diminuer la consigne de " + zone.name}
          disabled={base <= 5}
          onClick={() => edit(-0.5)}
        >
          −
        </button>
        <button className="outline" onClick={() => edit(0)}>
          Consigne {base} °C
        </button>
        <button
          className="outline"
          aria-label={"Augmenter la consigne de " + zone.name}
          disabled={base >= 26}
          onClick={() => edit(0.5)}
        >
          +
        </button>
      </div>
      {state && state.target !== base && (
        <small>Consigne en cours · {state.target} °C</small>
      )}
      <button className="plan-link" onClick={() => edit(0)}>
        Programmation ›
      </button>
    </div>
  );
}
export function ZoneDialog({
  zone,
  config,
  rooms,
  delta,
  close,
}: {
  zone: Zone;
  config: Config;
  rooms: string;
  delta: number;
  close: (saved: boolean) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [target, set] = useState<number | null>(
    delta
      ? Math.min(26, Math.max(5, (zone.target ?? config.target) + delta))
      : zone.target,
  );
  const [schedule, change] = useState(zone.schedule ?? []);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  async function save() {
    wait(true);
    try {
      const latest = (await api<Heating>(endpoint)).config;
      const current = latest.zones.find((z) => z.id === zone.id);
      if (
        !current ||
        JSON.stringify(current) !== JSON.stringify(zone) ||
        latest.target !== config.target ||
        JSON.stringify(latest.schedule) !== JSON.stringify(config.schedule)
      )
        throw new Error("La zone a changé. Fermez puis rouvrez le réglage.");
      current.target = target;
      current.schedule = schedule;
      await api(endpoint, "PUT", latest);
      close(true);
    } catch (e) {
      fail(String(e));
      wait(false);
    }
  }
  return (
    <dialog
      className="zone-dialog"
      aria-labelledby="zone-name"
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close(false);
      }}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <h2 id="zone-name">{zone.name}</h2>
        <p>Pièces concernées · {rooms}</p>
        <label>
          Consigne hors programmation (°C)
          <input
            type="number"
            step=".1"
            min="5"
            max="26"
            placeholder={"Globale · " + config.target}
            value={target ?? ""}
            onChange={(e) =>
              set(e.target.value === "" ? null : Number(e.target.value))
            }
          />
        </label>
        <p className="muted">
          Laissez vide pour suivre la consigne globale. Les plages horaires
          restent prioritaires.
        </p>
        <ScheduleEditor
          value={schedule}
          fallback={target ?? config.target}
          onChange={change}
        />
        {error && <p role="alert">{error}</p>}
        <div className="target-buttons">
          <button
            type="button"
            className="outline"
            disabled={busy}
            onClick={() => close(false)}
          >
            Annuler
          </button>
          <button className="primary" disabled={busy}>
            Enregistrer
          </button>
        </div>
      </form>
    </dialog>
  );
}
type Reading = { time: string; data?: { state: string; temperature?: number } };
export function Trend({ sensors }: { sensors: Equipment[] }) {
  const probes = sensors.filter(
    (s) => s.type !== "power_sensor" && s.temperature != null,
  );
  const [selected, select] = useState("");
  const id = probes.find((p) => p.id === selected)?.id ?? probes[0]?.id;
  const [hours, period] = useState(24);
  const [samples, set] = useState<ChartSample[]>([]);
  const [error, fail] = useState("");
  useEffect(() => {
    if (!id) return;
    let alive = true;
    set([]);
    fail("");
    function read() {
      const query = new URLSearchParams({
        kind: "sensor",
        id,
        since: new Date(Date.now() - hours * 3600000).toISOString(),
      });
      api<Reading[]>("/api/v1/history?" + query)
        .then((rows) => {
          if (alive) {
            set(
              rows.map(({ time, data }) => ({
                time,
                value:
                  data?.state === "online" ? (data.temperature ?? null) : null,
              })),
            );
            fail("");
          }
        })
        .catch((e) => {
          if (alive) fail(String(e));
        });
    }
    read();
    const timer = setInterval(read, 300000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [id, hours]);
  if (!id) return null;
  return (
    <section className="trend">
      <div className="trend-top">
        <h2>Température</h2>
        <select
          aria-label="Capteur de la courbe"
          value={id}
          onChange={(e) => select(e.target.value)}
        >
          {probes.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <div>
          {[6, 24, 168].map((h) => (
            <button
              key={h}
              className="outline"
              aria-pressed={hours === h}
              onClick={() => period(h)}
            >
              {h === 168 ? "7 j" : h + " h"}
            </button>
          ))}
        </div>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        <HistoryChart
          key={id + hours}
          samples={samples}
          metric="température"
          label="Température ambiante"
          unit="°C"
        />
      )}
    </section>
  );
}
