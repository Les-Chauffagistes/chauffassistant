import { useEffect, useState } from "react";
import { api } from "../lib/api";
type Status = {
  linked: boolean;
  installation_id: string;
  url: string;
  connected: boolean;
  error: string;
};
export function CloudPanel() {
  const [status, setStatus] = useState<Status | null>(null),
    [url, setURL] = useState(""),
    [code, setCode] = useState(""),
    [name, setName] = useState("Mon installation"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  useEffect(() => {
    let alive = true;
    const load = () =>
      api<Status>("/api/v1/cloud")
        .then((v) => {
          if (alive) setStatus(v);
        })
        .catch((e) => {
          if (alive) setError(String(e));
        });
    void load();
    const timer = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  async function change(unlink = false) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api(
        "/api/v1/cloud/link",
        unlink ? "DELETE" : "POST",
        unlink
          ? undefined
          : { url, pairing_code: code.trim(), name: name.trim() },
      );
      setCode("");
      setStatus(await api("/api/v1/cloud"));
      setMessage(
        unlink
          ? "Accès cloud local désactivé."
          : "Installation associée. La connexion sortante démarre automatiquement.",
      );
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="settings-section">
      <div className="section-head">
        <h2>Accès cloud</h2>
        <span className="development-badge">En développement</span>
      </div>
      <p className="notice">
        L’accès distant est en cours de développement. Il n’est pas présenté
        comme un service finalisé ; le serveur local fonctionne indépendamment
        du cloud.
      </p>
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
      {status?.linked ? (
        <article className="device">
          <h3>
            {status.connected
              ? "Reliée au cloud"
              : "Connexion cloud en attente"}
          </h3>
          <p>{status.url}</p>
          {status.error && <p className="error">{status.error}</p>}
          <p>La régulation continue localement sans Internet.</p>
          <button
            className="outline danger"
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  "Couper l’accès cloud de cette installation ? Le chauffage local continuera à fonctionner.",
                )
              )
                void change(true);
            }}
          >
            Désactiver l’accès cloud de cette installation
          </button>
        </article>
      ) : (
        status && (
          <form
            className="device"
            onSubmit={(e) => {
              e.preventDefault();
              void change();
            }}
          >
            <p>
              Connectez votre compte Chauffagistes dans l’application mobile
              pour obtenir un code d’association.
            </p>
            <label>
              Nom de l’installation
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                maxLength={160}
              />
            </label>
            <label>
              Adresse du cloud
              <input
                type="url"
                value={url}
                onChange={(e) => setURL(e.target.value)}
                required
              />
            </label>
            <label>
              Code d’association
              <input
                value={code}
                onChange={(e) => setCode(e.target.value)}
                required
                minLength={64}
                maxLength={64}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <p className="muted">Le code expire après 10 minutes.</p>
            <button className="primary" disabled={busy}>
              {busy ? "Association…" : "Associer cette installation"}
            </button>
          </form>
        )
      )}
    </section>
  );
}
