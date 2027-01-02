#!/usr/bin/env python3
"""Self-test for canon-key-order-v0. Run from the repository root (needs node):

    python3 -I tools/canon_key_order/selftest.py

Checks that the corpus file is what build_corpus.py writes; that this project's two writers, writer.py and writer.mjs, answer
every case with the expected bytes through the batch form the board uses; that a second pass changes nothing; that both
refuse the same inputs outside what the corpus uses; and that each plausible wrong writer below fails at least one case.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "canon-key-order-v0.json")
FAILS = []
COUNT = [0]


def check(what, cond):
    COUNT[0] += 1
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def batch(cmd, cases):
    with tempfile.TemporaryDirectory() as t:
        i, o = os.path.join(t, "in.json"), os.path.join(t, "out.json")
        json.dump(cases, open(i, "w", encoding="utf-8", newline="\n"))
        subprocess.run(cmd + [i, o], check=True, cwd=HERE)
        return json.load(open(o, encoding="utf-8"))


build = load("build_corpus")
writer = load("writer")
check("the corpus file is what build_corpus.py writes from the two writers",
      subprocess.run([sys.executable, "-I", os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True).returncode == 0)
C = json.load(open(CORPUS, encoding="utf-8"))
cases = [{"name": c["name"], "input": c["input"]} for c in C["cases"]]
want = {c["name"]: c["expect"]["canonical_hex"] for c in C["cases"]}
check("18 cases, each with an input text and expected bytes, and no expected value in what the board hands out",
      len(want) == len(C["cases"]) == 18 and all(set(c) == {"name", "input"} for c in cases))
PY = [sys.executable, "-I", "writer.py", "--batch"]
JS = ["node", "writer.mjs", "--batch"]
for label, cmd in (("writer.py", PY), ("writer.mjs", JS)):
    got = batch(cmd, cases)
    check("%s answers every case with the expected bytes, through the board's batch form" % label,
          {k: v.get("canonical_hex") for k, v in got.items()} == want)
again = [{"name": n, "input": bytes.fromhex(h).decode("utf-8")} for n, h in want.items()]
for label, cmd in (("writer.py", PY), ("writer.mjs", JS)):
    got = batch(cmd, again)
    check("%s: a second pass over its own output changes nothing" % label, {k: v.get("canonical_hex") for k, v in got.items()} == want)
odd = [{"name": "lone-surrogate", "input": '{"\\ud800":1}'}, {"name": "fraction", "input": '{"a":1.5}'},
       {"name": "2-53", "input": '{"a":9007199254740992}'}, {"name": "below-2-53", "input": '{"a":-9007199254740991}'}]
gp, gj = batch(PY, odd), batch(JS, odd)
check("both writers refuse a lone surrogate, a fraction and 2^53, and write -(2^53 - 1)",
      all(gp[n].get("rejected") is True and gj[n].get("rejected") is True for n in ("lone-surrogate", "fraction", "2-53"))
      and gp["below-2-53"] == gj["below-2-53"] == {"canonical_hex": b'{"a":-9007199254740991}'.hex()})

# Plausible wrong writers. Each must fail at least one case; the table says how many.
WRONG_JS = r"""
const fs = require('fs');
const sortInto = (v) => Array.isArray(v) ? v.map(sortInto) : (v && typeof v === 'object')
  ? Object.keys(v).sort().reduce((o, k) => { o[k] = sortInto(v[k]); return o; }, {}) : v;
const cases = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const out = {};
for (const c of cases) out[c.name] = { canonical_hex: Buffer.from(JSON.stringify(sortInto(JSON.parse(c.input))), 'utf8').toString('hex') };
fs.writeFileSync(process.argv[2], JSON.stringify(out));
"""


def py_wrong(how):
    def top_only(v):
        return {k: v[k] for k in sorted(v, key=writer.utf16_key)} if isinstance(v, dict) else v

    out = {}
    for c in cases:
        v = json.loads(c["input"])
        if how == "sort_keys":
            t = json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        elif how == "top_only":
            t = json.dumps(top_only(v), separators=(",", ":"), ensure_ascii=False)
        else:
            t = json.dumps(v, separators=(",", ":"), ensure_ascii=False)
        out[c["name"]] = t.encode("utf-8").hex()
    return out


with tempfile.TemporaryDirectory() as t:
    i, o = os.path.join(t, "in.json"), os.path.join(t, "out.json")
    json.dump(cases, open(i, "w", encoding="utf-8", newline="\n"))
    subprocess.run(["node", "-e", WRONG_JS, i, o], check=True)
    js_wrong = {k: v["canonical_hex"] for k, v in json.load(open(o, encoding="utf-8")).items()}
WRONG = (("JavaScript: names sorted into a new object, then JSON.stringify", js_wrong),
         ("Python json.dumps(sort_keys=True): code point order", py_wrong("sort_keys")),
         ("only the top level sorted", py_wrong("top_only")),
         ("names left in the order they came", py_wrong("as_given")))
for label, got in WRONG:
    missed = sorted(n for n in want if got.get(n) != want[n])
    print("     %-64s fails %2d of %d: %s" % (label, len(missed), len(want), ", ".join(missed)))
    check("caught: %s" % label, len(missed) > 0)
# Where the JavaScript mistake still gives the right order: no name is an array index, or the one index already sorts first
# ("4294967294" before "4294967295", "4294967296" and "a"). The RFC's own sample is not among them: "1" is an index.
check("the JavaScript mistake is right on exactly the 7 cases where no name is an array index or the only index sorts first",
      sorted(n for n in want if js_wrong.get(n) == want[n]) == sorted(
          ["rfc8785-3.2.3-plain-english", "index-boundary-2-32", "above-ffff-beside-e000", "above-ffff-several",
           "above-ffff-nested-in-array", "empty-name-nested", "past-the-last-index"]))
check("code point order is wrong on exactly the cases with a name above U+FFFF and one from U+E000 to U+FFFF",
      sorted(n for n in want if py_wrong("sort_keys")[n] != want[n]) == sorted(
          ["above-ffff-beside-e000", "above-ffff-nested-in-array", "above-ffff-several", "rfc8785-3.2.3-sample"]))

print("")
if FAILS:
    print("CANON_KEY_ORDER_SELFTEST FAIL %d of %d" % (len(FAILS), COUNT[0]))
    sys.exit(1)
print("CANON_KEY_ORDER_SELFTEST ok (%d checks)" % COUNT[0])
