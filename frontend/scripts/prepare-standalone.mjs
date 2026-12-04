import { cp } from "node:fs/promises";

// Next traces server dependencies; static assets must accompany the standalone server.
await cp("public", ".next/standalone/public", { recursive: true });
await cp(".next/static", ".next/standalone/.next/static", { recursive: true });

await cp("scripts/audit-peer.cjs", ".next/standalone/audit-peer.cjs");
