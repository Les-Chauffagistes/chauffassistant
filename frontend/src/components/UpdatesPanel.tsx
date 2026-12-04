import { useEffect, useState } from "react";
import { api } from "../lib/api";
type Status = {
  current_version: string;
  enabled: boolean;
  managed: boolean;
  can_install: boolean;
  available: boolean;
  platform: string;
  channel: string;
  release: { version: string; published_at: string; url?: string } | null;
  pending_install: boolean;
  result: { success: boolean; error?: string } | null;
};
export function UpdatesPanel() {
  const [status, setStatus] = useState<Status | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [checked, setChecked] = useState(false);
  async function refresh() {
    setStatus(await api<Status>("/api/v1/updates"));
  }
  useEffect(() => {
    void refresh().catch((e) => setError(String(e)));
  }, []);
  async function action(kind: "check" | "install") {
    if (
      kind === "install" &&
      !confirm(
        "Installer la mise à jour vérifiée ? Le serveur et l’interface seront brièvement indisponibles pendant le redémarrage.",
      )
    )
      return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (kind === "install") await api("/api/v1/updates/download", "POST", {});
      const result = await api<Status & { message?: string }>(
        "/api/v1/updates/" + kind,
        "POST",
        {},
      );
      if (kind === "check") {
        setStatus(result);
        setChecked(true);
        setMessage(
          result.available
            ? "Une nouvelle version est disponible."
            : "Votre serveur est à jour.",
        );
      }
      if (kind === "install") {
        setStatus((old) => (old ? { ...old, pending_install: true } : old));
        setChecked(false);
        setMessage(
          result.message ||
            "Installation demandée. Rechargez la page après le redémarrage.",
        );
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="settings-section">
      <h2>Mises à jour du serveur</h2>
      <p>
        Vérifiez les nouvelles versions de ChauffAssistant pour Windows et
        Linux. Vos réglages sont conservés par l’installateur.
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
      {status && (
        <>
          <dl className="technical-list">
            <div>
              <dt>Version installée</dt>
              <dd>{status.current_version}</dd>
            </div>
            <div>
              <dt>Canal</dt>
              <dd>
                {status.channel === "stable"
                  ? "Stable"
                  : "Préversion de développement"}
              </dd>
            </div>
            <div>
              <dt>Dernière version vérifiée</dt>
              <dd>{status.release?.version || "Pas encore recherchée"}</dd>
            </div>
          </dl>
          <div className="actions">
            <button className="outline" disabled={busy || status.pending_install} onClick={() => void action("check")}>
              {busy ? "Opération en cours…" : "Rechercher une mise à jour"}
            </button>
            <button className="primary"
              disabled={busy || !checked || !status.available || !status.enabled || !status.managed || !status.can_install || status.pending_install}
              onClick={() => void action("install")}>
              Installer et redémarrer
            </button>
            {checked && status.available && status.release?.url && (
              <a href={status.release.url}>Télécharger depuis GitHub</a>
            )}
          </div>
          {!status.enabled || !status.managed ? (
            <p className="muted">L’installation depuis cette interface nécessite un installateur signé et un serveur installé avec le paquet officiel.</p>
          ) : !status.can_install && (
            <p className="muted">Pour installer, ouvrez ChauffAssistant sur localhost, directement sur la machine serveur.</p>
          )}
          {status.result && (
            <p className={status.result.success ? "notice" : "error"}>
              Dernière installation :{" "}
              {status.result.success
                ? "l’installateur a terminé ; vérifiez le bon fonctionnement du serveur."
                : status.result.error || "échec de l’installateur."}
            </p>
          )}
        </>
      )}
    </section>
  );
}
