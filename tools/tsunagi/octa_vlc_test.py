#!/usr/bin/env python3
"""Offline checks of octa_vlc.py (the nightly OCTA row) and octa_read.py (its second reader). No network: a made-up OCTA
day (office and site, journal and witness, octa-chain.v2) is built here with its anchors, grades and reconciles, and a
stand-in for conformance.py recomputes the chain and compares its head the way VLC-1 does. Each planted fault must be
caught, and the clean day must come out ok."""
import copy, hashlib, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import octa_vlc as ov
import octa_read as rd

LV = ov.LV
DAY = "2026-12-18"
FAILS = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    ok or FAILS.append(name)


STANDIN = r'''
import argparse, hashlib, json, sys
ap = argparse.ArgumentParser()
for k in ("--log", "--adapter", "--expect-prefix-head", "--mutate"):
    ap.add_argument(k)
ap.add_argument("--json", action="store_true")
a = ap.parse_args()
ad = open(a.adapter, "rb").read()
lines = [l for l in open(a.log, encoding="utf-8").read().split("\n") if l.strip()]
if a.mutate == "truncate-tail":
    lines = lines[:-1]
elif a.mutate == "flip-byte":
    i = len(lines) // 2
    s = lines[i]
    j = s.index('"hash":"') + 9
    lines[i] = s[:j] + ("0" if s[j] != "0" else "1") + s[j + 1:]
def c(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
ok, prev, at_n = True, None, None
want, n = a.expect_prefix_head.split("@")
try:
    recs = [json.loads(l) for l in lines]
except ValueError:
    recs, ok = [], False
for i, r in enumerate(recs, 1):
    body = {k: v for k, v in r.items() if k != "hash"}
    if r.get("hash") != hashlib.sha256((prev.encode() if prev else b"") + c(body)).hexdigest():
        ok = False
    prev = r.get("hash")
    if i == int(n):
        at_n = prev
if not recs or recs[-1].get("class") != "END" or at_n != want:
    ok = False
lvl = 4 if ok else 0
print(json.dumps({"spec": "stand-in", "structural_level": lvl, "attested_level": 5 if ok else 0, "head": prev,
                  "adapter_sha256": hashlib.sha256(ad).hexdigest(), "requirements": {}}))
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def chained(recs):
    prev = None
    for r in recs:
        if r.get("class") == "END":
            r["head"] = prev
            r["records"] = sum(1 for x in recs[:-1] if x.get("class") not in rd.NON_EVENT)
        r.pop("hash", None)
        r["hash"] = hashlib.sha256((prev.encode() if prev else b"") + rd.canon(r)).hexdigest()
        prev = r["hash"]
    return recs


def dump(recs):
    return ("\n".join(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False) for r in recs) + "\n").encode()


def day_logs(n, door):
    start = {"class": "EPOCH_START", "chain": "octa-chain.v2", "day": DAY, "producer": "octa-" + door, "started_at": 1}
    J = [dict(start)]
    W = [dict(start, producer="octa-witness-" + door)]
    for i in range(n):
        d = {"actor": "desk-%d" % (i % 3), "verb": "read", "resource": "file-%d" % i, "allowed": i % 4 != 0,
             "args_sha256": "%064x" % i}
        J.append(dict(d, **{"class": "decision", "seq": i, "at": 1000 + i, "reason": "rule"}))
        W.append(dict(d, **{"class": "REQUEST", "seq": i, "at": 1000 + i, "status": 200, "decision_seq": i}))
    J.append({"class": "END", "lost_total": 0})
    W.append({"class": "END", "lost_total": 0})
    return chained(J), chained(W)


ADAPTER_J, ADAPTER_W = b'{"adapter":"made-up journal"}', b'{"adapter":"made-up witness"}'
PIN = {"repo": "made-up", "commit": "c" * 40,
       "checker": {"path": "conformance.py", "spec": "stand-in", "sha256": sha(STANDIN.encode())},
       "adapters": {sha(ADAPTER_J): ("j.json", "journal"), sha(ADAPTER_W): ("w.json", "witness")}}


def world():
    files, anchors = {}, []
    for door, jl, wl, rec in ov.DOORS:
        J, W = day_logs(7 if door == "office" else 4, door)
        for log, recs, ad in ((jl, J, ADAPTER_J), (wl, W, ADAPTER_W)):
            b = dump(recs)
            files["live/%s/%s.jsonl" % (DAY, log)] = b
            anchors.append({"day": DAY, "log": log, "export_sha256": sha(b), "head": recs[-1]["head"],
                            "records_before_end": len(recs) - 1})
            files["live/%s/%s.grade.json" % (DAY, log)] = json.dumps(
                {"adapter_sha256": sha(ad), "structural_level": 4, "attested_level": 5}).encode()
        files["live/%s/%s" % (DAY, rec)] = json.dumps(
            {"result": "consistent", "journal_head": J[-1]["hash"], "witness_head": W[-1]["hash"], "decisions": len(J) - 2,
             "witnessed_answered_200": len(W) - 2, "claimed_not_witnessed": [], "witnessed_not_claimed": []}).encode()
    files["anchors.jsonl"] = ("\n".join(json.dumps(a, sort_keys=True) for a in anchors) + "\n").encode()
    return files


def getter(files, checker=STANDIN.encode(), down=False):
    def get(url, limit):
        if down:
            raise LV.NetError("down")
        if url == ov.ANCHORS_URL:
            return 200, files["anchors.jsonl"]
        if url == ov.RAW + PIN["commit"] + "/conformance.py":
            return 200, checker
        if url == ov.RAW + PIN["commit"] + "/registry/live/adapters/j.json":
            return 200, ADAPTER_J
        if url == ov.RAW + PIN["commit"] + "/registry/live/adapters/w.json":
            return 200, ADAPTER_W
        p = url[len(ov.RAW + "live-anchors/"):] if url.startswith(ov.RAW + "live-anchors/") else None
        if p in files:
            return 200, files[p]
        return 404, b"not found"
    return get


def run(files, **k):
    return ov.run(day=DAY, get=getter(files, **k), pin=PIN)


def reanchor(files, log):
    """the file changed and the author re-anchored it (new sha256 and head), as a rewrite he made himself would look"""
    b = files["live/%s/%s.jsonl" % (DAY, log)]
    recs = [json.loads(x) for x in b.decode().splitlines()]
    out = []
    for ln in files["anchors.jsonl"].decode().splitlines():
        a = json.loads(ln)
        if a["log"] == log:
            a.update(export_sha256=sha(b), head=recs[-1]["head"], records_before_end=len(recs) - 1)
        out.append(json.dumps(a, sort_keys=True))
    files["anchors.jsonl"] = ("\n".join(out) + "\n").encode()


W0 = world()
r = run(W0)
check("the clean day runs and is ok", r["status"] == "ran" and r["ok"])
check("every log graded L4/L5 and agrees with the stated grade",
      all(L["grade"]["grade"] == "structural L4, attested L5" and L["agrees_with_stated"] for L in r["logs"].values()))
check("both controls come out at L0 on every log", all(L["controls_ok"] for L in r["logs"].values()))
check("both doors pair one to one and agree with the reconcile",
      all(D["consistent"] and D["reconcile_agrees"] and D["end_heads_are_the_anchored_heads"] for D in r["doors"].values()))
check("the summary says ok", ov.summary(r).endswith("; ok"))
check("the row is JSON", bool(json.dumps(r, allow_nan=False)))

W = copy.deepcopy(W0); k = "live/%s/journal.jsonl" % DAY
W[k] = W[k].replace(b'"allowed":false', b'"allowed":true', 1)
r = run(W)
check("a committed journal that is not the anchored file is caught", not r["ok"] and r["logs"]["journal"]["problems"])

W = copy.deepcopy(W0); k = "live/%s/site-journal.jsonl" % DAY
recs = [json.loads(x) for x in W[k].decode().splitlines()]
recs[2]["allowed"] = not recs[2]["allowed"]
W[k] = dump(chained(recs)); reanchor(W, "site-journal")
r = run(W)
check("an edited decision, re-chained and re-anchored, grades clean but the reader pairs it against the witness",
      r["logs"]["site-journal"]["grade"]["structural_level"] == 4 and not r["doors"]["site"]["consistent"] and not r["ok"])

W = copy.deepcopy(W0); k = "live/%s/witness.jsonl" % DAY
recs = [json.loads(x) for x in W[k].decode().splitlines()]
del recs[3]
W[k] = dump(chained(recs)); reanchor(W, "witness")
r = run(W)
check("a witness record removed, re-chained and re-anchored shows a decision not witnessed",
      r["doors"]["office"]["decisions_not_witnessed"] and not r["ok"])
check("... and the reconcile that still says consistent is shown to disagree", not r["doors"]["office"]["reconcile_agrees"])

W = copy.deepcopy(W0); k = "live/%s/reconcile.json" % DAY
rc = json.loads(W[k]); rc["decisions"] += 1; W[k] = json.dumps(rc).encode()
r = run(W)
check("a reconcile.json that counts differently is caught", not r["doors"]["office"]["reconcile_agrees"] and not r["ok"])

W = copy.deepcopy(W0); k = "live/%s/witness.grade.json" % DAY
g = json.loads(W[k]); g["attested_level"] = 3; W[k] = json.dumps(g).encode()
r = run(W)
check("a stated grade that is not the recomputed one is caught", not r["logs"]["witness"]["agrees_with_stated"] and not r["ok"])

W = copy.deepcopy(W0); k = "live/%s/journal.grade.json" % DAY
g = json.loads(W[k]); g["adapter_sha256"] = "f" * 64; W[k] = json.dumps(g).encode()
r = run(W)
check("an adapter that is not at the pinned commit is caught", not r["ok"] and "not one of" in r["logs"]["journal"]["problems"][0])

W = copy.deepcopy(W0); k = "live/%s/site-witness.grade.json" % DAY
g = json.loads(W[k]); g["adapter_sha256"] = sha(ADAPTER_J); W[k] = json.dumps(g).encode()
r = run(W)
check("a witness graded with a journal adapter is caught", not r["ok"] and "adapter for a journal" in r["logs"]["site-witness"]["problems"][0])

W = copy.deepcopy(W0)
W["anchors.jsonl"] += (json.dumps({"day": DAY, "log": "journal", "export_sha256": "0" * 64, "head": "0" * 64}) + "\n").encode()
r = run(W)
check("two different anchor lines for one log are caught", not r["ok"] and r["anchors"]["problems"])

W = copy.deepcopy(W0)
W["anchors.jsonl"] = b"\n".join(l for l in W["anchors.jsonl"].split(b"\n") if b'"site-witness"' not in l)
r = run(W)
check("a log not anchored yet is a row not run, with the reason", r["status"] == "not_run" and "site-witness" in r["reason"])

r = run(W0, checker=STANDIN.encode() + b"\n# changed\n")
check("a checker that is not the pinned one is a row not run", r["status"] == "not_run" and "not the pinned one" in r["reason"])

r = run(W0, down=True)
check("a network that is down is a row not run", r["status"] == "not_run" and "could not be fetched" in r["reason"])

r = ov.run(day="2026-12-17", get=getter(W0), pin=PIN)
check("a day with no anchors is a row not run", r["status"] == "not_run" and "not anchored yet" in r["reason"])

with tempfile.TemporaryDirectory() as td:
    r = ov.run(day=DAY, get=getter(W0), pin=PIN, out_dir=td)
    check("--out keeps the four logs and the reports", r["ok"] and sorted(f for f in os.listdir(td) if f.endswith(".jsonl")) ==
          ["journal.jsonl", "site-journal.jsonl", "site-witness.jsonl", "witness.jsonl"])

print("%d checks failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
