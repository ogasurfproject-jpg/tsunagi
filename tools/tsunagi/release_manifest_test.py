#!/usr/bin/env python3
"""Offline checks of release_manifest.py. Run after tools/tsunagi/fetch_hs.py, like the other tests here."""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ci_run  # noqa: E402
import release_manifest as rm  # noqa: E402

FAILS = []


def ok(cond, what):
    if not cond:
        FAILS.append(what)
        print("FAIL: " + what)


# 1. The digest is fixed by content, not by key order, and keeps bytes and sets apart from look-alikes.
ok(rm.digest({"a": 1, "b": [2, 3]}) == rm.digest({"b": [2, 3], "a": 1}), "key order changes the digest")
ok(rm.digest({"x": b"\x00\x01"}) != rm.digest({"x": "0001"}), "bytes and their hex string share a digest")
ok(rm.digest({"x": b"\x00\x01"}) == rm.digest({"x": bytearray(b"\x00\x01")}), "bytes and bytearray differ")
ok(rm.digest({1, 2}) == rm.digest([1, 2]), "a set is not read as its sorted list")
try:
    rm.digest({"x": object()})
    ok(False, "an unknown type was fixed silently")
except TypeError:
    pass

# 2. The manifest names exactly the corpora ci_run.py lists, with the same case counts, and writes the same bytes twice.
rb = ci_run.board_module()
listed = ci_run.corpora(rb)
m = rm.build(rb)
ok(set(m["corpora"]) == set(listed), "the manifest and ci_run.py list different corpora")
ok(all(m["corpora"][n]["cases"] == listed[n][1] for n in listed), "a case count differs from ci_run.py")
ok(all(m["corpora"][n]["referee"] == listed[n][0] for n in listed), "a referee differs from ci_run.py")
ok(m["corpus_count"] == len(listed), "corpus_count is wrong")
ok(rm.dump(m) == rm.dump(rm.build(rb)), "two builds of one checkout differ")
ok(set(m) == {"schema", "what", "horizon_shield_pin", "files", "corpora", "corpus_count"},
   "the manifest carries a field beyond its schema (a time or a commit would break regeneration)")
for name, c in m["corpora"].items():
    if c["referee"] in ("batch_mhw_referee", "batch_vr_referee"):
        ok(c["cases_sha256"] is None and c.get("fixed_by"), "%s claims a digest it cannot have offline" % name)
    else:
        ok(isinstance(c["cases_sha256"], str) and len(c["cases_sha256"]) == 64, "%s has no digest" % name)

# 3. check and compare: a changed case under the same name is caught; an added corpus is not a change.
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "m.json")
    ok(rm.main(["write", p]) == 0, "write failed")
    ok(rm.main(["check", p]) == 0, "check fails on the file it just wrote")
    old = json.load(open(p, encoding="utf-8"))
    new = json.loads(json.dumps(old))
    name = sorted(n for n in new["corpora"] if new["corpora"][n]["cases_sha256"])[0]
    new["corpora"][name]["cases_sha256"] = "0" * 64
    new["corpora"]["zz-added-v0"] = {"referee": "batch_referee", "cases": 1, "cases_sha256": "1" * 64}
    q = os.path.join(d, "n.json")
    with open(q, "w", encoding="utf-8") as f:
        f.write(rm.dump(new))
    added, removed, changed = rm.compare(old, new)
    ok(added == ["zz-added-v0"] and removed == [] and changed == [name], "compare misreads the change")
    ok(rm.main(["compare", p, q]) == 1, "compare passes a corpus whose cases changed under the same name")
    del new["corpora"][name]
    with open(q, "w", encoding="utf-8") as f:
        f.write(rm.dump(new))
    ok(rm.main(["compare", p, q]) == 0, "compare fails on a release that only adds and removes corpora")
    with open(p, "a", encoding="utf-8") as f:
        f.write(" ")
    ok(rm.main(["check", p]) == 1, "check passes a manifest whose bytes changed")

# 4. A kept release manifest in this checkout is well formed (its bytes are checked at its own tag, not here).
rel = os.path.join(rm.ROOT, "releases")
if os.path.isdir(rel):
    for fn in sorted(os.listdir(rel)):
        if fn.endswith(".json"):
            k = json.load(open(os.path.join(rel, fn), encoding="utf-8"))
            ok(k.get("schema") == rm.SCHEMA and k.get("corpus_count") == len(k.get("corpora", {})),
               "releases/%s is not a manifest" % fn)

if FAILS:
    print("%d failed" % len(FAILS))
    sys.exit(1)
print("release_manifest: all checks passed")
