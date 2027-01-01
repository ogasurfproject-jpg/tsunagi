// A second reader for order-lost-ack-v0 (SPEC.md beside this file), written separately from reader.py. Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createPublicKey, verify } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";

const PREFIX = "order-lost-ack-v0 ";
const TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

function canon(v) {
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  if (v !== null && typeof v === "object") {
    return "{" + Object.keys(v).sort().map((k) => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  }
  return JSON.stringify(v);
}

function storeKey(hex) {
  const x = Buffer.from(hex, "hex");
  if (x.length !== 32) throw new Error("store key is not 32 bytes");
  return createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: x.toString("base64url") }, format: "jwk" });
}

function signedBy(item, store, type) {
  try {
    const p = item.payload;
    if (!p || p.type !== type || p.kid !== store.kid) return false;
    const msg = Buffer.concat([Buffer.from(PREFIX + type + "\n", "utf8"), Buffer.from(canon(p), "utf8")]);
    const sig = Buffer.from(item.sig_hex, "hex");
    if (sig.length !== 64) return false;
    return verify(null, msg, storeKey(store.ed25519_public_hex), sig);
  } catch {
    return false;
  }
}

export function read(c) {
  const ap = c.approval, store = c.store_key, attempts = c.attempts || [];
  const keys = new Set(attempts.map((a) => a.order_key));
  const left = new Map();
  for (const a of attempts) {
    if ((a.transport === "sent" || a.transport === "timeout") && TIME.test(a.sent_at)) {
      const prev = left.get(a.order_key);
      if (prev === undefined || a.sent_at > prev) left.set(a.order_key, a.sent_at);
    }
  }
  const orders = new Set(), notFound = new Set();
  for (const r of c.receipts || []) {
    const p = r.payload || {};
    if (signedBy(r, store, "receipt") && keys.has(p.order_key) && p.items_digest === ap.items_digest &&
        typeof p.order_id === "string") orders.add(p.order_id);
  }
  for (const l of c.lookups || []) {
    const p = l.payload || {};
    if (!signedBy(l, store, "lookup") || !keys.has(p.order_key)) continue;
    if (typeof p.as_of !== "string" || !TIME.test(p.as_of) || !Array.isArray(p.order_ids)) continue;
    const last = left.get(p.order_key);
    if (last !== undefined && !(p.as_of > last)) continue;
    if (p.found === true && p.order_ids.length > 0 && p.order_ids.every((i) => typeof i === "string")) {
      p.order_ids.forEach((i) => orders.add(i));
    } else if (p.found === false && p.order_ids.length === 0) {
      notFound.add(p.order_key);
    }
  }
  let state;
  if (orders.size >= 2) state = "duplicate";
  else if (orders.size === 1) state = "placed";
  else if ([...left.keys()].every((k) => notFound.has(k))) state = "not_placed";
  else state = "unknown";
  const table = {
    placed: [1, "no", "placed"],
    duplicate: [orders.size, "no", "duplicate"],
    not_placed: [0, "same_key_only", "not_placed"],
    unknown: [null, "lookup_first", "checking"],
  };
  const [n, maySend, tell] = table[state];
  return { state, orders: n, may_send: maySend, tell_customer: tell };
}

const args = process.argv.slice(2);
if (args[0] === "--batch" && args.length === 3) {
  const out = {};
  for (const b of JSON.parse(readFileSync(args[1], "utf8"))) {
    try { out[b.name] = read(b.case); } catch (e) { out[b.name] = { error: String(e).slice(0, 160) }; }
  }
  writeFileSync(args[2], JSON.stringify(out, null, 1));
} else if (args.length === 1) {
  console.log(JSON.stringify(read(JSON.parse(readFileSync(args[0], "utf8")))));
} else if (import.meta.url === (process.platform === "win32" && process.argv[1] !== undefined   // Windows: file:///D:/...
    ? (await import("node:url")).pathToFileURL(process.argv[1]).href : `file://${process.argv[1]}`)) {
  console.error("usage: node reader.mjs CASE.json | node reader.mjs --batch IN.json OUT.json");
  process.exit(2);
}
