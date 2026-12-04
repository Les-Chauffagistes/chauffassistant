import {test} from 'node:test';
import assert from 'node:assert/strict';
import {isConventional, isConventionalCommit} from '../check-commits.mjs';

test('accepts features, release commits and breaking changes', () => {
  for (const title of ['feat(heating): add zones', 'fix: restore pairing', 'feat(api)!: remove legacy controls', 'chore(main): release 0.2.0', 'docs: add screenshots']) assert.equal(isConventional(title), true, title);
});
test('rejects empty subjects, unknown types, missing separators and multiline titles', () => {
  for (const title of ['', 'Update everything', 'features: zones', 'fix: ', 'fix:no space', 'fix(): empty scope', 'fix: first\nsecond']) assert.equal(isConventional(title), false, title);
});

test('accepts a native Git revert of a conventional commit, while PR titles stay conventional', () => {
  const title = 'Revert "fix(ci): notify the website after publishing installers"';
  assert.equal(isConventionalCommit(title), true);
  assert.equal(isConventional(title), false);
  assert.equal(isConventionalCommit('Revert "Update everything"'), false);
  assert.equal(isConventionalCommit('Revert "fix: missing closing quote'), false);
});
