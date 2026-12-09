import { useEffect, useMemo, useState } from "react";
import type { Equipment, Installation } from "../models/installation";
import { HistoryChart } from "./HistoryChart";
import { api } from "../lib/api";
type Entry = {
  time: string;
  id: string;
  kind: string;
  name: string;
  action?: string;
  house_id?: string;
  room_id?: string;
  data?: Record<string, unknown> & { status?: Record<string, unknown> };
};
export function HistoryPanel({
  layout,
  miners,
  sensors,
  initialID,
  initialKind,
}: {
  layout: Installation;
  miners: Equipment[];
  sensors: Equipment[];
  initialID: string;
  initialKind: string;
}) {
  const [entries, setEntries] = useState<Entry[]>([]),
    [id, setID] = useState(initialID),
    [kind, setKind] = useState(initialKind),
    [hours, setHours] = useState("24"),
    [house, setHouse] = useState(""),
    [room, setRoom] = useState(""),
    [metric, setMetric] = useState("temperature"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let alive = true;
    setBusy(true);
    const query = new URLSearchParams({
      since: new Date(Date.now() - Number(hours) * 3600000).toISOString(),
      id,
      kind,
      house,
      room,
    });
    api<Entry[]>("/api/v1/history?" + query)
      .then((value) => {
        if (alive) {
          setEntries(value);
          setError("");
        }
      })
      .catch((e) => {
        if (alive) setError(String(e));
      })
      .finally(() => {
        if (alive) setBusy(false);
      });
    return () => {
      alive = false;
    };
  }, [id, kind, hours, house, room, refresh]);
  const plug =
    sensors.some((s) => s.id === id && s.type === "power_sensor") ||
    entries.some((e) => e.id === id && e.data?.type === "power_sensor");
  useEffect(
    () =>
      setMetric(
        plug
          ? "power_watts"
          : kind === "miner"
            ? "hashrate_ths"
            : "temperature",
      ),
    [id, kind, plug],
  );
  const equipment = useMemo(
    () =>
      Array.from(
        new Map(
          [
            ...miners.filter(() => !kind || kind === "miner"),
            ...sensors.filter(() => !kind || kind === "sensor"),
            ...entries.filter(
              (e) => (!kind || kind === "zone") && e.kind === "zone",
            ),
          ].map((e) => [e.id, { id: e.id, name: e.name }]),
        ).values(),
      ),
    [miners, sensors, entries, kind],
  );
  function value(e: Entry): number | null {
    if (e.action) return null;
    const data = e.kind === "miner" ? e.data?.status : e.data;
    if (e.kind === "miner" && (!e.data?.online || !data)) return null;
    if (e.kind === "sensor" && e.data?.state !== "online") return null;
    const flags: Record<string, string> = {
      power_watts: "power_available",
      hashrate_ths: "hashrate_available",
      temperature: "temperature_available",
    };
    if (e.kind === "miner" && flags[metric] && !data?.[flags[metric]])
      return null;
    if (e.kind === "zone" && metric === "power_watts" && !data?.power_available)
      return null;
    const v =
      data?.[
        e.kind === "sensor" && metric === "power_watts" ? "power" : metric
      ];
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  }
  const samples = entries
    .filter((e) => e.id === id && !e.action)
    .map((e) => ({ time: e.time, value: value(e) }));
  const metricLabels: Record<string, string> = {
    temperature: "Température",
    humidity: "Humidité",
    battery: "Batterie",
    power_watts: "Puissance",
    demand_watts: "Besoin thermique",
    loss_wk: "Déperdition estimée",
    hashrate_ths: "Hashrate",
    energy: "Énergie cumulée",
    voltage: "Tension",
    current: "Courant",
  };
  const units: Record<string, string> = {
    temperature: "°C",
    humidity: "%",
    battery: "%",
    power_watts: "W",
    demand_watts: "W",
    loss_wk: "W/°C",
    hashrate_ths: "TH/s",
    energy: "kWh",
    voltage: "V",
    current: "A",
  };
  function exportCSV() {
    const rows = [
      ["Date", "Type", "Équipement", "Maison", "Pièce", "Action", "Données"],
      ...entries.map((e) => [
        e.time,
        e.kind,
        e.name,
        e.house_id || "",
        e.room_id || "",
        e.action || "",
        JSON.stringify(e.data),
      ]),
    ];
    const csv = rows
      .map((row) =>
        row.map((v) => '"' + String(v).replace(/"/g, '""') + '"').join(";"),
      )
      .join("\n");
    const url = URL.createObjectURL(
      new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "chauffassistant-historique.csv";
    link.click();
    URL.revokeObjectURL(url);
  }
  const numeric = (value: unknown, digits = 1, suffix = "") =>
    typeof value === "number" ? value.toFixed(digits) + suffix : "—";
  function reading(e: Entry) {
    const d = e.data;
    if (e.action) {
      const details =
        d?.parameters && typeof d.parameters === "object"
          ? Object.entries(d.parameters)
              .map(([key, value]) => `${key}=${value}`)
              .join(", ")
          : "";
      return [
        e.action,
        d?.source === "cloud"
          ? "Cloud"
          : d?.source === "local"
            ? "API locale · non authentifié"
            : "",
        typeof d?.client_ip === "string" ? `IP ${d.client_ip}` : "",
        details,
        typeof d?.http_status === "number" ? `HTTP ${d.http_status}` : "",
      ]
        .filter(Boolean)
        .join(" · ");
    }
    if (e.kind === "miner")
      return `${d?.online ? "En ligne" : "Hors ligne"} · ${d?.online && d.status?.hashrate_available ? numeric(d.status.hashrate_ths, 2, " TH/s") : "—"} · ${d?.online && d.status?.power_available ? (d.status.power_estimated ? "≈ " : "") + numeric(d.status.power_watts, 0, " W") : "—"}`;
    if (e.kind === "zone")
      return `${numeric(d?.temperature, 1, " °C")} → ${d?.target} °C · ${d?.reason}`;
    if (d?.type === "power_sensor")
      return `${numeric(d.power, 1, " W")} · ${numeric(d.energy, 1, " kWh")} · ${numeric(d.voltage, 1, " V")} · ${numeric(d.current, 3, " A")} · ${d.state === "online" ? "À jour" : d.state === "stale" ? "Obsolète" : "Hors ligne"}`;
    return `${numeric(d?.temperature, 1, " °C")} · ${numeric(d?.humidity, 0, " %")} · ${d?.state === "online" ? "À jour" : "Hors ligne"}`;
  }
  return (
    <section>
      <div className="section-head">
        <div>
          <h2>Mesures et activité</h2>
          <p className="muted">30 jours · données locales</p>
        </div>
        <button
          className="outline"
          disabled={busy}
          onClick={() => setRefresh((n) => n + 1)}
        >
          Actualiser
        </button>
      </div>
      <div className="history-filters">
        <label>
          Période
          <select value={hours} onChange={(e) => setHours(e.target.value)}>
            {[
              ["1", "1 heure"],
              ["24", "24 heures"],
              ["168", "7 jours"],
              ["720", "30 jours"],
            ].map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          Type
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setID("");
            }}
          >
            {[
              ["", "Tout"],
              ["miner", "Minage"],
              ["sensor", "Capteurs"],
              ["installation", "Configuration"],
              ["zone", "Thermostats"],
            ].map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          Équipement
          <select value={id} onChange={(e) => setID(e.target.value)}>
            <option value="">Tous</option>
            {equipment.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Maison
          <select
            value={house}
            onChange={(e) => {
              setHouse(e.target.value);
              setRoom("");
            }}
          >
            <option value="">Toutes</option>
            {layout.houses.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Pièce
          <select value={room} onChange={(e) => setRoom(e.target.value)}>
            <option value="">Toutes</option>
            {layout.rooms
              .filter((r) => !house || r.house_id === house)
              .map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
          </select>
        </label>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {busy && <p role="status">Chargement…</p>}
      {id && (
        <div className="device chart">
          <label className="compact">
            Mesure
            <select
              aria-label="Mesure"
              value={metric}
              onChange={(e) => setMetric(e.target.value)}
            >
              {[
                ["temperature", "Température"],
                ["power_watts", "Puissance"],
                ["hashrate_ths", "Hashrate"],
                ["energy", "Énergie cumulée"],
                ["voltage", "Tension"],
                ["current", "Courant"],
                ["humidity", "Humidité"],
                ["battery", "Batterie"],
                ["demand_watts", "Besoin thermique"],
                ["loss_wk", "Déperdition estimée"],
              ].map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          <HistoryChart
            key={`${id}/${metric}/${hours}/${house}/${room}`}
            samples={samples}
            metric={metric}
            label={metricLabels[metric] || metric}
            unit={units[metric] || ""}
          />
        </div>
      )}
      <div className="section-head">
        <p className="muted">{entries.length} relevé(s) et événement(s)</p>
        <button
          className="outline"
          disabled={!entries.length}
          onClick={exportCSV}
        >
          Exporter en CSV
        </button>
      </div>
      <div className="table-scroll" role="region" aria-label="Tableau des relevés" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Équipement</th>
              <th>Type</th>
              <th>Mesure / événement</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e, index) => (
              <tr key={index}>
                <td>{new Date(e.time).toLocaleString("fr-FR")}</td>
                <td>{e.name}</td>
                <td>
                  {e.kind === "miner"
                    ? "Minage"
                    : e.kind === "sensor"
                      ? "Capteur"
                      : e.kind === "zone"
                        ? "Thermostat"
                        : "Configuration"}
                </td>
                <td>{reading(e)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
