import { RoomTarget, ZoneDialog, Trend, useHeatingOverview } from "./Overview";
import type { Config, Zone } from "../models/heating";
import { Icon } from "./Icon";
import { useState } from "react";
import type { Installation, Equipment } from "../models/installation";
export function PlugControls({
  item,
  busy,
  onSwitch,
}: {
  item: Equipment;
  busy?: boolean;
  onSwitch: (id: string, state: string) => void;
}) {
  if (!item.switchable) return null;
  const online = item.state === "online",
    state = item.relay_state;
  return (
    <div className="plug-controls">
      <span>
        {state === "ON"
          ? "Allumée"
          : state === "OFF"
            ? "Éteinte"
            : "État inconnu"}
      </span>
      <button
        className="outline"
        disabled={busy || !online || state === "ON"}
        aria-label={"Allumer " + item.name}
        onClick={() => onSwitch(item.id, "ON")}
      >
        Allumer
      </button>
      <button
        className="outline"
        disabled={busy || !online || state === "OFF"}
        aria-label={"Éteindre " + item.name}
        onClick={() => onSwitch(item.id, "OFF")}
      >
        Éteindre
      </button>
    </div>
  );
}
export function Dashboard({
  layout,
  miners,
  sensors,
  busy,
  onSwitch,
  onSettings,
  onHistory,
}: {
  layout: Installation;
  miners: Equipment[];
  sensors: Equipment[];
  busy: boolean;
  onSwitch: (id: string, state: string) => void;
  onSettings: () => void;
  onHistory: (id: string, kind: string) => void;
}) {
  const [selected, setSelected] = useState("");
  const { data, error, refresh } = useHeatingOverview(busy);
  const [dialog, open] = useState<{
    zone: Zone;
    config: Config;
    delta: number;
  } | null>(null);
  const [saved, notice] = useState("");
  const inRoom = (items: Equipment[], kind: string, room: string) =>
    items.filter((e) =>
      layout.assignments.some(
        (a) => a.id === e.id && a.kind === kind && a.room_id === room,
      ),
    );
  const unassigned = (items: Equipment[], kind: string) =>
    items.filter(
      (e) => !layout.assignments.some((a) => a.id === e.id && a.kind === kind),
    );
  const sensorValue = (s: Equipment) =>
    s.type === "power_sensor"
      ? s.state === "online" && s.power != null
        ? s.power.toFixed(1) + " W"
        : "—"
      : s.state === "online" && s.temperature != null
        ? s.temperature.toFixed(1) + " °C"
        : "—";
  const equipment = (items: Equipment[], kind: string) =>
    items.map((item) => (
      <div key={item.id}>
        <button
          className="equipment-row"
          aria-label={"Historique de " + item.name}
          onClick={() => onHistory(item.id, kind)}
        >
          <span>
            <strong>{item.name}</strong>
            <small>
              {kind === "miner" ? "Mineur" : "Capteur"} ·{" "}
              {kind === "miner"
                ? item.online
                  ? "En ligne"
                  : "Hors ligne"
                : item.state === "online"
                  ? "En ligne"
                  : item.state === "stale"
                    ? "Mesure obsolète"
                    : "Hors ligne"}
            </small>
          </span>
          <span>
            {kind === "miner"
              ? item.online && item.status?.hashrate_available
                ? item.status.hashrate_ths.toFixed(2) + " TH/s"
                : "—"
              : sensorValue(item)}
          </span>
          <span aria-hidden="true">↗</span>
        </button>
        <PlugControls item={item} busy={busy} onSwitch={onSwitch} />
      </div>
    ));
  return (
    <div className="overview">
      {error && <p role="alert">Thermostats indisponibles · {error}</p>}
      {saved && (
        <p role="status" className="notice">
          {saved}
        </p>
      )}
      {dialog && (
        <ZoneDialog
          {...dialog}
          rooms={layout.rooms
            .filter((r) => dialog.zone.room_ids.includes(r.id))
            .map((r) => r.name)
            .join(", ")}
          close={(ok) => {
            if (ok) {
              refresh();
              notice(dialog.zone.name + " · Réglage enregistré");
            }
            open(null);
          }}
        />
      )}
      {layout.houses.length > 1 && (
        <label className="compact">
          Vue
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="">Toutes les maisons</option>
            {layout.houses.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <Trend
        sensors={sensors.filter(
          (s) =>
            !selected ||
            layout.assignments.some(
              (a) =>
                a.kind === "sensor" &&
                a.id === s.id &&
                layout.rooms.some(
                  (r) => r.id === a.room_id && r.house_id === selected,
                ),
            ),
        )}
      />
      {!layout.houses.length && (
        <section className="empty">
          <h2>Aucune maison</h2>
          <button className="primary" onClick={onSettings}>
            Ajouter une maison
          </button>
        </section>
      )}
      {layout.houses
        .filter((h) => !selected || h.id === selected)
        .map((h) => (
          <section className="house" key={h.id}>
            <div className="section-head">
              <h2>{h.name}</h2>
              <span className="muted">
                {layout.rooms.filter((r) => r.house_id === h.id).length} pièces
              </span>
            </div>
            <div className="rooms-list">
              {layout.rooms
                .filter((r) => r.house_id === h.id)
                .map((room) => {
                  const probes = inRoom(sensors, "sensor", room.id),
                    machines = inRoom(miners, "miner", room.id),
                    temps = probes.filter(
                      (s) => s.state === "online" && s.temperature != null,
                    ),
                    power = machines.filter(
                      (m) => m.online && m.status?.power_available,
                    ),
                    plugs = probes.filter(
                      (s) =>
                        s.type === "power_sensor" &&
                        s.state === "online" &&
                        s.power != null,
                    );
                  return (
                    <article key={room.id} className="device room">
                      <div className="section-head">
                        <h3>
                          <Icon name="Maisons" /> {room.name}
                        </h3>
                        <span className="room-temperature">
                          {temps.length
                            ? (
                                temps.reduce(
                                  (sum, s) => sum + s.temperature!,
                                  0,
                                ) / temps.length
                              ).toFixed(1) + " °C"
                            : "—"}
                        </span>
                      </div>
                      <p className="muted room-note">
                        {temps.length > 1 ? "Moyenne des capteurs" : "Ambiante"}
                      </p>
                      <div className="room-summary">
                        <span>
                          Chauffage ·{" "}
                          {power.length
                            ? power.reduce(
                                (sum, m) => sum + m.status!.power_watts,
                                0,
                              ) + " W"
                            : "—"}
                        </span>
                        {probes.some((s) => s.type === "power_sensor") && (
                          <span>
                            Prises ·{" "}
                            {plugs.length
                              ? plugs
                                  .reduce((sum, s) => sum + s.power!, 0)
                                  .toFixed(1) + " W"
                              : "—"}
                          </span>
                        )}
                        <span>
                          {machines.length} mineur
                          {machines.length > 1 ? "s" : ""} · {probes.length}{" "}
                          capteur{probes.length > 1 ? "s" : ""}
                        </span>
                      </div>
                      {data &&
                        data.config.zones
                          .filter((z) => z.room_ids.includes(room.id))
                          .map((zone) => (
                            <RoomTarget
                              key={zone.id}
                              zone={zone}
                              heating={data}
                              edit={(delta) => {
                                notice("");
                                open({ zone, config: data.config, delta });
                              }}
                            />
                          ))}
                      <div className="room-equipment">
                        {equipment(machines, "miner")}
                        {equipment(probes, "sensor")}
                      </div>
                      {!layout.assignments.some(
                        (a) => a.room_id === room.id,
                      ) && <p className="muted">Aucun équipement affecté.</p>}
                    </article>
                  );
                })}
            </div>
          </section>
        ))}
      {(unassigned(miners, "miner").length > 0 ||
        unassigned(sensors, "sensor").length > 0) && (
        <section className="house">
          <div className="section-head">
            <h2>Équipements non affectés</h2>
            <button className="outline" onClick={onSettings}>
              Organiser
            </button>
          </div>
          <div className="grid two">
            <article className="device">
              {equipment(unassigned(miners, "miner"), "miner")}
            </article>
            <article className="device">
              {equipment(unassigned(sensors, "sensor"), "sensor")}
            </article>
          </div>
        </section>
      )}
    </div>
  );
}
