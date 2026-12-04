/** Resolve Docker versions exclusively from published local-server releases. */
function versionOf(release) {
  if (release.draft || release.prerelease) return null;
  return /^server-v(\d+\.\d+\.\d+)$/.exec(release.tag_name || "")?.[1] || null;
}

function newest(releases) {
  return releases.filter(versionOf).sort((a, b) => {
    const av = versionOf(a).split(".").map(Number);
    const bv = versionOf(b).split(".").map(Number);
    for (let index = 0; index < 3; index++) {
      if (av[index] !== bv[index]) return bv[index] - av[index];
    }
    return 0;
  })[0] || null;
}

function selectRelease(releases, { tag, revision } = {}) {
  if (tag && !/^server-v\d+\.\d+\.\d+$/.test(tag)) {
    throw new Error("Expected a stable server-vX.Y.Z release tag");
  }
  if (!tag && !/^[a-f0-9]{40}$/.test(revision || "")) {
    throw new Error("Missing tested source revision");
  }
  const release = newest(releases.filter(release =>
    tag ? release.tag_name === tag : release.target_commitish === revision
  ));
  if (!release) throw new Error("No matching published stable server release");
  return { release, version: versionOf(release) };
}

module.exports = { versionOf, newest, selectRelease };
