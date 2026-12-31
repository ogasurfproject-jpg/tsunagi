// A second reader for order-one-transfer-v1 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createHash } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// the members of an effect in the order RFC 8785 writes them
const NAMES = ["amount", "asset", "destination", "finality", "network", "payer", "rail", "relation"];
const ORDER = ["contested", "other_terms", "terms_not_said", "nobody_said_which", "another_order", "no_identity", "seen_differently", "no_match", "not_seen"];
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const isText = (v) => typeof v === "string" && v.length > 0 && v.isWellFormed();
const units = (v) => (typeof v === "string" && /^[1-9][0-9]*$/.test(v) ? BigInt(v) : null);

function effectOf(e) {
  if (!isObject(e) || Object.keys(e).length !== NAMES.length || !NAMES.every((n) => Object.hasOwn(e, n) && isText(e[n]))) return null;
  const amount = units(e.amount);
  if (amount === null || !["processed", "confirmed", "finalized"].includes(e.finality) || !["exact", "minimum"].includes(e.relation)) return null;
  const written = "{" + NAMES.map((n) => JSON.stringify(n) + ":" + JSON.stringify(e[n])).join(",") + "}";
  return { ...e, units: amount, sha256: createHash("sha256").update(written).digest("hex") };
}

function fits(t, e) {
  const amount = units(t.amount);
  if (amount === null || ["rail", "network", "asset", "payer", "destination"].some((n) => t[n] !== e[n])) return false;
  return e.relation === "minimum" ? amount >= e.units : amount === e.units;
}

// the name of one transfer, or null: JSON of its four parts, so that no two transfers share a name
const nameOf = (t) => ([t.rail, t.network, t.tx].every(isText) && Number.isSafeInteger(t.index) && t.index >= 0
  ? JSON.stringify([t.rail, t.network, t.tx, t.index + 0]) : null);

function before(a, b) {
  const [p, q] = [JSON.parse(a), JSON.parse(b)];
  for (const i of [0, 1, 2]) {
    const c = Buffer.compare(Buffer.from(p[i]), Buffer.from(q[i]));
    if (c !== 0) return c;
  }
  return p[3] - q[3];
}

const answer = (state, because, name, extra) => {
  const [rail, network, tx, index] = name === null ? [null, null, null, null] : JSON.parse(name);
  return { state, because, rail, network, tx, index, extra };
};

export function read(c) {
  if (!isObject(c.order) || ![c.orders, c.seen, c.belongs, c.kept].every((l) => Array.isArray(l) && l.every(isObject)) || !c.seen.every((s) => isObject(s.transfer))) throw new Error("not a case");
  const { checkout_id: checkout, effect_sha256: terms } = c.order;
  const mine = c.orders.filter((o) => o.checkout_id === checkout && o.effect_sha256 === terms);
  if (mine.length !== 1 || !isText(checkout) || !isText(terms)) throw new Error("not a case");
  const effect = effectOf(mine[0].effect);
  if (effect === null) return answer("unknown", "effect_unclear", null, 0);
  if (effect.sha256 !== terms) return answer("unknown", "effect_changed", null, 0);

  // name -> what is known of that transfer: the sights of it, and who is named by a claim on it
  const transfers = new Map();
  const at = (name) => transfers.get(name) ?? transfers.set(name, { looks: [], forMe: false, kept: false, otherTerms: false, noTerms: false, others: false }).get(name);
  const claim = (x, held) => {
    const known = at(nameOf(x));
    if (x.checkout_id !== checkout) known.others = true;            // also when a note does not say for which checkout
    else if (!isText(x.effect_sha256)) known.noTerms = true;
    else if (x.effect_sha256 !== terms) known.otherTerms = true;
    else { known.forMe = true; known.kept ||= held; }
  };
  const worth = new Set();
  for (const { transfer: t } of c.seen) {
    const name = nameOf(t);
    if (name !== null) at(name).looks.push(t);
    else worth.add(fits(t, effect) ? "no_identity" : "no_match");
  }
  for (const k of c.kept) if (nameOf(k) !== null) claim(k, true);
  for (const b of c.belongs) if (nameOf(b) !== null && isText(b.checkout_id) && isText(b.said_by)) claim(b, false);

  const paying = [];
  for (const [name, k] of transfers) {
    const named = k.forMe || k.otherTerms || k.noTerms;
    if (!named && k.looks.length === 0) continue;
    const agree = k.looks.every((t) => ["asset", "payer", "destination", "amount"].every((n) => (t[n] ?? null) === (k.looks[0][n] ?? null)));
    if (k.forMe && (k.others || k.otherTerms)) worth.add("contested");
    else if (named && !k.forMe) worth.add(k.otherTerms ? "other_terms" : "terms_not_said");
    else if (!agree) worth.add("seen_differently");
    else if (k.looks.length > 0 && !fits(k.looks[0], effect)) worth.add("no_match");
    else if (!k.forMe) worth.add(k.others ? "another_order" : "nobody_said_which");
    else if (k.looks.length > 0 || k.kept) paying.push({ name, kept: k.kept });
    else worth.add("not_seen");
  }
  if (paying.length === 0) return answer("unknown", ORDER.find((w) => worth.has(w)) ?? "nothing_seen", null, 0);
  paying.sort((a, b) => Number(b.kept) - Number(a.kept) || before(a.name, b.name));
  return answer("settled", paying[0].kept ? "kept" : "said_so", paying[0].name, paying.length - 1);
}

const args = process.argv.slice(2);
const direct = process.argv[1] !== undefined && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
if (direct && args[0] === "--batch" && args.length === 3) {
  const out = {};
  for (const b of JSON.parse(readFileSync(args[1], "utf8"))) {
    try { out[b.name] = read(b.case); } catch (e) { out[b.name] = { error: String(e).slice(0, 160) }; }
  }
  writeFileSync(args[2], JSON.stringify(out, null, 1));
} else if (direct && args.length === 1) {
  console.log(JSON.stringify(read(JSON.parse(readFileSync(args[0], "utf8")))));
} else if (direct) {
  console.error("usage: node reader.mjs CASE.json | node reader.mjs --batch IN.json OUT.json");
  process.exit(2);
}
