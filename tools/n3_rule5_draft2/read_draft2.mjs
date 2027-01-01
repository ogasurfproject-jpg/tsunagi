// ReceiptOS N3, configuration reading, draft 2, in JavaScript (Node.js 16 or later, nothing to install, no network).
//
//     node read_draft2.mjs CLAIM CONFIG EVIDENCE RECEIPT REGISTRY
//
// The same output and exit codes as read_draft2.py, and no code from it. It does not use JSON.parse: that keeps the last of
// two equal member names, reads 0.60 as 0.6, and moves a member with a number for a name to the front. This parser keeps
// each object as a list of pairs and each number as the text that stood in the file, and refuses what Python would write
// in another way.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";

const PIN = "1aa7dea3e0fdfca1f30415f1d5f57acea82c5b5d9c9980364e5371bb59b133c7";
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
class Unreadable extends Error {}
const no = (why) => { throw new Unreadable(why); };
const LIMIT = 200; // levels of nesting, and digits of a number: far more than a receipt has, and the same in both readers

// A value is {o: [[name, value]...]}, {a: [value...]}, {s: string}, {n: text}, or {w: "true" | "false" | "null"}.
function parse(bytes) {
  for (const b of bytes) if (b > 0x7f) no("a byte that is not ASCII");
  const t = bytes.toString("latin1");
  let i = 0;
  const ws = () => { while (i < t.length && " \t\r\n".includes(t[i])) i++; };
  const take = (c) => { if (t[i] !== c) no(`expected ${c} at byte ${i}`); i++; };
  const text = () => {
    take('"');
    let out = "";
    for (;;) {
      if (i >= t.length) no("a string without an end");
      const c = t[i++];
      if (c === '"') return out;
      if (c.charCodeAt(0) < 0x20) no("a control character in a string");
      if (c !== "\\") { out += c; continue; }
      const e = t[i++];
      if (e === "u") {
        const h = t.slice(i, i + 4);
        if (!/^[0-9a-fA-F]{4}$/.test(h)) no("a broken \\u escape");
        out += String.fromCharCode(parseInt(h, 16));
        i += 4;
      } else {
        const k = '"\\/bfnrt'.indexOf(e ?? "");
        if (!e || k < 0) no("an escape that JSON does not have");
        out += '"\\/\b\f\n\r\t'[k];
      }
    }
  };
  const value = (depth) => {
    if (depth > LIMIT) no("nested too deeply");
    ws();
    const c = t[i];
    if (c === "{") {
      i++; ws();
      const o = [];
      if (t[i] === "}") { i++; return { o }; }
      for (;;) {
        ws();
        const name = text();
        if (o.some(([k]) => k === name)) no("a member name stands twice in one object");
        ws(); take(":");
        o.push([name, value(depth + 1)]);
        ws();
        if (t[i] === ",") { i++; continue; }
        take("}");
        return { o };
      }
    }
    if (c === "[") {
      i++; ws();
      const a = [];
      if (t[i] === "]") { i++; return { a }; }
      for (;;) {
        a.push(value(depth + 1));
        ws();
        if (t[i] === ",") { i++; continue; }
        take("]");
        return { a };
      }
    }
    if (c === '"') return { s: text() };
    for (const w of ["true", "false", "null"]) if (t.startsWith(w, i)) { i += w.length; return { w }; }
    const m = /^-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?/.exec(t.slice(i, i + 2 * LIMIT));
    if (!m) no(`no JSON value at byte ${i}`);
    i += m[0].length;
    const n = m[0];
    if (n.length > LIMIT) no(`a number of more than ${LIMIT} characters`);
    if (m[2] || n === "-0") no(`the number ${n} is not in the one spelling that every reader writes`);
    if (m[1]) {
      const v = Number(n), abs = Math.abs(v);
      if (String(v) !== n || abs < 1e-4 || abs >= 1e16) no(`the number ${n} is not in the one spelling that every reader writes`);
    }
    return { n };
  };
  const v = value(0);
  ws();
  if (i !== t.length) no("something stands after the value");
  return v;
}

