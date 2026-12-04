// Trust the TCP peer, never a client-supplied forwarding header.
// Preload before Next.js so both production and development requests are covered.
const { Server } = require("node:http");
const emit = Server.prototype.emit;
Server.prototype.emit = function (event, ...args) {
  if (event === "request") {
    const request = args[0];
    delete request.headers["x-chauffassistant-client-ip"];
    const peer = request.socket?.remoteAddress;
    if (peer)
      request.headers["x-chauffassistant-client-ip"] = peer.replace(
        /^::ffff:/,
        "",
      );
  }
  return emit.call(this, event, ...args);
};
