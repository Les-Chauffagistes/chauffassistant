import {execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';

export function isConventional(subject) {
  return /^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([^()\r\n]+\))?!?: \S[^\r\n]*$/.test(subject);
}

export function isConventionalCommit(subject) {
  const reverted = /^Revert "([^\r\n]+)"$/.exec(subject);
  return isConventional(reverted ? reverted[1] : subject);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const title = process.env.PR_TITLE;
  const before = process.env.BASE_SHA;
  const range = before && !/^0+$/.test(before) ? `${before}..HEAD` : 'HEAD';
  const subjects = execFileSync(
    'git', ['log', '--no-merges', '--format=%s', ...(range === 'HEAD' ? ['-1'] : []), range],
    {encoding: 'utf8'},
  ).trim().split('\n').filter(Boolean);
  const invalid = subjects.filter(subject => !isConventionalCommit(subject));
  if (title && !isConventional(title)) invalid.unshift(title);
  if (invalid.length) {
    console.error('Conventional Commits requis : type(scope): description, par exemple feat(heating): add zone schedules.');
    for (const subject of invalid) console.error(JSON.stringify(subject));
    process.exitCode = 1;
  } else console.log(`${subjects.length} titre(s) de commit valide(s).`);
}
