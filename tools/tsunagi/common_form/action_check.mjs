// The GitHub Action beside this file (action.yml), in JavaScript, for a runner without Python 3.9: the same inputs, lines,
// summary, report and outputs as action_check.py, which says what each is. Node 20 or later, nothing installed.
import { closeSync, mkdtempSync, openSync, readSync, appendFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { because, findings, Unreadable } from './common_form.mjs';

const SHOWN = 100;
const MAX_BYTES = 1 << 20;   // common_form.mjs refuses more; one byte past it is enough to know

const data = (s) => s.replaceAll('%', '%25').replaceAll('\r', '%0D').replaceAll('\n', '%0A').replaceAll('::', ': :');
const prop = (s) => data(s).replaceAll(':', '%3A').replaceAll(',', '%2C');
const md = (s) => [['&', '&amp;'], ['<', '&lt;'], ['>', '&gt;'], ['|', '&#124;'], ['`', '&#96;'], ['[', '&#91;'],
  [']', '&#93;'], ['\r', ' '], ['\n', ' ']].reduce((t, [a, b]) => t.replaceAll(a, b), s);
const place = (path) => JSON.stringify(path || '/');

function readCard(name) {
  const fd = openSync(name, 'r');
  try {
    const buf = Buffer.alloc(MAX_BYTES + 1);
    let got = 0;
    for (let n; got < buf.length && (n = readSync(fd, buf, got, buf.length - got, null)) > 0;) got += n;
    return new Uint8Array(buf.subarray(0, got));
  } finally {
    closeSync(fd);
  }
}

function check(name, guard) {
  let bad;
  try {
    bad = findings(readCard(name), guard);
  } catch (e) {
    if (!(e instanceof Unreadable) && !(e && typeof e.code === 'string')) throw e;
    return { card: name, result: 'unreadable', findings: [], unreadable: String(e.message || e.name) };
  }
  return { card: name, result: bad.length ? 'not-common-form' : 'common-form', findings: bad };
}

function main() {
  const names = (process.env.CF_CARDS || '').split(/\r\n|\r|\n/).map((x) => x.trim()).filter(Boolean);
  const guard = (process.env.CF_GUARD ?? 'false').trim();
  if (guard !== 'true' && guard !== 'false') {
    console.log(`::error title=A2A common form::guard is true or false, not ${data(guard)}`);
    return 2;
  }
  if (!names.length) {
    console.log('::error title=A2A common form::no card was given: card takes one path a line');
    return 2;
  }
  const cards = names.map((x) => check(x, guard === 'true'));
  const count = (k) => cards.filter((c) => c.result === k).length;
  const result = count('unreadable') ? 'unreadable' : count('not-common-form') ? 'not-common-form' : 'common-form';
  const rows = [];
  for (const c of cards) {
    if (c.result === 'unreadable') {
      console.log(`::error file=${prop(c.card)},title=A2A card unreadable::unreadable: ${data(c.unreadable)}`);
      rows.push(`| <code>${md(c.card)}</code> | unreadable | | ${md(c.unreadable)} |`);
    } else if (c.result === 'common-form') {
      console.log(`common form: ${data(c.card)}`);
      rows.push(`| <code>${md(c.card)}</code> | common form | | |`);
    }
    for (const [path, why] of c.findings.slice(0, SHOWN)) {
      console.log(`::error file=${prop(c.card)},title=Not in A2A common form::${data(`${place(path)} ${why}: ${because(path, why)}`)}`);
      rows.push(`| <code>${md(c.card)}</code> | not common form | <code>${md(place(path))}</code> | ${why}: ${md(because(path, why))} |`);
    }
    if (c.findings.length > SHOWN) {
      const more = c.findings.length - SHOWN;
      console.log(`::error file=${prop(c.card)},title=Not in A2A common form::and ${more} more reasons, all in the report`);
      rows.push(`| <code>${md(c.card)}</code> | | | and ${more} more reasons, all in the report |`);
    }
  }
  const line = `${cards.length} cards: ${count('common-form')} in common form, ${count('not-common-form')} not, `
    + `${count('unreadable')} unreadable${guard === 'true' ? ' (guard)' : ''}`;
  console.log(line);
  const report = join(mkdtempSync(join(process.env.RUNNER_TEMP || tmpdir(), 'common-form-')), 'report.json');
  writeFileSync(report, JSON.stringify({ guard: guard === 'true', result, cards }, null, 1));
  if (process.env.GITHUB_STEP_SUMMARY) {
    appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## A2A common form\n\n${line}\n\n| card | result | place | reason |\n`
      + `|---|---|---|---|\n${rows.join('\n')}\n\n`);
  }
  if (process.env.GITHUB_OUTPUT) {
    appendFileSync(process.env.GITHUB_OUTPUT, `result=${result}\nreport=${report.replace(/[\r\n]/g, '')}\n`);
  }
  return result === 'common-form' ? 0 : 1;
}

process.exitCode = main();
