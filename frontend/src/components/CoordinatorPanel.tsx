import { useEffect, useState } from "react";
import { api } from "../lib/api";
type Config = {
  mode: string;
  port: string;
  adapter: string;
  baud_rate: number;
  rtscts: boolean;
  transmit_power: number | null;
  disable_led: boolean;
  channel: number;
};
type Candidate = {
  port: string;
  name: string;
  adapter: string;
  baud_rate: number;
  rtscts: boolean;
};
type View = {
  config: Config;
  active: Config;
  candidates: Candidate[];
  network_initialized: boolean;
  detection_error?: string;
};
export function CoordinatorPanel({ status }: { status: { state: string } }) {
  const [view, setView] = useState<View | null>(null),
    [config, setConfig] = useState<Config | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  async function load() {
    try {
      const data = await api<View>("/api/v1/zigbee/coordinator");
      setView(data);
      setConfig({ ...data.config });
    } catch (e) {
      setError(String(e));
    }
  }
  useEffect(() => {
    void load();
  }, []);
  function update(patch: Partial<Config>) {
    setConfig((c) => (c ? { ...c, ...patch } : c));
  }
  async function save() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const data = await api<View>("/api/v1/zigbee/coordinator", "PUT", config);
      setView(data);
      setConfig({ ...data.config });
      setMessage("Réglages enregistrés. Le coordinateur redémarre.");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const driver =
    config?.mode === "auto" ? view?.active.adapter : config?.adapter;
  return (
    <section className="device coordinator-settings">
      <div className="section-head">
        <div>
          <h2>Coordinateur Zigbee</h2>
          <p>État : {status.state === "online" ? "Connecté" : "Déconnecté"}</p>
        </div>
        <button className="outline" disabled={busy} onClick={() => void load()}>
          Détecter
        </button>
      </div>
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
      {config && view && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <fieldset disabled={busy}>
            <div className="grid two">
              <div>
                <label>
                  Sélection
                  <select
                    value={config.mode}
                    onChange={(e) => update({ mode: e.target.value })}
                  >
                    <option value="auto">
                      Automatique · un seul coordinateur reconnu
                    </option>
                    <option value="manual">
                      Choisir un coordinateur / port
                    </option>
                  </select>
                </label>
                {view.detection_error && (
                  <p className="notice">{view.detection_error}</p>
                )}
                {view.candidates.length > 0 && (
                  <label>
                    Coordinateurs détectés
                    <select
                      value={config.mode === "manual" ? config.port : ""}
                      onChange={(e) => {
                        const candidate = view.candidates.find(
                          (c) => c.port === e.target.value,
                        );
                        if (candidate) {
                          const { name: _, ...settings } = candidate;
                          update({
                            ...settings,
                            mode: "manual",
                            transmit_power: null,
                            disable_led: false,
                          });
                        }
                      }}
                    >
                      <option value="">Choisir un dongle</option>
                      {view.candidates.map((c) => (
                        <option key={c.port} value={c.port}>
                          {c.name} · {c.port.split("/").at(-1)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {config.mode === "manual" && (
                  <>
                    <label>
                      Port USB (COM3 sous Windows, /dev/… sous Linux)
                      <input
                        value={config.port}
                        onChange={(e) => update({ port: e.target.value })}
                        required
                      />
                    </label>
                    <label>
                      Pilote
                      <select
                        value={config.adapter}
                        onChange={(e) =>
                          update({
                            adapter: e.target.value,
                            ...(e.target.value === "deconz"
                              ? { transmit_power: null }
                              : {}),
                            ...(e.target.value !== "zstack"
                              ? { disable_led: false }
                              : {}),
                          })
                        }
                      >
                        <option value="ember">
                          Ember · Sonoff E, SkyConnect, ZBT
                        </option>
                        <option value="zstack">
                          zStack · Sonoff P, CC2652
                        </option>
                        <option value="deconz">deCONZ · ConBee</option>
                      </select>
                    </label>
                    <details className="disclosure">
                      <summary>Connexion série</summary>
                      <label>
                        Débit série
                        <select
                          value={config.baud_rate}
                          onChange={(e) =>
                            update({ baud_rate: Number(e.target.value) })
                          }
                        >
                          {[38400, 57600, 115200, 230400, 460800].map(
                            (rate) => (
                              <option key={rate} value={rate}>
                                {rate} bauds
                              </option>
                            ),
                          )}
                        </select>
                      </label>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={config.rtscts}
                          onChange={(e) => update({ rtscts: e.target.checked })}
                        />{" "}
                        Contrôle de flux matériel RTS/CTS
                      </label>
                    </details>
                  </>
                )}
              </div>
              <div>
                <label>
                  Canal Zigbee
                  <select
                    value={config.channel}
                    disabled={view.network_initialized}
                    onChange={(e) =>
                      update({ channel: Number(e.target.value) })
                    }
                  >
                    {Array.from({ length: 16 }, (_, i) => i + 11).map(
                      (channel) => (
                        <option key={channel} value={channel}>
                          {channel}
                        </option>
                      ),
                    )}
                  </select>
                  <small>
                    {view.network_initialized
                      ? "Réseau existant : canal conservé pour garder les capteurs associés."
                      : "Canal du premier réseau."}
                  </small>
                </label>
                {driver !== "deconz" && (
                  <label>
                    Puissance radio demandée (dBm)
                    <input
                      type="number"
                      min={-20}
                      max={20}
                      value={config.transmit_power ?? ""}
                      onChange={(e) =>
                        update({
                          transmit_power:
                            e.target.value === ""
                              ? null
                              : Number(e.target.value),
                        })
                      }
                    />
                  </label>
                )}
                {driver === "zstack" && (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={config.disable_led}
                      onChange={(e) =>
                        update({ disable_led: e.target.checked })
                      }
                    />{" "}
                    Désactiver la LED
                  </label>
                )}
              </div>
            </div>
          </fieldset>
          <button
            className="primary"
            disabled={
              busy || (config.mode === "auto" && !!view.detection_error)
            }
          >
            Enregistrer et reconnecter
          </button>
        </form>
      )}
    </section>
  );
}
