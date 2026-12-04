const { createRequire } = await import("node:module");
const require = createRequire(import.meta.url);
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { mkdtempSync, mkdirSync, writeFileSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { execFileSync } = require("node:child_process");
const {
  fingerprint,
  marker,
  reusable,
} = require("../distribution/build-inputs.cjs");

test("website/docs commits reuse installer inputs; backend and configuration changes invalidate them", () => {
  const cwd = mkdtempSync(join(tmpdir(), "chauff-inputs-"));
  const git = (...args) => execFileSync("git", args, { cwd, stdio: "pipe" });
  const commit = () => {
    git("add", ".");
    git(
      "-c",
      "user.name=Test",
      "-c",
      "user.email=test@example.test",
      "commit",
      "-m",
      "test",
    );
  };
  try {
    git("init");
    for (const dir of ["backend", "website", "docs"]) mkdirSync(join(cwd, dir));
    writeFileSync(join(cwd, "backend/app.py"), "original");
    commit();
    const original = fingerprint(cwd);
    writeFileSync(join(cwd, "website/page.tsx"), "new website");
    writeFileSync(join(cwd, "docs/readme.md"), "new documentation");
    commit();
    assert.equal(fingerprint(cwd), original);
    assert.notEqual(fingerprint(cwd, { publicKey: "new key" }), original);
    assert.notEqual(fingerprint(cwd, { signedUpdates: true }), original);
    assert.notEqual(
      fingerprint(cwd, { baseUrl: "https://example.test" }),
      original,
    );
    writeFileSync(join(cwd, "backend/app.py"), "changed");
    commit();
    assert.notEqual(fingerprint(cwd), original);
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
});

test("only complete published Windows/Linux releases with identical inputs can skip builds", () => {
  const hash = "a".repeat(64);
  const release = {
    tag_name: "server-v0.2.8",
    draft: false,
    prerelease: false,
    body: marker(hash),
    assets: [
      "linux-x64.deb",
      "windows-x64.exe",
    ]
      .map((platform) => ({
        name: `ChauffAssistant-0.2.8-${platform}`,
        state: "uploaded",
        size: 100,
      }))
      .concat(
        ["manual-manifest.json", "SHA256SUMS.txt"].map((name) => ({
          name,
          state: "uploaded",
          size: 100,
        })),
      ),
  };
  assert.equal(reusable(release, hash), true);
  assert.equal(reusable(release, hash, { signedUpdates: true }), false);
  assert.equal(
    reusable(
      {
        ...release,
        assets: [
          ...release.assets,
          { name: "server-manifest.json", state: "uploaded", size: 100 },
        ],
      },
      hash,
      { signedUpdates: true },
    ),
    true,
  );
  for (const patch of [
    { draft: true },
    { prerelease: true },
    { body: "" },
    { assets: release.assets.slice(1) },
    { assets: release.assets.map((asset) => ({ ...asset, size: 0 })) },
    { assets: release.assets.map((asset) => ({ ...asset, state: "new" })) },
  ])
    assert.equal(reusable({ ...release, ...patch }, hash), false);
  assert.equal(reusable(release, "b".repeat(64)), false);
});
