import { useEffect, useState } from "react";
import type { State } from "../models/heating";
import type { Equipment } from "../models/installation";

const labels: Record<string, string> = {
  off: "En pause",
  blocked: "À configurer",
  safe: "Sécurité",
  observe: "Simulation",
  holding: "À température",
  heating: "En chauffe",
  waiting_sensor: "En attente du capteur",
};
export function zoneLabel(zone: State) {
  if (
    zone.state === "holding" &&
    zone.temperature != null &&
    zone.temperature < zone.target
  )
    return "Maintien";
  return labels[zone.state] ?? zone.state;
}

const operations: Record<string, string> = {
  running: "En marche",
  idle: "Au repos",
  paused: "En pause",
  fault: "En défaut",
  not_ready: "En préparation",
  disconnected: "Déconnecté",
};
export function minerReading(miner?: Equipment) {
  if (!miner) return "État indisponible";
  if (!miner.online) return "Hors ligne";
  const s = miner.status;
  const rate = s?.hashrate_available ? s.hashrate_ths : null;
  const live =
    rate != null &&
    rate > 0 &&
    (!s?.operating_state || s.operating_state === "running");
  return [
    live ? "En minage" : (operations[s?.operating_state ?? ""] ?? "En ligne"),
    rate != null
      ? rate.toLocaleString("fr-FR", { maximumFractionDigits: 3 }) + " TH/s"
      : "",
    s?.power_available && !(live && s.power_watts === 0)
      ? (s.power_estimated ? "≈ " : "") + Math.round(s.power_watts) + " W"
      : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

function duration(seconds: number) {
  if (seconds < 60) return seconds + " s";
  const minutes = Math.floor(seconds / 60);
  return minutes < 60
    ? minutes + " min"
    : Math.floor(minutes / 60) + " h " + (minutes % 60) + " min";
}

export function ZoneReading({
  zone,
  sensor,
  simulation,
}: {
  zone: State;
  sensor?: Equipment;
  simulation: boolean;
}) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);
  const seen = Date.parse(zone.sensor_last_seen ?? "");
  const age = Number.isFinite(seen)
    ? Math.max(0, Math.floor((now - seen) / 1000))
    : null;
  const left =
    age != null && zone.sensor_timeout_seconds != null
      ? zone.sensor_timeout_seconds - age
      : null;
  const waiting = zone.state === "waiting_sensor";
  if (!zone.master_id) return null;
  return (
    <div className="zone-reading">
      <div>
        <strong>{sensor?.name ?? "Sonde de référence"}</strong> ·{" "}
        {age == null ? (
          "Aucun relevé daté"
        ) : (
          <>
            Dernier relevé il y a {duration(age)} à{" "}
            {new Date(seen).toLocaleTimeString("fr-FR")}
          </>
        )}
      </div>
      {waiting && (
        <p>
          La température affichée est ancienne.{" "}
          {simulation
            ? "Simulation active."
            : "Les réglages en cours sont conservés."}
          {left != null && (
            <b>
              {left > 0
                ? "Sans nouveau relevé, " +
                  (simulation
                    ? "seuil de sécurité"
                    : "demande d’arrêt de sécurité") +
                  " dans " +
                  duration(left) +
                  "."
                : "Délai écoulé · en attente du prochain contrôle."}
            </b>
          )}
        </p>
      )}
    </div>
  );
}
