#!/usr/bin/env python3
"""mldsa65.py on the ML-DSA-65 cases of NIST's ACVP-Server (ML-DSA-sigVer-FIPS204/internalProjection.json).
usage: python3 mldsa65_nist.py internalProjection.json"""
import json
import sys
import mldsa65 as m

ok = bad = 0
reasons = {}
for g in json.load(open(sys.argv[1], encoding="utf-8"))["testGroups"]:
    if g["parameterSet"] != "ML-DSA-65" or g["preHash"] == "preHash":
        continue
    for t in g["tests"]:
        pk, sig = bytes.fromhex(t["pk"]), bytes.fromhex(t["signature"])
        if g["signatureInterface"] == "external":
            got = m.verify(pk, bytes.fromhex(t["message"]), sig, bytes.fromhex(t["context"]))
        elif g["externalMu"]:
            got = m.verify_mu(pk, bytes.fromhex(t["mu"]), sig)
        else:
            got = m.verify_mu(pk, m.message_digest(pk, bytes.fromhex(t["message"])), sig)
        ok, bad = ok + (got == t["testPassed"]), bad + (got != t["testPassed"])
        reasons.setdefault((t["testPassed"], t.get("reason", "")), []).append(got)
for (want, why), got in sorted(reasons.items(), key=str):
    print("%-5s expected, %d of %d: %s" % (want, got.count(want), len(got), why))
print("NIST ACVP, ML-DSA-65, signature verification: %d ok, %d NG" % (ok, bad))
sys.exit(1 if bad or not ok else 0)
