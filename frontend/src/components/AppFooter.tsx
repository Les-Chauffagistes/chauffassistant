const repository = "https://github.com/Les-Chauffagistes/chauffassistant";

export function AppFooter({ version }: { version: string }) {
  const releases = `${repository}/releases`;
  const release = /^\d+\.\d+\.\d+(?:-dev\.[1-9]\d*)?$/.test(version)
    ? `${releases}/tag/server-v${version}`
    : releases;
  return (
    <footer className="app-footer">
      <span className="footer-links">
        <a href="https://chauffagistes-btc.fr">Les Chauffagistes</a>
        <a href={repository}>GitHub</a>
      </span>
      <a href={release}>Version {version}</a>
    </footer>
  );
}
