import { version as packageVersion } from "../../package.json";
import App from "../App";
import { LocalAuthGate } from "../components/LocalAuth";

// Native installers provide VERSION from distribution.json at process startup.
// Keep this page dynamic so an older prerender cannot freeze the footer version.
export const dynamic = "force-dynamic";

export default function HomePage() {
  const version = process.env.VERSION || packageVersion;
  return (
    <LocalAuthGate version={version}>
      <App version={version} />
    </LocalAuthGate>
  );
}
