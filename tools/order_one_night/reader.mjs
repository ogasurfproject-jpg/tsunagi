// A second reader for order-one-night-v0 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createPublicKey, verify } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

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

// what the owner signed before the doors opened: {customers, limit}, or null
function ownersRule(item, owner, opens) {
  if (!isObject(item) || !isObject(item.payload) || !isObject(owner)) return null;
  const p = item.payload, hex = owner.ed25519_public_hex, since = clock(p.since);
  if (p.type !== "house_rule" || !isText(p.kid) || p.kid !== owner.kid || since === null || since > opens) return null;
  if (!isWhole(p.customers, 1) || !(p.limit === null || isWhole(p.limit))) return null;
  if (!isText(item.sig_hex) || !/^[0-9a-f]{128}$/.test(item.sig_hex) || item.sig_hex.length !== 128) return null;
  if (!isText(hex) || !/^[0-9a-f]{64}$/.test(hex) || hex.length !== 64) return null;
  try {
    const key = createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: Buffer.from(hex, "hex").toString("base64url") }, format: "jwk" });
    return verify(null, Buffer.from("order-one-night-v0 house_rule\n" + canon(p), "utf8"), key, Buffer.from(item.sig_hex, "hex")) ? p : null;
  } catch { return null; }   // a key that is no key signs nothing
}

const has = (o, ...names) => isObject(o) && names.every((n) => Object.hasOwn(o, n));
const isTicket = (t) => has(t, "ticket", "customer", "taken_by", "baked_by");
const isEntry = (e) => has(e, "entry", "ticket", "at", "why", "amount") && isWhole(e.amount);

export function read(c) {
  if (!has(c, "night", "tickets", "book") || !has(c.night, "opens_at", "closes_at") || !has(c.book, "whole", "entries")) throw new Error("not a case");
  if (!Array.isArray(c.tickets) || !c.tickets.every(isTicket)) throw new Error("not a case");
  if (!Array.isArray(c.book.entries) || !c.book.entries.every(isEntry)) throw new Error("not a case");
  const opens = clock(c.night.opens_at), closes = clock(c.night.closes_at), entries = c.book.entries;
  if (opens === null || closes === null || opens >= closes) throw new Error("not a night");

  // the book, line by line: what is certain, and what may have been
  const lines = [...new Map(entries.map((e) => [canon(e), e])).values()];
  const uses = new Map();
  for (const e of lines) uses.set(e.entry, (uses.get(e.entry) ?? 0) + 1);
  const rows = [];
  for (const e of lines) {
    const at = clock(e.at);
    if (at !== null && (at < opens || at >= closes)) continue;
    const doubtful = at === null || !isText(e.entry) || uses.get(e.entry) > 1;
    const found = isText(e.ticket) ? c.tickets.filter((t) => t.ticket === e.ticket) : [];
    const ticket = found.length === 1 ? found[0] : null;
    const who = ticket === null ? "?entry " + canon(e) : isText(ticket.customer) ? "=" + ticket.customer : "?ticket " + ticket.ticket;
    rows.push({ e, doubtful, ticket, who, complaint: e.why === "complaint" && !doubtful, maybe: e.why !== "treat" });
  }
  const complaints = rows.filter((r) => r.complaint);
  const names = new Set(complaints.map((r) => r.who).filter((w) => w[0] === "="));
  const customers = names.size > 0 ? names.size : complaints.length > 0 ? 1 : 0;

  const rule = ownersRule(c.rule, c.owner_key, opens);
  if (rule === null) return { tell: "not_known", because: "no_rule", each: "not_known", customers, shared: null };

  const above = (doubtful) => rule.limit !== null && rows.some((r) => r.doubtful === doubtful && r.e.amount > rule.limit);
  const each = above(false) ? "not_allowed" : above(true) ? "not_known" : "allowed";
  const many = customers >= rule.customers;
  const most = c.book.whole === true ? new Set(rows.filter((r) => r.maybe).map((r) => r.who)).size : Infinity;

  let shared = null;
  if (many && complaints.every((r) => r.ticket !== null)) {
    const own = new Set(complaints.map((r) => r.ticket)), rest = c.tickets.filter((t) => !own.has(t));
    const same = ["taken_by", "baked_by"].filter((m) => {
      const values = new Set([...own].map((t) => t[m])), name = [...values][0];
      return values.size === 1 && isText(name) && rest.some((t) => isText(t[m]) && t[m] !== name);
    });
    shared = same.length === 2 ? "both" : same[0] ?? null;
  }
  const answer = (tell, because) => ({ tell, because, each, customers, shared });
  if (each === "not_allowed") return answer("yes", "over_limit");
  if (many) return answer("yes", "many_customers");
  return each === "not_known" || most >= rule.customers ? answer("not_known", "not_written_down") : answer("no", "few_customers");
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
