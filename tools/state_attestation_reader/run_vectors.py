#!/usr/bin/env python3
"""state_reader.py on the thirty vectors of insumerapi/insumer-examples (vectors/).
usage: python3 run_vectors.py FOLDER [--now 2026-12-31T00:00:00Z] [--say]"""
import hashlib
import json
import os
import sys
import state_reader as r

folder = sys.argv[1]
now = r.seconds(sys.argv[sys.argv.index("--now") + 1]) if "--now" in sys.argv else __import__("time").time()
say = "--say" in sys.argv
files = {}
for line in open(os.path.join(folder, "SHA256SUMS"), encoding="utf-8"):
    want, name = line.split()
    raw = open(os.path.join(folder, name), "rb").read()
    if hashlib.sha256(raw).hexdigest() != want:
        sys.exit("%s is not the file of SHA256SUMS" % name)
    files[name] = raw
jwks = r.parse(files["jwks-2026-09-18.json"])
vectors = [n for n in sorted(files) if n[:2].isdigit()]
same = differ = more = forms = 0
for name in vectors:
    v = r.parse(files[name])
    got = r.read(v["response"], jwks, now, (v.get("options") or {}).get("pqRequiredFrom"))
    want = dict(v["expected"]["checks"])
    diff = ["%s: expected %s, we say %s (%s)" % (k, w, got[k][0], got[k][1]) for k, w in want.items() if got[k][0] != w]
    status = got["pq"][1].split(":")[0]
    if status != v["expected"]["pq"]["status"]:
        diff.append("pq is %s, expected %s" % (status, v["expected"]["pq"]["status"]))
    body = v["response"]["data"].get("attestation")
    if "attestation" in v["expected"]:
        e = v["expected"]["attestation"]
        if body["pass"] != e["pass"] or [x["met"] for x in body["results"]] != [x["met"] for x in e["results"]]:
            diff.append("pass or met differ from the expected values")
    if "trust" in v["expected"]:
        t = v["response"]["data"]["trust"]
        diff += ["summary.%s" % k for k, w in v["expected"]["trust"]["summary"].items() if t["summary"][k] != w]
        marked = [(n, c["label"], c["requires"]) for n, d in t["dimensions"].items() for c in d["checks"] if c.get("evaluated") is False]
        if marked != [(x["dimension"], x["label"], x["requires"]) for x in v["expected"]["trust"]["notEvaluated"]]:
            diff.append("other checks are marked not evaluated")
    data = v["response"]["data"]
    if "trust" in data:
        rows = [c for d in data["trust"]["dimensions"].values() for c in d["checks"]]
    else:
        rows = body["results"] if body else r.token(data["jwt"], "ES256")[1]["results"]
    if len(v["recompute"]) != len(rows):
        diff.append("recompute has %d rows for %d conditions" % (len(v["recompute"]), len(rows)))
    for i, (q, row) in enumerate(zip(v["recompute"], rows)):
        text = r.write(row["evaluatedCondition"], True)
        ok = "0x" + hashlib.sha256(text.encode()).hexdigest() == row["conditionHash"]
        if [text, row["conditionHash"], ok] != [q["canonicalEvaluatedCondition"], q["conditionHash"], q["reproduces"]]:
            diff.append("recompute[%d] is another" % i)
        forms += 1
    extra = {k: x for k, x in got.items() if k not in want}
    print("%-5s %s" % ("same" if not diff else "DIFF", name[:-5]) + "".join("\n        " + d for d in diff))
    if say or diff or any(x[0] is False for x in extra.values()):
        for k, x in got.items():
            print("        %-16s %-5s %s%s" % (k, x[0], x[1], "   (not in the vector)" if k in extra else ""))
    same, differ, more = same + (not diff), differ + bool(diff), more + len(want)
print("\n%d vectors, %d the same as expected, %d not; %d verdicts and %d condition hashes compared" % (len(vectors), same, differ, more, forms))
sys.exit(1 if differ or len(vectors) != 30 else 0)
