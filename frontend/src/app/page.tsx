import { version as packageVersion } from "../../package.json";
import App from "../App";
import { LocalAuthGate } from "../components/LocalAuth";

// Native installers provide VERSION from distribution.json at process startup.
// Keep this page dynamic so an older prerender cannot freeze the footer version.
export const dynamic = "force-dynamic";

export default async function HomePage() {
  let version = process.env.VERSION || packageVersion;
  try {
    const backend = process.env.BACKEND_URL || "http://127.0.0.1:8080";
    const response = await fetch(new URL("/api/v1/health", backend), {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    if (response.ok) {
      const health = await response.json();
      if (typeof health.version === "string" && health.version && health.version !== "dev")
        version = health.version;
    }
  } catch {
    // The interface can still render while the backend starts.
  }
  return (
    <LocalAuthGate version={version}>
      <App version={version} />
    </LocalAuthGate>
  );
}
