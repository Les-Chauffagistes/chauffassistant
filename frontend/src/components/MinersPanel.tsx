import { useEffect, useRef, useState } from "react";
import type { Miner, Preset, PresetEditor } from "../models/equipment";
import { api } from "../lib/api";
type Discovery = {
  id: string;
  running: boolean;
  state: "idle" | "running" | "completed" | "failed" | "cancelled";
  target: string;
  total: number;
  completed: number;
  found: { id: string; name: string; ip_address?: string }[];
  error: string;
};
export function MinersPanel({
  miners,
  busy,
  onCommand,
  onRefresh,
}: {
  miners: Miner[];
  busy: boolean;
  onCommand: (id: string, action: string, body: object) => Promise<void>;
  onRefresh: () => Promise<void>;
}) {
  const [address, setAddress] = useState("");
  const [scan, setScan] = useState<Discovery | null>(null);
  const [scanStarting, setScanStarting] = useState(false);
  const [scanError, setScanError] = useState("");
  const lastResult = useRef("");
  const scanEpoch = useRef(0);
  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      let delay = 3000;
      try {
        const epoch = scanEpoch.current;
        const status = await api<Discovery>("/api/v1/devices/discovery");
        if (disposed || epoch !== scanEpoch.current) return;
        setScan(status);
        setScanError("");
        const result = `${status.id}:${status.found.length}:${status.state}`;
        if (status.id && result !== lastResult.current) {
          lastResult.current = result;
          await onRefresh();
        }
        delay = status.running ? 1000 : 5000;
      } catch {
        if (!disposed)
          setScanError(
            "Impossible de suivre la recherche. Nouvelle tentative en cours…",
          );
      } finally {
        if (!disposed) timer = setTimeout(() => void poll(), delay);
      }
    }
    void poll();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [onRefresh]);
  async function discover(host?: string) {
    scanEpoch.current++;
    setScanStarting(true);
    setScanError("");
    try {
      setScan(
        await api<Discovery>(
          "/api/v1/devices/discovery",
          "POST",
          host ? { host } : {},
        ),
      );
    } catch (error) {
      setScanError(String(error));
    } finally {
      setScanStarting(false);
    }
  }
  const [names, setNames] = useState<Record<string, string>>({}),
    [credentials, setCredentials] = useState<
      Record<string, { username: string; password: string }>
    >({}),
    [targets, setTargets] = useState<Record<string, number>>({}),
    [presets, setPresets] = useState<Record<string, Preset[]>>({}),
    [selected, setSelected] = useState<Record<string, string>>({}),
    [newIDs, setNewIDs] = useState<Record<string, string>>({}),
    [editors, setEditors] = useState<Record<string, PresetEditor>>({}),
    [error, setError] = useState(""),
    [working, setWorking] = useState(false);
  async function run(fn: () => Promise<void>) {
    setWorking(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(String(e));
    } finally {
      setWorking(false);
    }
  }
  async function loadPresets(m: Miner) {
    setPresets((p) => ({ ...p, [m.id]: [] }));
    const result = await api<Preset[]>(`/api/v1/devices/${m.id}/presets`);
    setPresets((p) => ({ ...p, [m.id]: result }));
  }
  async function editor(m: Miner, existing = false) {
    const result = await api<PresetEditor>(
      `/api/v1/devices/${m.id}/preset-editor` +
        (existing ? "?preset=" + encodeURIComponent(selected[m.id] || "") : ""),
    );
    if (!existing) {
      result.id = "";
      result.revision = "";
    }
    setEditors((e) => ({ ...e, [m.id]: result }));
  }
  function edit(id: string, patch: Partial<PresetEditor>) {
    setEditors((old) => ({ ...old, [id]: { ...old[id], ...patch } }));
  }
  const disabled = busy || working;
  const scanDisabled = disabled || scanStarting || !!scan?.running;
  return (
    <section>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="section-head">
        <h2>Mineurs</h2>
        <button
          className="outline"
          disabled={scanDisabled}
          onClick={() => void discover()}
        >
          {scan?.running || scanStarting
            ? "Recherche en cours…"
            : "Rechercher les mineurs"}
        </button>
      </div>
      {scanError && (
        <p className="error" role="alert">
          {scanError}
        </p>
      )}
      {scan && scan.state !== "idle" && (
        <div className="discovery-status">
          <p role="status" aria-live="polite">
            {scan.running
              ? "Recherche en cours"
              : scan.state === "failed"
                ? "Recherche interrompue"
                : "Recherche terminée"}
            {" : "}
            {scan.completed} / {scan.total} adresses vérifiées ·{" "}
            {scan.found.length} mineur(s) détecté(s).
          </p>
          <progress
            aria-label="Progression de la recherche des mineurs"
            value={scan.completed}
            max={Math.max(scan.total, 1)}
          />
          <p className="muted">Réseau analysé : {scan.target}</p>
          {scan.running && (
            <p>
              Les mineurs apparaissent au fur et à mesure. La recherche continue
              jusqu’à la dernière adresse.
            </p>
          )}
          {!!scan.found.length && (
            <ul aria-label="Mineurs détectés pendant la recherche">
              {scan.found.map((device) => (
                <li key={device.id}>
                  {device.name || device.id} · {device.ip_address}
                </li>
              ))}
            </ul>
          )}
          {scan.error && (
            <p className="error" role="alert">
              {scan.error}
            </p>
          )}
          {!scan.running && !scan.found.length && (
            <p>
              Vérifiez le réseau ci-dessous. Pour un réseau accessible par VPN,
              saisissez par exemple 192.168.1.0/24.
            </p>
          )}
        </div>
      )}
      <details className="disclosure">
        <summary>Rechercher par adresse IP ou réseau</summary>
        <p>
          Indiquez une adresse locale ou un réseau, par exemple 192.168.1.190 ou
          192.168.1.0/24. Ce choix est mémorisé, notamment pour un réseau
          accessible par VPN. Le port 4028 doit être accessible pour
          Avalon/Braiins, le port 80 pour AxeOS.
        </p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void discover(address.trim());
          }}
        >
          <label>
            Adresse IPv4 ou réseau CIDR
            <input
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              placeholder="192.168.1.190"
              required
              autoComplete="off"
            />
          </label>
          <button
            className="outline"
            type="submit"
            disabled={scanDisabled || !address.trim()}
          >
            Rechercher
          </button>
        </form>
      </details>
      <div className="grid two">
        {miners.map((m) => {
          const login = credentials[m.id] || { username: "root", password: "" },
            e = editors[m.id];
          return (
            <article className="device" key={m.id}>
              <div className="section-head">
                <h3>{m.name}</h3>
                <span>{m.online ? "En ligne" : "Hors ligne"}</span>
              </div>
              <p className="muted">
                {m.model} · {m.ip_address} · {m.firmware}
              </p>
              <p>
                {m.status.hashrate_available
                  ? m.status.hashrate_ths.toFixed(2) + " TH/s"
                  : "—"}{" "}
                · {m.status.power_available ? m.status.power_watts + " W" : "—"}{" "}
                ·{" "}
                {m.status.temperature_available
                  ? m.status.temperature + " °C"
                  : "—"}
              </p>
              {m.connection_error && (
                <p className="error">{m.connection_error}</p>
              )}
              <label>
                Nom du mineur
                <input
                  value={names[m.id] ?? m.name}
                  onChange={(e) =>
                    setNames((v) => ({ ...v, [m.id]: e.target.value }))
                  }
                />
              </label>
              <button
                className="outline"
                disabled={disabled}
                onClick={() =>
                  void onCommand(m.id, "name", { name: names[m.id] ?? m.name })
                }
              >
                Renommer
              </button>
              {m.capabilities.authenticate && (
                <details className="disclosure">
                  <summary>Connexion au mineur</summary>
                  <label>
                    Utilisateur
                    <input
                      value={login.username}
                      autoComplete="username"
                      onChange={(e) =>
                        setCredentials((v) => ({
                          ...v,
                          [m.id]: { ...login, username: e.target.value },
                        }))
                      }
                    />
                  </label>
                  <label>
                    Mot de passe
                    <input
                      type="password"
                      value={login.password}
                      autoComplete="current-password"
                      onChange={(e) =>
                        setCredentials((v) => ({
                          ...v,
                          [m.id]: { ...login, password: e.target.value },
                        }))
                      }
                    />
                  </label>
                  <button
                    className="outline"
                    disabled={disabled}
                    onClick={() =>
                      void run(async () => {
                        try {
                          await onCommand(m.id, "credentials", login);
                        } finally {
                          setCredentials((v) => ({
                            ...v,
                            [m.id]: { ...login, password: "" },
                          }));
                        }
                      })
                    }
                  >
                    Connecter
                  </button>
                </details>
              )}
              {m.capabilities.set_power_target && (
                <>
                  <label>
                    Puissance cible (W)
                    <input
                      type="number"
                      min={m.capabilities.min_power_watts}
                      max={m.capabilities.max_power_watts}
                      value={
                        targets[m.id] ??
                        m.status.target_power ??
                        m.capabilities.min_power_watts
                      }
                      onChange={(e) =>
                        setTargets((v) => ({
                          ...v,
                          [m.id]: Number(e.target.value),
                        }))
                      }
                    />
                  </label>
                  <button
                    className="outline"
                    disabled={disabled || !m.online}
                    onClick={() =>
                      void onCommand(m.id, "power-target", {
                        watts: targets[m.id] ?? m.status.target_power,
                      })
                    }
                  >
                    Appliquer la cible
                  </button>
                </>
              )}
              {m.capabilities.set_heat_mode && (
                <label>
                  Niveau de chauffage
                  <select
                    value={m.status.heat_mode || ""}
                    disabled={disabled || !m.online}
                    onChange={(e) =>
                      void onCommand(m.id, "heat-mode", {
                        mode: e.target.value,
                      })
                    }
                  >
                    <option value="" disabled>
                      Choisir
                    </option>
                    {m.capabilities.heat_levels?.map((level) => (
                      <option key={level.id} value={level.id}>
                        {level.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {m.capabilities.start_stop && (
                <div className="actions">
                  <button
                    className="primary"
                    disabled={disabled || !m.online || !m.status.can_start}
                    onClick={() =>
                      void onCommand(m.id, "mining", { mode: "start" })
                    }
                  >
                    Démarrer
                  </button>
                  <button
                    className="outline danger"
                    disabled={disabled || !m.online}
                    onClick={() =>
                      void onCommand(m.id, "mining", { mode: "stop" })
                    }
                  >
                    Arrêter
                  </button>
                </div>
              )}
              {m.status.start_blocked_reason && (
                <p className="muted">{m.status.start_blocked_reason}</p>
              )}
              {m.capabilities.set_fan_auto && (
                <button
                  className="outline"
                  disabled={disabled}
                  onClick={() => void onCommand(m.id, "fan", { mode: "auto" })}
                >
                  Ventilation automatique
                </button>
              )}
              {m.capabilities.presets && (
                <details className="disclosure">
                  <summary>Presets et performances</summary>
                  <p>Mode actuel : {m.status.performance_mode}</p>
                  <button
                    className="outline"
                    disabled={disabled}
                    onClick={() => void run(() => loadPresets(m))}
                  >
                    Charger les presets
                  </button>
                  <label>
                    Preset
                    <select
                      value={selected[m.id] || ""}
                      onChange={(e) =>
                        setSelected((v) => ({ ...v, [m.id]: e.target.value }))
                      }
                    >
                      <option value="">Choisir</option>
                      {(presets[m.id] || []).map((p) => (
                        <option
                          key={p.id}
                          value={p.id}
                        >
                          {p.name}
                          {p.blocked_reason ? " · " + p.blocked_reason : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="outline"
                    disabled={disabled || !(presets[m.id] || []).some((p) => p.id === selected[m.id] && p.applicable)}
                    onClick={() =>
                      void onCommand(m.id, "preset", { id: selected[m.id] })
                    }
                  >
                    Appliquer le preset
                  </button>
                  <button
                    className="outline"
                    disabled={disabled}
                    onClick={() =>
                      void onCommand(m.id, "performance-mode", {
                        mode: "tuner",
                      })
                    }
                  >
                    Revenir au tuner
                  </button>
                  <button
                    className="outline"
                    disabled={disabled || !selected[m.id]}
                    onClick={() => void run(() => editor(m, true))}
                  >
                    Modifier ce preset
                  </button>
                  <button
                    className="outline"
                    disabled={disabled || !selected[m.id] || selected[m.id] === m.status.active_preset}
                    onClick={() => {
                      const id = selected[m.id];
                      if (!window.confirm(`Supprimer définitivement le preset « ${id} » sur ce mineur ?`)) return;
                      void run(async () => {
                        await api(`/api/v1/devices/${m.id}/presets/${encodeURIComponent(id)}`, "DELETE");
                        setSelected((value) => ({ ...value, [m.id]: "" }));
                        await loadPresets(m);
                      });
                    }}
                  >
                    Supprimer ce preset
                  </button>
                  <button
                    className="outline"
                    disabled={disabled}
                    onClick={() => void run(() => editor(m))}
                  >
                    Créer un preset avec l’éditeur
                  </button>
                  <label>
                    Nom du nouveau preset
                    <input
                      value={newIDs[m.id] || ""}
                      maxLength={40}
                      onChange={(e) =>
                        setNewIDs((v) => ({ ...v, [m.id]: e.target.value }))
                      }
                    />
                  </label>
                  <button
                    className="outline"
                    disabled={disabled || !newIDs[m.id]}
                    onClick={() =>
                      void run(async () => {
                        await api(`/api/v1/devices/${m.id}/presets`, "POST", {
                          id: newIDs[m.id],
                        });
                        await loadPresets(m);
                      })
                    }
                  >
                    Copier la configuration actuelle
                  </button>
                  <label>
                    Importer une configuration TOML
                    <input
                      type="file"
                      accept=".toml"
                      disabled={disabled || !newIDs[m.id]}
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (file)
                          void run(async () => {
                            if (file.size > 128 * 1024)
                              throw Error("Fichier TOML limité à 128 Ko");
                            await api(
                              `/api/v1/devices/${m.id}/presets`,
                              "POST",
                              {
                                id: newIDs[m.id],
                                configuration: await file.text(),
                              },
                            );
                            await loadPresets(m);
                          });
                      }}
                    />
                  </label>
                  {e && (
                    <fieldset>
                      <legend>Éditeur de preset</legend>
                      <label>
                        Identifiant
                        <input
                          value={e.id}
                          disabled={!!e.revision}
                          onChange={(event) =>
                            edit(m.id, { id: event.target.value })
                          }
                        />
                      </label>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={e.tuner_enabled}
                          onChange={(event) =>
                            edit(m.id, { tuner_enabled: event.target.checked })
                          }
                        />{" "}
                        Activer le tuner
                      </label>
                      {e.tuner_enabled ? (
                        <label>
                          Puissance cible du preset (W)
                          <input
                            type="number"
                            value={e.power_target}
                            onChange={(event) =>
                              edit(m.id, {
                                power_target: Number(event.target.value),
                              })
                            }
                          />
                        </label>
                      ) : (
                        <>
                          <label>
                            Fréquence (MHz)
                            <input
                              type="number"
                              min={e.frequency_min}
                              max={e.frequency_max}
                              value={e.frequency_mhz}
                              onChange={(event) =>
                                edit(m.id, {
                                  frequency_mhz: Number(event.target.value),
                                })
                              }
                            />
                          </label>
                          <label>
                            Tension (V)
                            <input
                              type="number"
                              min={e.voltage_min}
                              max={e.voltage_max}
                              step={0.01}
                              value={e.voltage}
                              onChange={(event) =>
                                edit(m.id, {
                                  voltage: Number(event.target.value),
                                })
                              }
                            />
                          </label>
                        </>
                      )}
                      <label>
                        Ventilation (%)
                        <input
                          type="number"
                          min={1}
                          max={100}
                          value={e.fan_percent}
                          onChange={(event) =>
                            edit(m.id, {
                              fan_percent: Number(event.target.value),
                            })
                          }
                        />
                      </label>
                      {e.boards.map((board) => (
                        <label className="check" key={board}>
                          <input
                            type="checkbox"
                            checked={e.enabled_boards.includes(board)}
                            onChange={(event) =>
                              edit(m.id, {
                                enabled_boards: event.target.checked
                                  ? [...e.enabled_boards, board]
                                  : e.enabled_boards.filter((b) => b !== board),
                              })
                            }
                          />{" "}
                          Hashboard {board}
                        </label>
                      ))}
                      <button
                        className="primary"
                        disabled={disabled}
                        onClick={() =>
                          void run(async () => {
                            await api(
                              `/api/v1/devices/${m.id}/preset-editor`,
                              "PUT",
                              e,
                            );
                            setEditors((old) => {
                              const next = { ...old };
                              delete next[m.id];
                              return next;
                            });
                            await loadPresets(m);
                          })
                        }
                      >
                        Enregistrer le preset
                      </button>
                    </fieldset>
                  )}
                </details>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
