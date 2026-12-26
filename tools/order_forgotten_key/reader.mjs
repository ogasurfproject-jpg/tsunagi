// A second reader for order-forgotten-key-v0 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createPublicKey, verify } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const PREFIX = "order-forgotten-key-v0 ";
const LONGEST = 100 * 366 * 86400;
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const isText = (v) => typeof v === "string";

// seconds since 1970, or null when v is not a time of SPEC.md's form
function seconds(v) {
  if (!isText(v) || !/^[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$/.test(v) || v.length !== 20) return null;
  const ms = Date.parse(v);
  if (Number.isNaN(ms) || new Date(ms).toISOString() !== v.slice(0, 19) + ".000Z") return null;   // 30 February, 24:00:00
  return ms / 1000;
}

function canon(v) {
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  if (isObject(v)) return "{" + Object.keys(v).sort().map((k) => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  return JSON.stringify(v);
}

// the payload the store signed as `kind`, or null
function fromStore(item, store, kind) {
  if (!isObject(item) || !isObject(item.payload) || !isObject(store)) return null;
  const p = item.payload;
  if (p.type !== kind || !isText(p.kid) || p.kid !== store.kid) return null;
  if (!isText(item.sig_hex) || !/^[0-9a-f]{128}$/.test(item.sig_hex) || item.sig_hex.length !== 128) return null;
  if (!isText(store.ed25519_public_hex) || !/^[0-9a-f]{64}$/.test(store.ed25519_public_hex)) return null;
  try {
    const x = Buffer.from(store.ed25519_public_hex, "hex").toString("base64url");
    const key = createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x }, format: "jwk" });
    return verify(null, Buffer.from(PREFIX + kind + "\n" + canon(p), "utf8"), key, Buffer.from(item.sig_hex, "hex")) ? p : null;
  } catch {
    return null;
  }
}

export function read(c) {
  const { approval, store_key: store, attempts, receipts, lookups } = c;
  if (!isObject(approval) || !isObject(store) || ![attempts, receipts, lookups].every(Array.isArray)) throw new Error("not a case");
  const used = new Set(), went = new Map();   // went: order key -> every time an attempt with it left the agent
  for (const a of attempts) {
    if (!isObject(a) || !isText(a.order_key)) throw new Error("an attempt has no order key");
    used.add(a.order_key);
    if (a.transport !== "sent" && a.transport !== "timeout") continue;
    const at = seconds(a.sent_at);
    if (at === null) throw new Error("an attempt that left the agent has no time");
    went.set(a.order_key, [...(went.get(a.order_key) || []), at]);
  }
  const orders = new Set(), covered = new Set();
  for (const item of receipts) {
    const p = fromStore(item, store, "receipt");
    if (p && used.has(p.order_key) && isText(p.checkout_id) && p.checkout_id === approval.checkout_id &&
        isText(p.items_digest) && p.items_digest === approval.items_digest && isText(p.order_id)) orders.add(p.order_id);
  }
  for (const item of lookups) {
    const p = fromStore(item, store, "lookup");
    if (!p || !isText(p.value) || !Array.isArray(p.order_ids)) continue;
    const byKey = p.by === "order_key" && used.has(p.value);
    const byCheckout = p.by === "checkout_id" && p.value === approval.checkout_id;
    if (!byKey && !byCheckout) continue;
    if (p.found === true && p.order_ids.length && p.order_ids.every(isText)) for (const id of p.order_ids) orders.add(id);
    if (p.found !== false || p.order_ids.length) continue;
    const from = seconds(p.kept_from), asOf = seconds(p.as_of);
    if (from === null || asOf === null) continue;
    for (const [key, times] of went) {
      if ((byCheckout || key === p.value) && times.every((t) => from <= t && t < asOf)) covered.add(key);
    }
  }
  if (orders.size > 1) return { state: "duplicate", orders: orders.size, resend: "no" };
  if (orders.size === 1) return { state: "placed", orders: 1, resend: "no" };
  if ([...went.keys()].every((k) => covered.has(k))) return { state: "not_placed", orders: 0, resend: "same_key" };
  const now = seconds(c.now), n = c.key_kept_seconds;
  const said = typeof n === "number" && Number.isInteger(n) && n > 0 && n <= LONGEST && now !== null;
  const safe = said && went.size === 1 && [...went.values()][0].every((t) => now - t < n);
  return { state: "unknown", orders: null, resend: safe ? "same_key" : "wait" };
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
