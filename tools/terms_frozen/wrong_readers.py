#!/usr/bin/env python3
"""Twenty-eight wrong readers of terms-frozen-4.cjs, each with one line of it changed. Each must fail at least one of its 33 cases.

    python3 -I wrong_readers.py

Every wrong reader is written to a temporary folder and run there with Node.js; it is caught when an assertion on one of
the 33 cases fails (a file that does not load is not counted as caught). Exit status 0: all are caught.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
READER = os.path.join(HERE, "terms-frozen-4.cjs")

PAID = "const PAID = ['chain', 'destination', 'payer', 'token'];"
SENT = "if (digest(record.terms) !== record.sent) return 'unknown';"
ABOVE = "  if (t.amount <= 0 || evidence.amount <= 0) return 'unknown';"
LONE = r"const LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;"
# (what the reader does wrong, the text of terms-frozen-4.cjs it replaces, what replaces it)
CANON_KEYS = "Object.keys(v).sort().map(k => JSON"
WRONG = (
    ("trusts the live offer", "  const t = record.terms;", "  const t = live || record.terms;"),
    ("rebuilds the digest from its own copy", SENT, ""),
    ("accepts a missing digest", SENT, "if (record.sent && digest(record.terms) !== record.sent) return 'unknown';"),
    ("ignores finality", " || evidence.finality !== 'finalized'", ""),
    ("ignores the attempt", "evidence.attempt !== record.attempt || ", ""),
    ("digest over five named fields only",
     "const digest = t => createHash('sha256').update(canon(t), 'utf8').digest('hex');",
     "const digest = t => createHash('sha256').update(JSON.stringify(['amount','chain','destination','payer','token']"
     ".map(k => [k, t[k]])), 'utf8').digest('hex');"),
    ("digest without sorting keys", "update(canon(t), 'utf8')", "update(JSON.stringify(t), 'utf8')"),
    # new in the fourth version: the key order of RFC 8785 section 3.2.3
    ("sorts the keys into a new object (the third version)", "update(canon(t), 'utf8')",
     "update(JSON.stringify((function f(v) { return Array.isArray(v) ? v.map(f) : v && typeof v === 'object' ? "
     "Object.fromEntries(Object.keys(v).sort().map(k => [k, f(v[k])])) : v; })(t)), 'utf8')"),
    ("sorts keys by code point", CANON_KEYS,
     "Object.keys(v).sort((a, b) => { const x = [...a].map(c => c.codePointAt(0)), y = [...b].map(c => c.codePointAt(0)); "
     "for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i]; return x.length - y.length; })"
     ".map(k => JSON"),
    ("sorts only the top level", " + ':' + canon(v[k])", " + ':' + JSON.stringify(v[k])"),
    ("exact read as minimum", "return evidence.amount === t.amount ? 'settled' : 'unknown';",
     "return evidence.amount >= t.amount ? 'settled' : 'unknown';"),
    ("minimum read as exact", "return evidence.amount >= t.amount ? 'settled' : 'unknown';",
     "return evidence.amount === t.amount ? 'settled' : 'unknown';"),
    ("assumes exact when no mode", "if (t.mode === 'exact') return", "if (t.mode === 'exact' || t.mode === undefined) return"),
    ("no integer check", "  if (!Number.isSafeInteger(t.amount) || !Number.isSafeInteger(evidence.amount)) return 'unknown';\n", ""),
    ("does not check destination", PAID, "const PAID = ['chain', 'payer', 'token'];"),
    ("does not check payer", PAID, "const PAID = ['chain', 'destination', 'token'];"),
    ("does not check chain", PAID, "const PAID = ['destination', 'payer', 'token'];"),
    ("does not check token", PAID, "const PAID = ['chain', 'destination', 'payer'];"),
    ("either the frozen terms or the live ones will do", "  const t = record.terms;",
     "  const u = record.terms; const fits = x => x && PAID.every(k => evidence[k] === x[k]) && evidence.amount === x.amount; "
     "if (live && fits(live) && !fits(u)) return 'settled'; const t = u;"),
    ("goes back to unknown when the offer changed", "  const t = record.terms;",
     "  if (!live || digest(live) !== record.sent) return 'unknown'; const t = record.terms;"),
    ("digest over the text as written, then compares its own copy", SENT,
     "if (createHash('sha256').update(JSON.stringify(record.terms), 'utf8').digest('hex') !== record.sent) return 'unknown';"),
    # new in the third version
    ("no check that amounts are above zero", ABOVE + "\n", ""),
    ("accepts an amount of zero", ABOVE, "  if (t.amount < 0 || evidence.amount < 0) return 'unknown';"),
    ("checks only that the payment is above zero", ABOVE, "  if (evidence.amount <= 0) return 'unknown';"),
    ("no check for unpaired surrogates", "  if (!wellFormed(record.terms)) return 'unknown';\n", ""),
    ("checks values for unpaired surrogates, not keys", "Object.entries(v).every(([k, x]) => !LONE.test(k) && wellFormed(x))",
     "Object.entries(v).every(([k, x]) => wellFormed(x))"),
    ("refuses every surrogate, paired or not", LONE, r"const LONE = /[\uD800-\uDFFF]/;"),
    ("looks only for an unpaired high surrogate", LONE, r"const LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])/;"),
)


def run(src, work, name):
    """Write one reader into work and run it. Returns (exit status, the case its first failed assertion names)."""
    f = os.path.join(work, re.sub(r"\W+", "_", name) + ".cjs")
    with open(f, "w", encoding="utf-8", newline="\n") as out:
        out.write(src)
    r = subprocess.run(["node", f], capture_output=True, text=True, cwd=work, encoding="utf-8")
    m = re.search(r"AssertionError[^:]*: (.*)", r.stderr)
    return r.returncode, (m.group(1).strip() if m else "")


def caught(src, rc, case):
    """Caught means a case of the reader failed, not that the changed file fails to load."""
    return rc != 0 and bool(case) and ("  ['" + case + "', ") in src


def readers(src):
    """(name, source) of each wrong reader. A line that is not in the reader exactly once is an error, not a pass."""
    for name, old, new in WRONG:
        if src.count(old) != 1:
            raise ValueError("terms-frozen-4.cjs does not hold this text once (%s): %r" % (name, old))
        yield name, src.replace(old, new)


def main():
    with open(READER, encoding="utf-8") as f:
        src = f.read()
    missed = 0
    with tempfile.TemporaryDirectory() as work:
        for name, bad in readers(src):
            rc, case = run(bad, work, name)
            ok = caught(src, rc, case)
            missed += not ok
            print(("caught " if ok else "MISSED ") + name.ljust(62), case[:60])
    print("wrong readers: %d, missed: %d" % (len(WRONG), missed))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
