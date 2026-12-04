const test = require("node:test");
const assert = require("node:assert/strict");
const http = require("node:http");
require("../scripts/audit-peer.cjs");

test("the web server replaces a forged audit IP with its actual TCP peer", async () => {
  const server = http.createServer((request, response) => {
    response.end(
      JSON.stringify({ ip: request.headers["x-chauffassistant-client-ip"] }),
    );
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  try {
    const reply = await fetch(`http://127.0.0.1:${server.address().port}/`, {
      headers: {
        "x-chauffassistant-client-ip": "203.0.113.66",
        "x-forwarded-for": "203.0.113.66",
      },
    });
    assert.deepEqual(await reply.json(), { ip: "127.0.0.1" });
  } finally {
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
});
