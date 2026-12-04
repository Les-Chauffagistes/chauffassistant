import { useEffect, useState } from "react";
import {
  emptyPool,
  poolStatus,
  type Pool,
  type PoolConfig,
} from "../models/pools";
import type { Equipment } from "../models/installation";
import { api, clone } from "../lib/api";
function PoolFields({
  pool,
  label,
  onChange,
}: {
  pool: Pool;
  label: string;
  onChange: (pool: Pool) => void;
}) {
  return (
    <>
      {(["url", "user", "password"] as const).map((key) => (
        <label key={key}>
          {label} ·{" "}
          {key === "url" ? "URL" : key === "user" ? "Worker" : "Mot de passe"}
          <input
            type={key === "password" ? "password" : "text"}
            value={pool[key]}
            onChange={(e) =>
              onChange({
                ...pool,
                [key]: e.target.value,
                ...(key === "password" ? { password_set: false } : {}),
              })
            }
            placeholder={
              key === "password" && pool.password_set
                ? "Conserver le mot de passe"
                : ""
            }
          />
        </label>
      ))}
    </>
  );
}
export function PoolsPanel({ miners }: { miners: Equipment[] }) {
  const [config, setConfig] = useState<PoolConfig | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [reboot, setReboot] = useState(false),
    [results, setResults] = useState<
      { id: string; name: string; status: string; error?: string }[]
    >([]);
  useEffect(() => {
    let alive = true;
    api<PoolConfig>("/api/v1/pools")
      .then((value) => {
        if (alive) setConfig(value);
      })
      .catch((e) => {
        if (alive) setError(String(e));
      });
    return () => {
      alive = false;
    };
  }, []);
  function update(fn: (config: PoolConfig) => void) {
    setConfig((old) => {
      if (!old) return old;
      const next = clone(old);
      fn(next);
      return next;
    });
  }
  async function save(apply = false, id = "") {
    setBusy(true);
    setError("");
    setMessage("");
    setResults([]);
    try {
      setConfig(await api("/api/v1/pools", "PUT", config));
      setMessage("Réglages enregistrés.");
      if (apply) {
        setResults(await api("/api/v1/pools/apply", "POST", { id, reboot }));
        setMessage("Comparaison et application terminées.");
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="device pools-panel">
      <h2>Pools de minage</h2>
      <p className="muted">
        Configurez la pool principale commune ou une exception par mineur. Les
        pools de secours sont conservées.
      </p>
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
      {config && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <fieldset disabled={busy}>
            <legend>Pool commune</legend>
            <label className="check">
              <input
                type="checkbox"
                checked={!!config.common}
                onChange={(e) =>
                  update((c) => {
                    c.common = e.target.checked ? emptyPool() : null;
                  })
                }
              />{" "}
              Utiliser une pool commune
            </label>
            {config.common && (
              <PoolFields
                pool={config.common}
                label="Pool commune"
                onChange={(pool) =>
                  update((c) => {
                    c.common = pool;
                  })
                }
              />
            )}
          </fieldset>
          {miners.map((m) => {
            const override = config.overrides[m.id] || { mode: "inherit" };
            return (
              <fieldset key={m.id} disabled={busy}>
                <legend>{m.name}</legend>
                <label>
                  Configuration de {m.name}
                  <select
                    aria-label={"Configuration de " + m.name}
                    value={override.mode}
                    onChange={(e) =>
                      update((c) => {
                        c.overrides[m.id] = {
                          mode: e.target.value,
                          ...(e.target.value === "custom"
                            ? { pool: override.pool || emptyPool() }
                            : {}),
                        };
                      })
                    }
                  >
                    <option value="inherit">Pool commune</option>
                    <option value="custom">Pool personnalisée</option>
                    <option value="ignore">Ne pas gérer</option>
                  </select>
                </label>
                {override.mode === "custom" && override.pool && (
                  <PoolFields
                    pool={override.pool}
                    label={m.name}
                    onChange={(pool) =>
                      update((c) => {
                        c.overrides[m.id] = { ...override, pool };
                      })
                    }
                  />
                )}
                {m.driver === "avalon" && (
                  <>
                    {(["username", "password"] as const).map((key) => (
                      <label key={key}>
                        {m.name} ·{" "}
                        {key === "username"
                          ? "Utilisateur web"
                          : "Mot de passe web"}
                        <input
                          type={key === "password" ? "password" : "text"}
                          value={config.logins[m.id]?.[key] || ""}
                          onChange={(e) =>
                            update((c) => {
                              c.logins[m.id] = {
                                ...(c.logins[m.id] || {
                                  username: "admin",
                                  password: "",
                                }),
                                [key]: e.target.value,
                              };
                            })
                          }
                        />
                      </label>
                    ))}
                  </>
                )}
                <button
                  type="button"
                  className="outline"
                  onClick={() => void save(true, m.id)}
                >
                  Appliquer à {m.name}
                </button>
              </fieldset>
            );
          })}
          <label className="check">
            <input
              type="checkbox"
              checked={reboot}
              onChange={(e) => setReboot(e.target.checked)}
            />{" "}
            Redémarrer si nécessaire
          </label>
          <div className="actions">
            <button className="primary" disabled={busy}>
              Enregistrer les réglages
            </button>
            <button
              className="outline"
              type="button"
              disabled={busy}
              onClick={() => void save(true)}
            >
              Enregistrer et appliquer à tous
            </button>
          </div>
        </form>
      )}
      {results.length > 0 && (
        <ul aria-label="Résultats de configuration des pools">
          {results.map((r) => (
            <li key={r.id}>
              {r.name} · {poolStatus[r.status] || r.status}
              {r.error ? " · " + r.error : ""}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
