// Preloaded by the standalone server. Trust the TCP peer, not forwarding headers.
const http = require("node:http");
const https = require("node:https");
const fs = require("node:fs");

for (const Server of [http.Server, https.Server]) {
  const emit = Server.prototype.emit;
  Server.prototype.emit = function (event, ...args) {
    if (event === "request") {
      const request = args[0];
      delete request.headers["x-chauffassistant-client-ip"];
      const peer = request.socket?.remoteAddress;
      if (peer) request.headers["x-chauffassistant-client-ip"] = peer.replace(/^::ffff:/, "");
    }
    return emit.call(this, event, ...args);
  };
}

const { HTTPS_CERT_FILE: cert, HTTPS_KEY_FILE: key } = process.env;
if (cert || key) {
  if (!cert || !key) throw new Error("HTTPS_CERT_FILE et HTTPS_KEY_FILE sont nécessaires ensemble.");
  const credentials = { cert: fs.readFileSync(cert), key: fs.readFileSync(key) };
  // Next's standalone entry point creates its listener through node:http.
  http.createServer = (options, listener) =>
    typeof options === "function"
      ? https.createServer(credentials, options)
      : https.createServer({ ...options, ...credentials }, listener);
}
