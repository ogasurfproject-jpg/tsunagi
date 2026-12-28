// A second reader for order-second-ticket-v0 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createPublicKey, verify } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const PREFIX = "order-second-ticket-v0 ";
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const isText = (v) => typeof v === "string";
const isWhole = (v, least = 0) => Number.isSafeInteger(v) && v >= least;

// milliseconds since 1970, or null when v is not a time of SPEC.md's form
function clock(v) {
  if (!isText(v) || !/^[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$/.test(v) || v.length !== 20) return null;
  const ms = Date.parse(v);
  return Number.isNaN(ms) || new Date(ms).toISOString() !== v.slice(0, 19) + ".000Z" ? null : ms;   // 30 February, 24:00:00
}

// canonical JSON, written member by member: a new object with sorted keys would put names like "10" first
function canon(v) {
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  if (isObject(v)) return "{" + Object.keys(v).sort().map((k) => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  return JSON.stringify(v);
}

// the payload, when the customer signed it as `type`; otherwise null
function bySigner(item, signer, type) {
  if (!isObject(item) || !isObject(item.payload) || !isObject(signer)) return null;
  const p = item.payload, hex = signer.ed25519_public_hex;
  if (p.type !== type || !isText(p.kid) || p.kid !== signer.kid) return null;
  if (!isText(item.sig_hex) || !/^[0-9a-f]{128}$/.test(item.sig_hex) || item.sig_hex.length !== 128) return null;
  if (!isText(hex) || !/^[0-9a-f]{64}$/.test(hex) || hex.length !== 64) return null;
  try {
    const key = createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: Buffer.from(hex, "hex").toString("base64url") }, format: "jwk" });
    return verify(null, Buffer.from(PREFIX + type + "\n" + canon(p), "utf8"), key, Buffer.from(item.sig_hex, "hex")) ? p : null;
  } catch { return null; }   // a key that is no key signs nothing
}

export function read(c) {
  const tickets = c.tickets, money = c.payments;
  if (!Array.isArray(tickets) || tickets.length === 0 || !tickets.every((t) => isObject(t) && isWhole(t.amount))) throw new Error("not a case");
  if (!Array.isArray(c.approvals) || !isObject(money) || !Array.isArray(money.charges) || !money.charges.every((x) => isWhole(x.amount)))
    throw new Error("not a case");
  const last = tickets[tickets.length - 1], earlier = tickets.slice(0, -1);

  const byName = new Map();
  for (const item of c.approvals) {
    const p = bySigner(item, c.customer_key, "approval");
    if (!p || !isText(p.approval_id) || !isText(p.items_digest) || !isWhole(p.orders, 1) || !isWhole(p.limit)) continue;
    if (!byName.has(p.approval_id)) byName.set(p.approval_id, new Map());
    byName.get(p.approval_id).set(canon(p), p);
  }
  const good = [...byName.values()].filter((m) => m.size === 1).map((m) => [...m.values()][0]);
  const obstacle = (p) => {
    if (p.items_digest !== last.items_digest) return "other_items";
    const spent = earlier.filter((t) => t.approval_id === p.approval_id).map((t) => t.amount);
    if (spent.length >= p.orders) return "approval_used";
    return spent.reduce((a, b) => a + b, last.amount) > p.limit ? "over_limit" : null;
  };
  const listIsWhole = () => {
    const p = bySigner(c.approval_list, c.customer_key, "approval_list");
    if (!p) return false;
    const to = clock(p.as_of), at = clock(last.accepted_at);
    return to !== null && at !== null && to >= at && p.count === good.length;
  };

  const answer = (batch, because) => {
    if (batch === "hold") return { batch, because, orders: null, give_back: null };
    const made = batch === "make" ? tickets : earlier;
    let give_back = null;
    if (money.whole === true && money.charges.every((x) => x.state === "captured" || x.state === "reversed")) {
      const taken = money.charges.filter((x) => x.state === "captured").reduce((a, x) => a + x.amount, 0);
      give_back = Math.max(0, taken - made.reduce((a, t) => a + t.amount, 0));
    }
    return { batch, because, orders: made.length, give_back };
  };

  const twin = isText(last.request_key) ? earlier.find((t) => t.request_key === last.request_key) : undefined;
  if (twin) {
    const same = isText(last.items_digest) && twin.items_digest === last.items_digest && twin.amount === last.amount
      && (last.approval_id === null || (isText(last.approval_id) && twin.approval_id === last.approval_id));
    return same ? answer("stop", "same_request") : answer("hold", "key_reused");
  }
  const named = isText(last.approval_id) ? good.find((p) => p.approval_id === last.approval_id) : undefined;
  if (named) {
    const why = obstacle(named);
    if (why === null) return answer("make", "approved");
    return answer(why === "other_items" ? "hold" : "stop", why);
  }
  if (!listIsWhole()) return answer("hold", "not_known");
  return good.some((p) => obstacle(p) === null) ? answer("hold", "which_approval") : answer("stop", "no_approval");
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
