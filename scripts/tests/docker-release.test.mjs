import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';

const require = createRequire(import.meta.url);
const { selectRelease, newest } = require('../docker-release.cjs');
const revision = 'a'.repeat(40);
const release = (version, extra = {}) => ({
  tag_name: `server-v${version}`, target_commitish: revision,
  draft: false, prerelease: false, ...extra,
});

test('Docker uses the server version matching the tested installer revision', () => {
  const releases = [release('0.2.7'), release('0.2.8', {target_commitish: 'b'.repeat(40)}),
    release('0.2.9', {draft: true}), release('0.2.10', {prerelease: true}),
    {...release('0.2.0'), tag_name: 'v0.2.0'}];
  assert.equal(selectRelease(releases, {revision}).version, '0.2.7');
  assert.throws(() => selectRelease(releases, {revision: 'c'.repeat(40)}));
  assert.throws(() => selectRelease(releases, {revision: 'main'}));
});

test('manual backfill resolves only an existing published stable server release', () => {
  const releases = [release('0.2.7'), release('0.2.8', {draft: true})];
  assert.equal(selectRelease(releases, {tag: 'server-v0.2.7'}).release.target_commitish, revision);
  for (const tag of ['server-v0.2.8', 'server-v0.2.9', 'v0.2.0', 'main', '../main']) {
    assert.throws(() => selectRelease(releases, {tag}));
  }
});

test('latest is determined numerically and ignores drafts and previews', () => {
  assert.equal(newest([release('0.2.9'), release('0.2.10'), release('0.3.0', {draft: true})]).tag_name,
    'server-v0.2.10');
  assert.equal(newest([release('0.2.7', {prerelease: true})]), null);
});

function workflowScript(step) {
  const workflow = readFileSync(new URL('../../.github/workflows/build-server-images.yml', import.meta.url), 'utf8');
  const section = workflow.split(`      - name: ${step}\n`)[1];
  return section.split('          script: |\n')[1]
    .split(/\n(?=      - |  [^ ])/)[0].replace(/^            /gm, '');
}

test('installer reuse skips Docker work before fetching any releases', async () => {
  const script = workflowScript('Resolve the published server release');
  const outputs = {};
  const github = {rest: {actions: {listJobsForWorkflowRun: 'jobs'}},
    paginate: async (method) => {assert.equal(method, 'jobs'); return [{name: 'publish', conclusion: 'skipped'}];}};
  const core = {setOutput: (name, value) => {outputs[name] = value;}, summary: {
    addRaw() {return this;}, async write() {},
  }};
  const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  await new AsyncFunction('require', 'github', 'context', 'core', script)(
    () => ({selectRelease}), github,
    {eventName: 'workflow_run', repo: {}, payload: {workflow_run: {id: 123}}}, core,
  );
  assert.deepEqual(outputs, {required: 'false'});
});

test('backfilling an older release cannot promote latest', async () => {
  const script = workflowScript('Check whether this release is still the newest stable');
  const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  const outputs = {};
  await new AsyncFunction('github', 'context', 'core', 'process', script)(
    {rest: {repos: {listReleases: 'releases'}}, paginate: async () => [release('0.2.7'), release('0.2.10')]},
    {repo: {}}, {setOutput: (key, value) => {outputs[key] = value;}}, {env: {VERSION: '0.2.7'}},
  );
  assert.equal(outputs.promote, 'false');
});
