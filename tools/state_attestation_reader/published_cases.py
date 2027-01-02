#!/usr/bin/env python3
"""state_reader.py on the twenty extra cases that InsumerAPI publishes in vectors/cases (m01 to m20). They were designed
here (more_cases.py) and rebuilt by InsumerAPI with its own code, so two questions are asked: does the reader give the
verdicts they publish, each at the time the case states, and is each file the same artifact as ours.
usage: python3 published_cases.py FOLDER      FOLDER is vectors/ of insumerapi/insumer-examples"""
import hashlib
import json
import os
import sys
import more_cases
import state_reader as r

folder = sys.argv[1]
ours = {c["name"]: c for c in more_cases.CASES}
names = []
for line in open(os.path.join(folder, "SHA256SUMS"), encoding="utf-8"):
    want, name = line.split()
    if name.startswith("cases/m"):
        raw = open(os.path.join(folder, name), "rb").read()
        if hashlib.sha256(raw).hexdigest() != want:
            sys.exit("%s is not the file of SHA256SUMS" % name)
        names.append((name[len("cases/"):-len(".json")], raw))
same = verdicts = alike = 0
for name, raw in names:
    v = r.parse(raw)
    options = dict(v["options"])
    got = r.read(v["response"], more_cases.JWKS, r.seconds(v["verifierTime"]), options.pop("pqRequiredFrom", None), options.pop("maxAge", None))
    diff = ["an option this program does not know: %s" % k for k in options]
    checks, status = v["expected"]["checks"], got["pq"][1].split(":")[0]
    diff += ["%s: expected %s, we say %s (%s)" % (k, w, got[k][0], got[k][1]) for k, w in checks.items() if got[k][0] != w]
    if status != v["expected"]["pq"]["status"]:
        diff.append("pq is %s, expected %s" % (status, v["expected"]["pq"]["status"]))
    whole = all(x[0] is not False for x in got.values())
    if whole != v["expected"]["valid"]:
        diff.append("valid: expected %s, we say %s" % (v["expected"]["valid"], whole))
    c = ours.get(name)
    unlike = [] if c else ["no case of ours has this name"]
    if c:
        if r.write(v["response"]["data"], True) != r.write(c["response"]["data"], True):
            unlike.append("the artifact is another")
        if r.seconds(v["verifierTime"]) != r.seconds(c["now"]) or v["options"].get("maxAge") != c["maxAge"]:
            unlike.append("read at another time or with another maximum age")
    print("%-5s %-44s %s" % ("same" if not diff else "DIFF", name, "our artifact" if not unlike else "; ".join(unlike)) + "".join("\n        " + d for d in diff))
    same, verdicts, alike = same + (not diff), verdicts + len(checks) + 1, alike + (not unlike)
print("\n%d cases, %d read as published, %d not; %d verdicts compared; %d are the artifacts of more_cases.py" % (len(names), same, len(names) - same, verdicts, alike))
sys.exit(0 if same == len(names) == 20 else 1)
