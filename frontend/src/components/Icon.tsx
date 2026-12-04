import type { CSSProperties } from "react";
const paths: Record<string, string> = {
  "Accès local": "M6 10h12v11H6ZM8 10V6a4 4 0 0 1 8 0v4M12 14v3",
  "Mises à jour": "M12 3v12m-4-4 4 4 4-4M4 17v4h16v-4",
  Maisons: "m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-8H9v8H4a1 1 0 0 1-1-1Z",
  "Maisons et pièces": "m3 10 9-7 9 7v11h-7v-8h-4v8H3Z",
  Thermostats: "M9 14.8V5a3 3 0 0 1 6 0v9.8a5 5 0 1 1-6 0ZM12 9v9m0 0h.01",
  Historique: "M4 3v17h17M7 15l4-5 4 3 6-8",
  Réglages: "M4 6h16M4 12h16M4 18h16M8 3v6m8 0v6M10 15v6",
  Documentation:
    "M12 5v16M12 5C8 2 4 3 2 4v15c4-2 7-1 10 2 3-3 6-4 10-2V4c-2-1-6-2-10 1Z",
  Mineurs:
    "M5 5h14v14H5ZM9 9h6v6H9ZM8 2v3m8-3v3M8 19v3m8-3v3M2 8h3m-3 8h3M19 8h3m-3 8h3",
  Pools: "M12 3v6M5 16v-4h14v4M3 16h4v5H3Zm7-13h4v5h-4Zm7 13h4v5h-4Z",
  Capteurs:
    "M12 12h.01M8.5 8.5a5 5 0 0 0 0 7m7-7a5 5 0 0 1 0 7M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14",
  "Accès cloud": "M6 18h12a4 4 0 0 0 0-8h-1a6 6 0 0 0-12-1 4.5 4.5 0 0 0 1 9Z",
  "Accès à distance": "M6 18h12a4 4 0 0 0 0-8h-1a6 6 0 0 0-12-1 4.5 4.5 0 0 0 1 9Z",
  Actualiser:
    "M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 13-3l2 2M4 17l2 2a8 8 0 0 0 13-3",
  Chauffage:
    "M12 2c1 6 6 7 6 13a6 6 0 0 1-12 0c0-3 2-5 3-7 0 4 2 5 3 5 2-3 1-7 0-11Z",
  Minage: "M12 2v20M8 6h6a3 3 0 0 1 0 6H8m0 0h7a3 3 0 0 1 0 6H8M8 5v14",
  "Mineurs en ligne": "M4 5h16v12H4Zm4 16h8m-4-4v4M8 9h.01M11 9h5",
  "Capteurs à jour": "M4 12a8 8 0 1 1 16 0 8 8 0 0 1-16 0Zm4 0 3 3 5-6",
  arrow: "M5 12h14m-5-5 5 5-5 5",
};
export function Icon({ name, style }: { name: string; style?: CSSProperties }) {
  return (
    <svg
      className="ui-icon"
      style={style}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={paths[name] || paths.Réglages} />
    </svg>
  );
}
