"""Offline checks of cll_corpus.py, the board's referee for the CLL signed checkpoint vector sets:
python3 -I tools/tsunagi/cll_corpus_test.py

No network and no checkout of checkpointed-local-log: the answers are built from the pinned expectations, then broken one
way at a time. run_board_test.py runs this file too.
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cll_corpus as cc  # noqa: E402

FAILS = []
COUNT = [0]
SIG = cc.SIG03
PRE = cc.PRE03
SIG2 = cc.SIG03_V2
C06 = cc.C06
OLD = [n for n in cc.CORPORA if cc.WHERE[n] == "ed8cd5e"]
NEW = [n for n in cc.CORPORA if cc.WHERE[n] == "41f5850"]
# the members of a vector that carry or hint at its answer; none may reach a batch
ANSWER_KEYS = {"expect", "expected", "valid", "accept", "why", "description", "note"}


def check(what, cond):
    COUNT[0] += 1
    if not cond:
        FAILS.append(what)
        print("FAIL", what)


def walk_keys(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk_keys(v)


def right(cases):
    return {k: {"value": v} for k, v in cases.items()}


loaded = {n: cc.load(n) for n in cc.CORPORA}
check("five groups at ed8cd5e, with the counts of the vector sets: 26, 54, 14, 90 and 537",
      {n: len(loaded[n][0]) for n in OLD} == {SIG: 26, PRE + "/ed25519-raw": 54, PRE + "/ed25519-cose": 14,
                                               PRE + "/receipt": 90, PRE + "/outcome": 537})
check("five groups at 41f5850, with the counts of the vector sets: 31, 14, 95, 1017 and 62",
      {n: len(loaded[n][0]) for n in NEW} == {SIG2: 31, C06 + "/ed25519-cose": 14, C06 + "/receipt": 95,
                                               C06 + "/outcome": 1017, C06 + "/encoding": 62})
check("each batch names its group and its source commit, ed8cd5e0 or 41f58504, under Apache-2.0",
      all(b["corpus"] == n and b["source"]["commit"] == {"ed8cd5e": "ed8cd5e00550d0aeab17df09888857c30074584b",
                                                         "41f5850": "41f585041cb61c959cb25e6137732aa3e092a97a"}[cc.WHERE[n]]
          and b["source"]["license"].startswith("Apache-2.0") for n, (_, b) in loaded.items()))
check("no group of 41f5850 reuses a name of ed8cd5e, and the two directories hold the same licence bytes",
      not set(OLD) & set(NEW) and cc.FILES["LICENSE-APACHE"] == cc.FILES06["LICENSE-APACHE"])
check("no batch carries an expected answer, a reason or a description",
      all(not (set(walk_keys(b["cases"])) & ANSWER_KEYS) for _, b in loaded.values()))
check("each batch holds one case for each expected answer, by the same names",
      all(sorted(c["id"] for c in b["cases"]) == sorted(cases) for cases, b in loaded.values()))
check("the signature group expects each of its six conclusions, the outcome group each of its four, the others true and false",
      set(loaded[SIG][0].values()) == set(cc.CONCLUSIONS) and set(loaded[PRE + "/outcome"][0].values()) == set(cc.OUTCOMES)
      and all(set(loaded[PRE + "/" + g][0].values()) == {True, False} for g in ("ed25519-raw", "ed25519-cose", "receipt")))
check("-06: the signature group expects each of its nine conclusions, outcome each of its six, encoding verified and malformed",
      set(loaded[SIG2][0].values()) == set(cc.CONCLUSIONS_V2) and len(cc.CONCLUSIONS_V2) == 9
      and set(loaded[C06 + "/outcome"][0].values()) == set(cc.OUTCOMES06) and len(cc.OUTCOMES06) == 6
      and set(loaded[C06 + "/encoding"][0].values()) == {"verified", "malformed"}
      and all(set(loaded[C06 + "/" + g][0].values()) == {True, False} for g in ("ed25519-cose", "receipt")))
check("-06: the encoding batch hands every case with no key list, and the file's public key beside them",
      all(c["keys"] is None and set(c) == {"id", "statement_hex", "keys"} for c in loaded[C06 + "/encoding"][1]["cases"])
      and len(loaded[C06 + "/encoding"][1]["public_key_hex"]) == 64)
check("-06: the 54 raw Ed25519 cases are not a group of 41f5850, because they did not change",
      C06 + "/ed25519-raw" not in cc.CORPORA
      and cc.read_pinned("checkpoint-conformance-vectors/ed25519-vectors.json", "41f5850")["ed25519_cases"]
      == cc.read_pinned("checkpoint-conformance-vectors/ed25519-vectors.json")["ed25519_cases"])
check("the outcome batch hands each case its key list, or null where the vectors give none",
      any(c["keys"] is None for c in loaded[PRE + "/outcome"][1]["cases"])
      and all(c["keys"] is None or all(set(k) >= {"log_id", "alg", "public_key_hex"} for k in c["keys"])
              for c in loaded[PRE + "/outcome"][1]["cases"]))

for n, (cases, _) in loaded.items():
    r = cc.score(n, cases, right(cases), len(cases))
    check("%s: the expected answers reproduce every case" % n, r["reproduced"] == r["of"] == len(cases) and "extra_cases" not in r)

# broken one way at a time, on one group of each kind
for n in (SIG, PRE + "/receipt", SIG2, C06 + "/receipt"):
    cases = loaded[n][0]
    k0 = sorted(cases)[0]
    a = right(cases)
    if n in (SIG, SIG2):
        a[k0] = {"value": "valid" if cases[k0] != "valid" else "signature-invalid"}
    else:
        a[k0] = {"value": not cases[k0]}
    check("%s: one wrong answer counts against" % n, cc.score(n, cases, a, len(cases))["reproduced"] == len(cases) - 1)
    a = right(cases); del a[k0]
    r = cc.score(n, cases, a, len(cases))
    check("%s: a missing case counts against" % n, r["reproduced"] == len(cases) - 1 and r["per_vector"][k0]["problem"] == "missing")
    a = right(cases); a[k0] = {"error": "could not read"}
    check("%s: an error counts against" % n, cc.score(n, cases, a, len(cases))["reproduced"] == len(cases) - 1)
    a = right(cases); a["not-a-case"] = {"value": True}
    check("%s: an extra case is named" % n, cc.score(n, cases, a, len(cases)).get("extra_cases") == ["not-a-case"])
    a = right(cases); a[k0] = {"value": cases[k0], "why": "x"}
    check("%s: an answer with another member counts against" % n, cc.score(n, cases, a, len(cases))["reproduced"] == len(cases) - 1)
rc = loaded[PRE + "/receipt"][0]
k1 = sorted(rc)[0]
for bad in (1, 0, "true", "false", None):
    a = right(rc); a[k1] = {"value": bad}
    check("receipt: %r is not a JSON Boolean" % (bad,), cc.score(PRE + "/receipt", rc, a, 90)["reproduced"] == 89)
oc = loaded[PRE + "/outcome"][0]
k2 = sorted(oc)[0]
for bad in ("VERIFIED", "valid", True, "accepted"):
    a = right(oc); a[k2] = {"value": bad}
    check("outcome: %r is not one of the four outcomes" % (bad,), cc.score(PRE + "/outcome", oc, a, 537)["reproduced"] == 536)
oc6 = loaded[C06 + "/outcome"][0]
k3 = sorted(k for k in oc6 if oc6[k] == "earlier-form")[0]
for bad, n_ok in (("verified", 1016), ("earlier_form", 1016), ("claims-not-deterministic", 1016), ("valid", 1016)):
    a = right(oc6); a[k3] = {"value": bad}
    check("-06 outcome: %r for an earlier-form case counts against" % (bad,), cc.score(C06 + "/outcome", oc6, a, 1017)["reproduced"] == n_ok)
a = right(oc6); a[k3] = {"value": "earlier-form"}
check("-06 outcome: earlier-form is an answer there, and not one of the four of pre03",
      cc.score(C06 + "/outcome", oc6, a, 1017)["reproduced"] == 1017
      and cc.score(PRE + "/outcome", oc, dict(right(oc), **{k2: {"value": "earlier-form"}}),
                   537)["per_vector"][k2].get("problem", "").startswith("an answer that is not one of"))
en = loaded[C06 + "/encoding"][0]
k4 = sorted(en)[0]
a = right(en); a[k4] = {"value": "verified" if en[k4] == "malformed" else "malformed"}
check("-06 encoding: one wrong answer counts against", cc.score(C06 + "/encoding", en, a, 62)["reproduced"] == 61)
s2 = loaded[SIG2][0]
k5 = sorted(k for k in s2 if s2[k] == "commitment-length")[0]
a = right(s2); a[k5] = {"value": "valid"}
check("-06 signature: valid for a commitment-length case counts against, and commitment-length is not a v1 conclusion",
      cc.score(SIG2, s2, a, 31)["reproduced"] == 30
      and cc.score(SIG, loaded[SIG][0], dict(right(loaded[SIG][0]), **{sorted(loaded[SIG][0])[0]: {"value": "commitment-length"}}),
                   26)["per_vector"][sorted(loaded[SIG][0])[0]].get("problem", "").startswith("an answer that is not one of"))
check("an output that is not an object reproduces nothing and says so",
      cc.score(SIG, loaded[SIG][0], [], 26)["reproduced"] == 0 and "problem" in cc.score(SIG, loaded[SIG][0], [], 26))
check("no output file reproduces nothing and says so", "problem" in cc.score(SIG, loaded[SIG][0], None, 26))

# the pins: a copy of the directory with one byte changed, or one file more, is refused
tmp = tempfile.mkdtemp()
try:
    shutil.copytree(cc.DIR, os.path.join(tmp, "cll-ed8cd5e"))
    saved = cc.DIR
    cc.DIR = os.path.join(tmp, "cll-ed8cd5e")
    check("the copy loads as it is", len(cc.load(SIG)[0]) == 26)
    p = os.path.join(cc.DIR, "checkpoint-conformance-vectors", "receipt-vectors.json")
    raw = open(p, "rb").read()
    open(p, "wb").write(raw + b" ")
    try:
        cc.load(PRE + "/receipt"); ok = False
    except ValueError as e:
        ok = "pinned sha256" in str(e)
    check("a receipt vector changed after it was pinned is refused", ok)
    open(p, "wb").write(raw)
    open(os.path.join(cc.DIR, "extra.json"), "w", encoding="utf-8", newline="\n").write("{}")
    try:
        cc.load(SIG); ok = False
    except ValueError as e:
        ok = "other files" in str(e)
    check("a file the pins do not name is refused", ok)
    cc.DIR = saved
    shutil.copytree(cc.DIR06, os.path.join(tmp, "cll-41f5850"))
    saved06 = cc.DIR06
    cc.DIR06 = os.path.join(tmp, "cll-41f5850")
    check("the copy of 41f5850 loads as it is", len(cc.load(C06 + "/encoding")[0]) == 62)
    p = os.path.join(cc.DIR06, "checkpoint-conformance-vectors", "encoding-vectors.json")
    raw = open(p, "rb").read()
    open(p, "wb").write(raw.replace(b'"malformed"', b'"verified"', 1))
    try:
        cc.load(C06 + "/encoding"); ok = False
    except ValueError as e:
        ok = "pinned sha256" in str(e) and "cll-41f5850" in str(e)
    check("an encoding vector whose expected answer was changed after it was pinned is refused", ok)
    open(p, "wb").write(raw)
    os.remove(os.path.join(cc.DIR06, "checkpoint-conformance-vectors", "receipt-vectors.json"))
    try:
        cc.load(SIG2); ok = False
    except ValueError as e:
        ok = "other files" in str(e)
    check("a directory of 41f5850 without one of its pinned files is refused, for every group of it", ok)
    cc.DIR06 = saved06
finally:
    shutil.rmtree(tmp)
for name in ("cll-03-signature-v3", C06 + "/ed25519-raw", C06, PRE + "/encoding"):
    try:
        cc.load(name); ok = False
    except ValueError:
        ok = True
    check("a name that is not one of the ten groups is refused: %s" % name, ok)
try:
    json.loads('{"a": 1, "a": 2}', object_pairs_hook=cc._unique); ok = False
except ValueError:
    ok = True
check("the reader of the pinned files refuses a member name used twice", ok)
check("the deep copy of a batch is the batch (no state kept between loads)", copy.deepcopy(cc.load(SIG)[1]) == cc.load(SIG)[1])

print("")
if FAILS:
    print("CLL_CORPUS_SELFTEST FAIL %d of %d" % (len(FAILS), COUNT[0]))
    sys.exit(1)
print("CLL_CORPUS_SELFTEST ok (%d checks)" % COUNT[0])
