/** Identify installer inputs independently of documentation and website commits. */
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");

const paths = [
  "backend",
  "frontend",
  "zigbee",
  "packaging",
  "scripts/distribution",
  ".github/workflows/build-installers.yml",
  ".release-please-manifest.json",
];
const formats = {
  "linux-x64": "deb",
  "windows-x64": "exe",
};

function fingerprint(cwd, configuration = {}) {
  const tree = execFileSync(
    "git",
    ["ls-tree", "-r", "-z", "HEAD", "--", ...paths],
    { cwd },
  );
  return createHash("sha256")
    .update("chauffassistant-installer-inputs-v1\0")
    .update(tree)
    .update(
      JSON.stringify({
        baseUrl: configuration.baseUrl || "",
        publicKey: configuration.publicKey || "",
        signedUpdates: configuration.signedUpdates === true,
      }),
    )
    .digest("hex");
}

function marker(hash) {
  if (!/^[a-f0-9]{64}$/.test(hash))
    throw new Error("Invalid build fingerprint");
  return `<!-- chauffassistant-build-inputs:v1:${hash} -->`;
}

function reusable(release, hash, configuration = {}) {
  const version = /^server-v(\d+\.\d+\.\d+)$/.exec(release.tag_name || "")?.[1];
  if (
    !version ||
    release.draft ||
    release.prerelease ||
    !release.body?.includes(marker(hash))
  )
    return false;
  const names = [
    ...Object.entries(formats).map(
      ([platform, suffix]) =>
        `ChauffAssistant-${version}-${platform}.${suffix}`,
    ),
    "manual-manifest.json",
    "SHA256SUMS.txt",
    ...(configuration.signedUpdates ? ["server-manifest.json"] : []),
  ];
  return names.every((name) =>
    release.assets?.some(
      (asset) =>
        asset.name === name && asset.state === "uploaded" && asset.size > 0,
    ),
  );
}

module.exports = { fingerprint, formats, marker, reusable };
