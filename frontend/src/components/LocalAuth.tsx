"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { api } from "../lib/api";

type Status = {
  configured: boolean;
  enabled: boolean;
  authenticated: boolean;
  username: string;
};
const AuthContext = createContext<{
  status: Status;
  update: (status: Status) => void;
} | null>(null);
export function useLocalAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("Authentification locale indisponible");
  return context;
}

export function LocalAuthGate({
  children,
  version,
}: {
  children: ReactNode;
  version: string;
}) {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState("");
  async function refresh() {
    try {
      setStatus(await api<Status>("/api/v1/auth/status"));
      setError("");
    } catch {
      setError("Impossible de joindre le serveur local. Réessayez.");
    }
  }
  useEffect(() => {
    void refresh();
    const expired = () => {
      void refresh();
    };
    window.addEventListener("local-auth-expired", expired);
    return () => window.removeEventListener("local-auth-expired", expired);
  }, []);
  const allowed =
    status?.configured && (!status.enabled || status.authenticated);
  return (
    <AuthContext.Provider value={status ? { status, update: setStatus } : null}>
      {allowed ? (
        children
      ) : (
        <main className="auth-screen">
          <section className="panel auth-card" aria-labelledby="auth-title">
            <div className="brand app-brand auth-brand"><span className="brand-mark"><img src="/chauffassistant.png" alt="ChauffAssistant" /></span><small><img src="/chauffagistes.png" alt="" /> by Les Chauffagistes</small></div>
            {!status ? (
              <>
                <h1 id="auth-title">Connexion au serveur local</h1>
                {error ? (
                  <>
                    <p role="alert" className="error">
                      {error}
                    </p>
                    <button onClick={() => void refresh()}>Réessayer</button>
                  </>
                ) : (
                  <p role="status">Chargement…</p>
                )}
              </>
            ) : (
              <>
                <h1 id="auth-title">
                  {status.configured
                    ? "Se connecter"
                    : "Bienvenue dans ChauffAssistant"}
                </h1>
                <p>
                  {status.configured
                    ? "Connectez-vous avec le compte administrateur de ce serveur."
                    : "Choisissez qui peut consulter et piloter ce serveur. Vous pourrez modifier ce choix dans Réglages → Accès local."}
                </p>
                <AccountForm initial={!status.configured} />
              </>
            )}
          </section>
          <footer className="app-footer">
            Version {version}
          </footer>
        </main>
      )}
    </AuthContext.Provider>
  );
}

function AccountForm({
  initial = false,
  settings = false,
}: {
  initial?: boolean;
  settings?: boolean;
}) {
  const { status, update } = useLocalAuth();
  const [enabled, setEnabled] = useState(true);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [current, setCurrent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const creating = initial || (settings && !status.enabled);
  const changing = settings && status.enabled;
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (((creating && enabled) || changing) && password !== confirmation) {
      setError("Les mots de passe ne correspondent pas.");
      return;
    }
    setBusy(true);
    try {
      const path = initial ? "setup" : settings ? "account" : "login";
      const result = await api<Status>(
        `/api/v1/auth/${path}`,
        changing ? "PUT" : "POST",
        initial
          ? { enabled, username, password }
          : { username, password, current_password: current },
      );
      update(result);
      setPassword("");
      setConfirmation("");
      setCurrent("");
      setMessage(
        changing
          ? "Mot de passe modifié. Les autres sessions ont été déconnectées."
          : "Compte administrateur activé.",
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Requête impossible. Réessayez.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function disable() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      update(
        await api<Status>("/api/v1/auth/account", "DELETE", {
          current_password: current,
        }),
      );
      setCurrent("");
      setPassword("");
      setConfirmation("");
      setMessage(
        "Accès libre activé : toute personne pouvant joindre ce serveur peut le piloter.",
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Requête impossible. Réessayez.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="auth-form">
      {initial && (
        <fieldset>
          <legend>Mode d’accès</legend>
          <label>
            <input
              type="radio"
              name="access"
              checked={enabled}
              onChange={() => setEnabled(true)}
            />{" "}
            Protéger avec un compte administrateur
          </label>
          <label>
            <input
              type="radio"
              name="access"
              checked={!enabled}
              onChange={() => setEnabled(false)}
            />{" "}
            Continuer sans compte
          </label>
        </fieldset>
      )}
      {initial && !enabled ? (
        <p className="notice">
          Toute personne pouvant joindre ce serveur pourra consulter les données
          et commander les équipements.
        </p>
      ) : (
        <>
          {changing ? (
            <p>
              Compte administrateur : <strong>{status.username}</strong>
            </p>
          ) : (
            <label>
              Identifiant
              <input
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                minLength={3}
                maxLength={64}
                pattern="[A-Za-z0-9_.@\-]+"
              />
            </label>
          )}
          {changing && (
            <label>
              Mot de passe actuel
              <input
                type="password"
                autoComplete="current-password"
                value={current}
                onChange={(e) => setCurrent(e.target.value)}
                required
                maxLength={256}
              />
            </label>
          )}
          <label>
            {changing ? "Nouveau mot de passe" : "Mot de passe"}
            <input
              type="password"
              autoComplete={
                creating || changing ? "new-password" : "current-password"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={creating || changing ? 12 : 1}
              maxLength={256}
              aria-describedby={
                creating || changing ? "password-help" : undefined
              }
            />
          </label>
          {(creating || changing) && (
            <>
              <p id="password-help" className="muted">
                Au moins 12 caractères. Conservez ce mot de passe dans votre
                gestionnaire de mots de passe.
              </p>
              <label>
                Confirmer le mot de passe
                <input
                  type="password"
                  autoComplete="new-password"
                  value={confirmation}
                  onChange={(e) => setConfirmation(e.target.value)}
                  required
                  maxLength={256}
                />
              </label>
            </>
          )}
        </>
      )}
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
      <button disabled={busy} type="submit">
        {busy
          ? "En cours…"
          : initial
            ? enabled
              ? "Créer le compte et continuer"
              : "Continuer sans compte"
            : changing
              ? "Changer le mot de passe"
              : settings
                ? "Activer le compte administrateur"
                : "Se connecter"}
      </button>
      {changing && (
        <div className="auth-disable">
          <p>
            Vous pouvez revenir à un accès libre. Le mot de passe actuel est
            requis.
          </p>
          <button
            className="outline"
            type="button"
            disabled={busy || !current}
            onClick={() => void disable()}
          >
            Désactiver la protection du compte
          </button>
        </div>
      )}
    </form>
  );
}

export function LocalAccountPanel() {
  const { status } = useLocalAuth();
  return (
    <section className="panel">
      <h2>Accès local</h2>
      <p>
        {status.enabled
          ? "Seul votre compte administrateur peut consulter et piloter ce serveur. Les sessions expirent après 8 heures et à chaque redémarrage. Le relais cloud est bloqué tant que cette protection est active."
          : "L’accès est libre : toute personne pouvant joindre ce serveur peut consulter les données et piloter les équipements. Activez un compte pour protéger l’accès."}
      </p>
      <AccountForm key={String(status.enabled)} settings />
    </section>
  );
}

export function LocalLogout() {
  const { status, update } = useLocalAuth();
  const [error, setError] = useState("");
  if (!status.enabled) return null;
  return (
    <div>
      <button
        className="outline"
        onClick={() => {
          void api<Status>("/api/v1/auth/logout", "POST", {})
            .then(update)
            .catch(() => setError("Déconnexion impossible. Réessayez."));
        }}
      >
        Se déconnecter ({status.username})
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
