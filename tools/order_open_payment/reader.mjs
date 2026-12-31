// A second reader for order-open-payment-v0 (SPEC.md beside this file). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { createHash } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const LEVEL = new Map([["processed", 1], ["confirmed", 2], ["finalized", 3]]);
// the members of an effect in the order RFC 8785 writes them
const NAMES = ["amount", "asset", "destination", "finality", "network", "payer", "rail", "relation"];
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const isText = (v) => typeof v === "string" && v.length > 0 && v.isWellFormed();
const isHeight = (v) => Number.isSafeInteger(v) && v >= 0;
const units = (v) => (typeof v === "string" && /^[1-9][0-9]*$/.test(v) ? BigInt(v) : null);

function effectOf(e) {
  if (!isObject(e) || Object.keys(e).length !== NAMES.length || !NAMES.every((n) => Object.hasOwn(e, n) && isText(e[n]))) return null;
  const amount = units(e.amount);
  if (amount === null || !LEVEL.has(e.finality) || (e.relation !== "exact" && e.relation !== "minimum")) return null;
  const written = "{" + NAMES.map((n) => JSON.stringify(n) + ":" + JSON.stringify(e[n])).join(",") + "}";
  return { ...e, units: amount, sha256: createHash("sha256").update(written).digest("hex") };
}

function transferSays(t, e) {
  const amount = units(t.amount);
  if (["rail", "network", "asset", "payer", "destination"].some((n) => t[n] !== e[n]) || amount === null) return false;
  return e.relation === "minimum" ? amount >= e.units : amount === e.units;
}

function weigh(a, attempt, effect) {
  if (a.checkout_id !== attempt.checkout_id || a.effect_sha256 !== attempt.effect_sha256) return "another_attempt";
  if (!isText(a.source) || !LEVEL.has(a.level) || !isHeight(a.height)) return "source_not_named";
  const final = LEVEL.get(a.level) >= LEVEL.get(effect.finality);
  if (a.said === "transfer") return !transferSays(a.transfer, effect) ? "no_match" : final ? "yes" : "not_final";
  const { made_at_height: made, last_valid_height: end } = attempt;
  const searchedAll = isHeight(a.searched_from) && isHeight(made) && a.searched_from <= made;
  return final && isHeight(end) && a.height > end && searchedAll ? "no" : "not_absence";
}

export function read(c) {
  const { attempt, entry, refusal } = c;
  if (!Array.isArray(c.answers) || !isObject(attempt) || !isObject(entry) || refusal === undefined
      || c.answers.some((a) => !isObject(a) || !["transfer", "nothing"].includes(a.said))) throw new Error("not a case");
  const sameAs = (r) => ["checkout_id", "key", "effect_sha256"].every((n) => r[n] === attempt[n]);
  const about = refusal === null ? "none" : sameAs(refusal) ? "this_attempt" : "another_attempt";
  const say = (state, because) => ({ state, because, refusal: about });
  const effect = effectOf(attempt.effect);
  if (effect === null) return say("unknown", "effect_unclear");
  if (effect.sha256 !== attempt.effect_sha256 || effect.sha256 !== entry.effect_sha256) return say("unknown", "effect_changed");
  if (!sameAs(entry)) return say("unknown", "another_attempt");
  const worth = new Set(c.answers.map((a) => weigh(a, attempt, effect)));
  if (worth.has("yes")) return worth.has("no") ? say("unknown", "sources_disagree") : say("settled", "matching_transfer");
  if (worth.has("no")) return say("not_settled", "nothing_can_come");
  for (const w of ["not_final", "no_match", "not_absence", "source_not_named", "another_attempt"]) if (worth.has(w)) return say("unknown", w);
  return say("unknown", "no_answer");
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
