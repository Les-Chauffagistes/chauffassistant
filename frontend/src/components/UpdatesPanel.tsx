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
  release: { version: string; published_at: string } | null;
  pending_install: boolean;
  result: { success: boolean; error?: string } | null;
};
export function UpdatesPanel() {
  const [status, setStatus] = useState<Status | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [downloaded, setDownloaded] = useState(false);
  async function refresh() {
    setStatus(await api<Status>("/api/v1/updates"));
  }
  useEffect(() => {
    void refresh().catch((e) => setError(String(e)));
  }, []);
  async function action(kind: "check" | "download" | "install") {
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
      const result = await api<Status & { message?: string }>(
        "/api/v1/updates/" + kind,
        "POST",
        {},
      );
      if (kind === "check") {
        setStatus(result);
        setDownloaded(false);
        setMessage(
          result.available
            ? "Une nouvelle version est disponible."
            : "Votre serveur est à jour.",
        );
      }
      if (kind === "download") {
        setDownloaded(true);
        setMessage(
          "Installateur téléchargé, signature et empreinte vérifiées.",
        );
      }
      if (kind === "install") {
        setStatus((old) => (old ? { ...old, pending_install: true } : old));
        setDownloaded(false);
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
          {!status.enabled ? (
            <p className="notice">
              Cette installation de développement n’utilise pas encore les
              installateurs officiels. Les mises à jour automatiques sont
              désactivées.
            </p>
          ) : (
            <div className="actions">
              <button
                className="outline"
                disabled={busy || status.pending_install}
                onClick={() => void action("check")}
              >
                {busy ? "Opération en cours…" : "Rechercher une mise à jour"}
              </button>
              <button
                className="outline"
                disabled={busy || !status.available || status.pending_install}
                onClick={() => void action("download")}
              >
                Télécharger et vérifier
              </button>
              <button
                className="primary"
                disabled={
                  busy ||
                  !downloaded ||
                  !status.managed ||
                  !status.can_install ||
                  status.pending_install
                }
                onClick={() => void action("install")}
              >
                Installer et redémarrer
              </button>
            </div>
          )}
          {!status.can_install && (
            <p className="muted">
              Pour installer, ouvrez http://localhost:5173 directement sur la
              machine serveur. Depuis cet appareil, vous pouvez consulter et
              télécharger les versions.
            </p>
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
      <p className="muted">
        Aucune installation automatique en arrière-plan : vous confirmez chaque
        mise à jour. Les installateurs doivent être signés par la clé de
        publication reconnue par votre serveur.
      </p>
    </section>
  );
}
