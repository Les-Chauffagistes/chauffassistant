import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const json = path => JSON.parse(readFileSync(new URL(`../../${path}`,import.meta.url),'utf8'));
test('release versions agree across both packages and lockfiles', () => {
  const version=readFileSync(new URL('../../version.txt',import.meta.url),'utf8').trim();
  assert.match(version,/^\d+\.\d+\.\d+$/);
  assert.equal(json('.release-please-manifest.json')['.'],version);
  const python=readFileSync(new URL('../../backend/pyproject.toml',import.meta.url),'utf8');
  assert.equal(python.match(/^version = "([^"]+)"/m)?.[1],version);
  for(const directory of ['frontend','zigbee']) {
    assert.equal(json(`${directory}/package.json`).version,version);
    const lock=json(`${directory}/package-lock.json`);
    assert.equal(lock.version,version);
    assert.equal(lock.packages[''].version,version);
  }
});
test('the browser container and test package use the same pinned version', () => {
  const version=json('frontend/package.json').devDependencies['@playwright/test'];
  const workflow=readFileSync(new URL('../../.github/workflows/ci.yml',import.meta.url),'utf8');
  assert.ok(workflow.includes(`mcr.microsoft.com/playwright:v${version}-noble`));
});
