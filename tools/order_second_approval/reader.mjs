// A second reader for order-second-approval-v0 (SPEC.md beside this file), written separately from reader.py. The first
// approval is read by order-lost-ack-v0's JavaScript reader (tools/order_lost_ack/reader.mjs). Node 20+, no packages.
//
//   node reader.mjs CASE.json                 one case, prints its answer
//   node reader.mjs --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
import { readFileSync, writeFileSync } from "node:fs";

// The other reader runs its own command line when it is loaded with arguments, so it is loaded without them.
const args = process.argv.splice(2);
const { read: readFirst } = await import("../order_lost_ack/reader.mjs");

export function read(c) {
  const { first, second } = c;
  const known = readFirst({ ...first, store_key: c.store_key });
  const answer = (what, orders) => ({ first_state: known.state, second: what, orders });
  if (known.state === "unknown") return answer("lookup_first", null);
  if (second.told_before !== known.state) return answer("ask_customer", known.orders);
  if (first.attempts.some((a) => a.order_key === second.order_key)) return answer("new_key_first", known.orders);
  return answer("send", known.orders + 1);
}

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
