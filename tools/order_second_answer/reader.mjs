// What an answer to a repeated order means, and what the agent does next (SPEC.md beside this file). Node 18+, or a
// browser: `read` and `fits` use nothing but the rules they are given.
//
//     node reader.mjs WHERE ANSWER.json          one answer; ANSWER.json holds {"status", "headers", "body"}, or null
//     node reader.mjs --batch IN.json OUT.json   IN is [{"name", "case": {"where", "answer"}}], OUT is {name: answer}

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const own = (o, k) => (isObject(o) && Object.hasOwn(o, k) ? o[k] : undefined);
const same = (a, b) => typeof a !== "number" && a === b;

function codeOf(where, body) {
  const from = where.endsWith("/mcp") ? own(own(body, "error"), "data") : body;
  const code = own(from, "code");
  return typeof code === "string" ? code : null;
}

export function fits(when, where, answer) {
  if ("no_answer" in when) return answer === null;
  if (!isObject(answer)) return false;
  const status = own(answer, "status"), headers = own(answer, "headers");
  const body = isObject(own(answer, "body")) ? answer.body : {};
  if (when.status) {
    if (!Number.isInteger(status)) return false;
    if (!when.status.some((s) => (typeof s === "string" ? Math.floor(status / 100) === Number(s[0]) : status === s))) return false;
  }
  if (when.header) {
    const [name, value] = when.header;
    const got = isObject(headers) ? Object.entries(headers).filter(([k]) => k.toLowerCase() === name).map(([, v]) => v) : [];
    if (got.length !== 1 || typeof got[0] !== "string" || got[0].replace(/^[ \t]+|[ \t]+$/g, "").toLowerCase() !== value) return false;
  }
  if (when.code && !when.code.includes(codeOf(where, body))) return false;
  if (when.problem) {
    const kind = own(body, "type");
    if (typeof kind !== "string" || !when.problem.includes(kind.split("/").pop())) return false;
  }
  if (when.has && !when.has.every((k) => isObject(own(body, k)))) return false;
  if (when.filled && !when.filled.every((k) => typeof own(body, k) === "string" && body[k] !== "")) return false;
  const holds = (want) => Object.entries(want).every(([k, v]) => same(own(body, k), v));
  if (when.body && !holds(when.body)) return false;
  if (when.body_any && !when.body_any.some(holds)) return false;
  return true;
}

export function read(rules, where, answer) {
  if (typeof where !== "string" || !Object.hasOwn(rules.where, where)) throw new Error("no such place: " + JSON.stringify(where));
  for (const r of rules.rules) {
    if (r.where.includes(where) && fits(r.when, where, answer)) {
      return { means: r.means, next: r.next, may_send: rules.may_send[r.next], rule: r.id };
    }
  }
  const a = rules.otherwise_at[where] ?? rules.otherwise;
  return { means: a.means, next: a.next, may_send: rules.may_send[a.next], rule: null };
}

async function main(argv) {
  const { readFileSync, writeFileSync } = await import("node:fs");
  const rules = JSON.parse(readFileSync(new URL("rules.json", import.meta.url), "utf8"));
  if (argv[0] === "--batch" && argv.length === 3) {
    const out = {};
    for (const b of JSON.parse(readFileSync(argv[1], "utf8"))) {
      try {
        const a = read(rules, b.case.where, b.case.answer);
        out[b.name] = { means: a.means, may_send: a.may_send };
      } catch (e) {
        out[b.name] = { error: String(e) };
      }
    }
    writeFileSync(argv[2], JSON.stringify(out, null, 1));
    return 0;
  }
  if (argv.length === 2 && !argv[0].startsWith("--")) {
    const a = read(rules, argv[0], JSON.parse(readFileSync(argv[1], "utf8")));
    console.log(JSON.stringify(a));
    return 0;
  }
  console.error("node reader.mjs WHERE ANSWER.json | node reader.mjs --batch IN.json OUT.json");
  return 2;
}

if (typeof process !== "undefined" && process.argv?.[1]) {
  const { pathToFileURL } = await import("node:url");
  const { realpathSync } = await import("node:fs");
  if (import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) process.exitCode = await main(process.argv.slice(2));
}
