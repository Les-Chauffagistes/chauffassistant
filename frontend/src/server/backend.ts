/** Server-only API transport to the fixed local Python backend, including SSE. */
import http from "node:http";
import https from "node:https";
import { Readable } from "node:stream";

const MAX_BODY = 1024 * 1024;

export async function forwardAPI(
  request: Request,
  backendURL = process.env.BACKEND_URL || "http://127.0.0.1:8080",
): Promise<Response> {
  const incoming = new URL(request.url);
  const origin = new URL(backendURL);
  if (
    !["http:", "https:"].includes(origin.protocol) ||
    origin.username ||
    origin.password ||
    origin.search ||
    origin.hash ||
    !["", "/"].includes(origin.pathname)
  ) {
    throw new Error(
      "BACKEND_URL doit être une origine HTTP(S) sans identifiants ni chemin",
    );
  }
  if (!incoming.pathname.startsWith("/api/")) {
    return Response.json({ error: "Route inconnue" }, { status: 404 });
  }
  const target = new URL(origin.origin);
  target.pathname = incoming.pathname;
  target.search = incoming.search;
  const headers = new Headers();
  for (const key of [
    "content-type",
    "authorization",
    "cookie",
    "origin",
    "accept",
    "x-chauffassistant-client-ip",
  ]) {
    const value = request.headers.get(key);
    if (value !== null) headers.set(key, value);
  }
  // Local cloud administration checks the browser's Origin against this Host.
  // Do not trust an X-Forwarded-Host supplied by the caller.
  headers.set("host", request.headers.get("host") || incoming.host);
  let body: Buffer | undefined;
  if (request.method !== "GET" && request.method !== "HEAD" && request.body) {
    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let length = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > MAX_BODY) {
        await reader.cancel();
        return Response.json(
          { error: "Requête trop volumineuse" },
          { status: 413 },
        );
      }
      chunks.push(value);
    }
    body = Buffer.concat(chunks, length);
  }
  try {
    // Node's HTTP client preserves Host; fetch/Undici rewrites it to the upstream.
    const response = await new Promise<http.IncomingMessage>(
      (resolve, reject) => {
        const send =
          target.protocol === "https:" ? https.request : http.request;
        const upstream = send(
          target,
          {
            method: request.method,
            headers: Object.fromEntries(headers),
            signal: request.signal,
          },
          resolve,
        );
        upstream.once("error", reject);
        upstream.setTimeout(
          incoming.pathname === "/api/v1/updates/download" ? 1_800_000 : 65_000,
          () => upstream.destroy(new Error("Backend timeout")),
        );
        upstream.end(body);
      },
    );
    const outgoing = new Headers({ "Cache-Control": "no-store" });
    for (const key of [
      "content-type",
      "cache-control",
      "x-accel-buffering",
      "x-content-type-options",
    ]) {
      const value =
        (Array.isArray(response.headers[key])
          ? response.headers[key]!.join(", ")
          : response.headers[key]) ?? null;
      if (value !== null) outgoing.set(key, value);
    }
    for (const cookie of response.headers["set-cookie"] || []) {
      outgoing.append("set-cookie", cookie);
    }
    // Forward the stream directly: EventSource must not wait for an EOF.
    const status = response.statusCode || 502;
    const empty = request.method === "HEAD" || [204, 205, 304].includes(status);
    return new Response(
      empty ? null : (Readable.toWeb(response) as ReadableStream<Uint8Array>),
      { status, headers: outgoing },
    );
  } catch {
    return Response.json(
      { error: "Serveur local indisponible" },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