const byCodePoint = ([a], [b]) => {
  const x = Array.from(a, (c) => c.codePointAt(0)), y = Array.from(b, (c) => c.codePointAt(0));
  for (let i = 0; i < x.length && i < y.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
};
const SHORT = { '"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t" };
const quote = (s) => '"' + s.replace(/["\\]|[^ -~]/g, (c) => SHORT[c] ?? "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0")) + '"';
const write = (v) => v.o ? "{" + [...v.o].sort(byCodePoint).map(([k, x]) => quote(k) + ":" + write(x)).join(",") + "}"
  : v.a ? "[" + v.a.map(write).join(",") + "]" : v.s !== undefined ? quote(v.s) : v.n ?? v.w;
const get = (v, name) => (v?.o ?? no(`no object where ${name} was expected`)).find(([k]) => k === name)?.[1];
const str = (v) => v?.s;
const digestOf = (v) => hash(Buffer.from(write(v), "latin1"));

const S = (s) => ({ s });
const W = (w) => ({ w: String(w) });

function read([claimRaw, configRaw, evidenceRaw, receiptRaw, registryRaw]) {
  // Rule 1
  const members = get(parse(evidenceRaw), "members")?.a ?? no("the evidence set has no list of members");
  const ids = members.map((m) => str(get(m, "id")));
  if (ids.length !== 4 || ["config", "receipt", "registry", "runtime"].some((x) => !ids.includes(x)))
    no("the evidence set does not list config, receipt, registry and runtime once each");
  const member = (name) => members[ids.indexOf(name)];
  if (str(get(member("runtime"), "status")) !== "UNAVAILABLE" || str(get(member("runtime"), "reasonCode")) !== "WITHHELD_BY_DESIGN")
    no("this draft covers a runtime that is withheld by design");
  for (const [name, raw] of [["config", configRaw], ["receipt", receiptRaw], ["registry", registryRaw]]) {
    const m = member(name), differs = [];
    if (str(get(m, "status")) !== "PRESENT") no(`${name} is not marked as present`);
    if (str(get(m, "byteLength")) !== String(raw.length)) differs.push(S("byteLength"));
    if (str(get(m, "digest")) !== hash(raw)) differs.push(S("digest"));
    if (differs.length) return [3, { o: [["transfer", S("damaged")], ["member", S(name)], ["differs", { a: differs }]] }];
  }
  // Rule 2
  const claimed = str(get(parse(claimRaw), "receiptId")) ?? no("the claim names no receipt");
  let digestCheck = "never_ran", computed = W(null), equal = W(null), own = W(null);
  const stop = (outcome, reason) => [0, { o: [
    ["schema", S("receiptos.n3.configuration-reading.draft2")], ["receiptId", S(claimed)], ["evidenceSetDigest", S(hash(evidenceRaw))],
    ["checks", { o: [["receipt_digest", S(digestCheck)], ...["registry_binding", "gate_trace", "selector_scores"].map((k) => [k, S("never_ran")])] }],
    ["computedReceiptId", computed], ["computedRegistryDigest", W(null)], ["selectorInvoked", W(false)],
    ["configurationBinding", { o: [["embeddedEqualsPinned", equal], ["storedDigestEqualsRecomputed", own]] }],
    ["outcome", S(outcome)], ["reasonCode", S(reason)]] }];
  // Rule 3
  if (hash(configRaw) !== PIN) return stop("UNVERIFIABLE", "CONFIG_PIN_MISMATCH");
  // Rule 4
  const receipt = parse(receiptRaw);
  const names = "receipt_version decision state_snapshot registry runtime_config candidates gate_trace verdict execution".split(" ");
  const inId = names.map((k) => [k, get(receipt, k)]).filter(([, v]) => v !== undefined && v.w !== "null");
  const id = "kvrx-" + digestOf({ o: inId });
  computed = S(id);
  if (str(get(receipt, "receipt_version")) !== "0.1" || str(get(receipt, "receipt_id")) !== id || claimed !== id) {
    digestCheck = "failed";
    return stop("REFUTED", "RECEIPT_MISMATCH");
  }
  digestCheck = "passed";
  // Rule 5
  const block = get(receipt, "runtime_config")?.o ?? no("the receipt has no runtime_config object");
  const rest = { o: block.filter(([k]) => k !== "config_digest") };
  const same = write(rest) === write(parse(configRaw));
  const kept = str(block.find(([k]) => k === "config_digest")?.[1]) === digestOf(rest);
  equal = W(same);
  own = W(kept);
  return same && kept ? stop("NOT_DECIDED", "DRAFT_SCOPE_ENDED") : stop("REFUTED", "CONFIG_BINDING_MISMATCH");
}

if (process.argv.length !== 7) {
  console.error("node read_draft2.mjs CLAIM CONFIG EVIDENCE RECEIPT REGISTRY");
  process.exit(2);
}
try {
  const [code, out] = read(process.argv.slice(2).map((p) => readFileSync(p)));
  process.stdout.write(write(out));
  process.exitCode = code;
} catch (e) {
  if (!(e instanceof Unreadable)) throw e;
  console.error(`cannot be read under this draft: ${e.message}`);
  process.exitCode = 2;
}
