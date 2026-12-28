#!/usr/bin/env node
// canon-key-order-v0: this project's JavaScript writer of the member order of RFC 8785 (JCS), section 3.2.3.
//
//     node writer.mjs --batch IN OUT      the board's batch: [{"name", "input"}] in, {"<name>": {"canonical_hex"}} out
//     node writer.mjs TEXT                one JSON text in, its canonical bytes as hex out
//
// Written from RFC 8785 alone, with nothing but Node itself. Each object is written member by member, its names sorted by
// their UTF-16 code units (the default order of Array.prototype.sort on strings), at every level; an array keeps its
// order. Strings and numbers are written by JSON.stringify, which RFC 8785 3.2.2 adopts; only integers of magnitude below
// 2^53 are accepted, the numbers this corpus uses, and a string with a lone surrogate is refused, as by the Python writer
// beside this file. The sorted names are never put into a new object and handed to JSON.stringify: an object lists the
// names that are array indices ("0" to "4294967294") first, in number order, whatever order they were added in.
import { readFileSync, writeFileSync } from 'node:fs';

class Refused extends Error {}

const LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;

function str(s) {
  if (LONE.test(s)) throw new Refused('a string that is not valid Unicode (a lone surrogate)');
  return JSON.stringify(s);
}

function value(v) {
  if (v === null) return 'null';
  if (v === true) return 'true';
  if (v === false) return 'false';
  if (typeof v === 'number') {
    if (!Number.isInteger(v) || Math.abs(v) >= 2 ** 53) throw new Refused('a number this writer does not write');
    return JSON.stringify(v);
  }
  if (typeof v === 'string') return str(v);
  if (Array.isArray(v)) return '[' + v.map(value).join(',') + ']';
  if (typeof v === 'object') {
    const names = Object.keys(v).sort();
    return '{' + names.map((k) => str(k) + ':' + value(v[k])).join(',') + '}';
  }
  throw new Refused('not a JSON value');
}

function canonical(text) {
  // a member name used twice is not in this corpus: JSON.parse would keep the last, and this writer does not look
  const v = JSON.parse(text);
  return Buffer.from(value(v), 'utf8');
}

function batch(src, dst) {
  const cases = JSON.parse(readFileSync(src, 'utf8'));
  const out = {};
  for (const c of cases) {
    try {
      out[c.name] = { canonical_hex: canonical(c.input).toString('hex') };
    } catch (e) {
      out[c.name] = e instanceof Refused ? { rejected: true, why: e.message } : { error: `${e.name}: ${e.message}` };
    }
  }
  const keys = Object.keys(out).sort();
  writeFileSync(dst, '{\n' + keys.map((k) => ' ' + JSON.stringify(k) + ': ' + JSON.stringify(out[k])).join(',\n') + '\n}\n');
  return 0;
}

const a = process.argv.slice(2);
if (a.length === 3 && a[0] === '--batch') process.exit(batch(a[1], a[2]));
else if (a.length === 1) console.log(canonical(a[0]).toString('hex'));
else { console.error('node writer.mjs --batch IN OUT | node writer.mjs TEXT'); process.exit(2); }
