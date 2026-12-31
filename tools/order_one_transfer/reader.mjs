// A second reader for order-one-transfer-v0 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createHash } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// the members of an effect in the order RFC 8785 writes them
const NAMES = ["amount", "asset", "destination", "finality", "network", "payer", "rail", "relation"];
const ORDER = ["contested", "nobody_said_which", "another_order", "no_identity", "seen_differently", "no_match", "not_seen"];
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

export function read(c) {
  if (![c.orders, c.seen, c.belongs, c.kept].every((l) => Array.isArray(l) && l.every(isObject)) || !c.seen.every((s) => isObject(s.transfer))) throw new Error("not a case");
  const mine = c.orders.filter((o) => o.checkout_id === c.order);
  if (mine.length !== 1) throw new Error("not a case");
  const unknown = (because) => ({ state: "unknown", because, by: null, extra: 0 });
  const effect = effectOf(mine[0].effect);
  if (effect === null) return unknown("effect_unclear");
  if (effect.sha256 !== mine[0].effect_sha256) return unknown("effect_changed");

  const transfers = new Map();   // name -> { claims, looks, kept }
  const at = (name) => transfers.get(name) ?? transfers.set(name, { claims: new Set(), looks: [], kept: false }).get(name);
  const worth = new Set();
  for (const { transfer: t } of c.seen) {
    const name = nameOf(t);
    if (name !== null) at(name).looks.push(t);
    else worth.add(fits(t, effect) ? "no_identity" : "no_match");
  }
  for (const k of c.kept) if (nameOf(k) !== null && isText(k.checkout_id)) {
    at(nameOf(k)).claims.add(k.checkout_id);
    if (k.checkout_id === c.order) at(nameOf(k)).kept = true;
  }
  for (const b of c.belongs) if (nameOf(b) !== null && isText(b.checkout_id) && isText(b.said_by)) at(nameOf(b)).claims.add(b.checkout_id);

  const paying = [];
  for (const [name, { claims, looks, kept }] of transfers) {
    const forMe = claims.has(c.order);
    if (!forMe && looks.length === 0) continue;
    const agree = looks.every((t) => ["asset", "payer", "destination", "amount"].every((n) => (t[n] ?? null) === (looks[0][n] ?? null)));
    if (forMe && claims.size > 1) worth.add("contested");
    else if (!agree) worth.add("seen_differently");
    else if (looks.length > 0 && !fits(looks[0], effect)) worth.add("no_match");
    else if (!forMe) worth.add(claims.size > 0 ? "another_order" : "nobody_said_which");
    else if (looks.length > 0 || kept) paying.push({ name, kept });
    else worth.add("not_seen");
  }
  if (paying.length === 0) return unknown(ORDER.find((w) => worth.has(w)) ?? "nothing_seen");
  paying.sort((a, b) => Number(b.kept) - Number(a.kept) || before(a.name, b.name));
  return { state: "settled", because: paying[0].kept ? "kept" : "said_so", by: JSON.parse(paying[0].name).join(" "), extra: paying.length - 1 };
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
