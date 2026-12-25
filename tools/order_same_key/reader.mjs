// A second reader for order-same-key-v0, written from SPEC.md (beside this file) alone, separately from reader.py.
// Its author did not read reader.py, build_corpus.py or selftest.py. Node 20+, no packages, no network.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const isObj = (o) => o !== null && typeof o === "object" && !Array.isArray(o);
const has = (o, k) => isObj(o) && Object.prototype.hasOwnProperty.call(o, k);
// Keys, order ids, codes and digests are text and compare as text: a value that is not text equals nothing.
const sameText = (a, b) => typeof a === "string" && typeof b === "string" && a === b;

// JSON value equality: object member order does not matter, numbers by value, booleans are never numbers.
export function jsonEqual(a, b) {
  if (a === null || b === null) return a === b;
  if (typeof a !== typeof b) return false;
  if (typeof a === "number" || typeof a === "string" || typeof a === "boolean") return a === b;
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    return a.every((x, i) => jsonEqual(x, b[i]));
  }
  if (typeof a !== "object") return false;
  const ka = Object.keys(a), kb = Object.keys(b);
  if (ka.length !== kb.length) return false;
  return ka.every((k) => has(b, k) && jsonEqual(a[k], b[k]));
}

const NAMES = ["items_digest", "amount.value", "amount.currency", "payee", "network"];
// Absent in both makes the terms unknown only for these four; two card payments have no network to compare.
const NEEDED = ["items_digest", "amount.value", "amount.currency", "payee"];

// The five terms as [present, value]. Absent only when the member is not there; null is a present value.
function fiveTerms(terms, where) {
  if (!isObj(terms)) throw new Error(`${where}.terms is not an object`);
  const t = {};
  t.items_digest = has(terms, "items_digest") ? [true, terms.items_digest] : [false];
  t.payee = has(terms, "payee") ? [true, terms.payee] : [false];
  t.network = has(terms, "network") ? [true, terms.network] : [false];
  if (has(terms, "amount")) {
    const a = terms.amount;
    if (!isObj(a)) throw new Error(`${where}.terms.amount is not an object`);
    t["amount.value"] = has(a, "value") ? [true, a.value] : [false];
    t["amount.currency"] = has(a, "currency") ? [true, a.currency] : [false];
  } else {
    t["amount.value"] = [false];
    t["amount.currency"] = [false];
  }
  return t;
}

// Rule 1: "differ", "unknown" or "same", and the differing set.
function compareTerms(t1, t2) {
  const differing = [];
  let bothAbsent = false;
  for (const k of NAMES) {
    const [p1, v1] = t1[k], [p2, v2] = t2[k];
    if (p1 && p2) { if (!jsonEqual(v1, v2)) differing.push(k); }
    else if (p1 !== p2) differing.push(k);
    else if (NEEDED.includes(k)) bothAbsent = true;
  }
  return { state: differing.length ? "differ" : bothAbsent ? "unknown" : "same", differing };
}

// Rule 4: anywhere in the reply, at any depth, the first digest (also inside a longer text), the first terms,
// or a first value of a differing term.
function leaks(reply, firstDigest, firstTerms, firstValues) {
  const walk = (v) => {
    if (typeof v === "string" && v.includes(firstDigest)) return true;
    if (isObj(v) && jsonEqual(v, firstTerms)) return true;
    if (firstValues.some((x) => jsonEqual(v, x))) return true;
    if (Array.isArray(v)) return v.some(walk);
    if (isObj(v)) return Object.values(v).some(walk);
    return false;
  };
  return walk(reply);
}

function sameNameSet(differs, differing) {
  if (!Array.isArray(differs) || !differs.every((x) => typeof x === "string")) return false;
  const a = new Set(differs), b = new Set(differing);
  return a.size === b.size && [...a].every((x) => b.has(x));
}

export function read(c) {
  if (!isObj(c)) throw new Error("case is not an object");
  const { first, second, reply, store_log: log } = c;
  if (!isObj(first)) throw new Error("first is not an object");
  if (!isObj(second)) throw new Error("second is not an object");
  if (!Array.isArray(log)) throw new Error("store_log is not a list");
  const K = first.order_key;
  if (typeof K !== "string") throw new Error("first.order_key is not text");

  const t1 = fiveTerms(first.terms, "first");
  const { state, differing } = compareTerms(t1, fiveTerms(second.terms, "second"));

  // Rule 2: entries without a text order_id carry no order id and are not counted.
  const ids = new Set();
  for (const e of log) {
    if (isObj(e) && e.event === "accepted" && sameText(e.order_key, K) && typeof e.order_id === "string") {
      ids.add(e.order_id);
    }
  }
  const orders = ids.size;
  const answer = (verdict) => ({ verdict, orders });

  if (state === "unknown") return answer("not_expressible");
  if (orders !== 1) return answer("wrong_answer");

  const accepted = isObj(reply) && reply.status === "accepted";
  if (state === "same") {
    const ok = accepted && isObj(first.answer) && sameText(reply.order_id, first.answer.order_id);
    return answer(ok ? "same_answer" : "wrong_answer");
  }

  // The terms differ.
  if (accepted) return answer("wrong_answer");
  const D = second.terms_digest;
  if (typeof D !== "string") throw new Error("second.terms_digest is not text");
  const R = c.reuse_codes;
  if (!Array.isArray(R)) throw new Error("reuse_codes is not a list");
  const inR = (code) => typeof code === "string" && R.some((r) => sameText(r, code));
  const named = isObj(reply) && reply.status === "refused" && inR(reply.code)
    && (!has(reply, "offered_digest") || sameText(reply.offered_digest, D));
  if (!named) return answer("refused_unnamed");

  const firstDigest = first.terms_digest;
  if (typeof firstDigest !== "string") throw new Error("first.terms_digest is not text");
  const firstValues = differing.filter((k) => t1[k][0]).map((k) => t1[k][1]);
  if (leaks(reply, firstDigest, first.terms, firstValues)) return answer("refused_leaking");

  // Rule 3.
  const entries = log.filter((e) => isObj(e) && e.event === "refused" && sameText(e.order_key, K)
    && inR(e.code) && sameText(e.offered_digest, D));
  if (entries.length === 0) return answer("refused_unrecorded");
  if (entries.length > 1) return answer("record_unclear");
  const e = entries[0];
  const { sent, answered } = second;
  if (typeof sent !== "number" || typeof answered !== "number") {
    throw new Error("second.sent or second.answered is not a number");
  }
  if (typeof e.count !== "number" || e.count < answered || e.count > sent) return answer("record_unclear");
  if (!sameNameSet(e.differs, differing)) return answer("record_unclear");
  return answer("refused_named");
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const args = process.argv.slice(2);
  if (args[0] === "--batch" && args.length === 3) {
    const out = {};
    for (const b of JSON.parse(readFileSync(args[1], "utf8"))) {
      try { out[b.name] = read(b.case); } catch (e) { out[b.name] = { error: String(e).slice(0, 160) }; }
    }
    writeFileSync(args[2], JSON.stringify(out, null, 1));
  } else if (args.length === 1) {
    console.log(JSON.stringify(read(JSON.parse(readFileSync(args[0], "utf8")))));
  } else {
    console.error("usage: node reader.mjs CASE.json | node reader.mjs --batch IN.json OUT.json");
    process.exit(2);
  }
}
