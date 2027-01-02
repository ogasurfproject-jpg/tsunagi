#!/usr/bin/env python3
"""Offline checks of octa_vlc.py (the nightly OCTA row) and octa_read.py (its second reader). No network: a made-up OCTA
day (office and site, journal and witness, octa-chain.v2) is built here with its anchors, grades and reconciles, and a
stand-in for conformance.py recomputes the chain and compares its head the way VLC-1 does. Stand-ins for the author's
tools/reconcile_pairs_day.py and the reconcile_day.py it imports pair the day the way the author's README and code say
(step 9), and the files they write stand for the ones he commits (step 10). Each planted fault must be caught, and the clean day must come out ok."""
import copy, datetime, hashlib, json, os, sys, tempfile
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
# Counted the way conformance.py counts (its lines 1345 and 1356 to 1361, and 1642): when the adapter roots the chain in
# the first record (integrity.root.kind canonical_first_record or field_of_first_record), that record is the root and is
# not in the body; END is not in the body either; N is a length of the body, and a held length over it is truncation.
try:
    kind = json.loads(ad.decode("utf-8"))["integrity"]["root"]["kind"]
except Exception:
    kind = None
ok, prev, at_n = True, None, None
want, n = a.expect_prefix_head.split("@")
n = int(n)
try:
    recs = [json.loads(l) for l in lines]
except ValueError:
    recs, ok = [], False
for r in recs:
    body = {k: v for k, v in r.items() if k != "hash"}
    if r.get("hash") != hashlib.sha256((prev.encode() if prev else b"") + c(body)).hexdigest():
        ok = False
    prev = r.get("hash")
body = recs[1:] if kind in ("canonical_first_record", "field_of_first_record") else list(recs)
if recs and recs[-1].get("class") == "END":
    body = body[:-1]
else:
    ok = False
if kind is None or n < 1 or n > len(body):
    ok = False
else:
    at_n = body[n - 1].get("hash")
if at_n != want:
    ok = False
lvl = 4 if ok else 0
print(json.dumps({"spec": "stand-in", "structural_level": lvl, "attested_level": 5 if ok else 0, "head": prev,
                  "adapter_sha256": hashlib.sha256(ad).hexdigest(), "requirements": {}}))
'''

# step 9: stand-ins for vlc-1's tools/reconcile_day.py (KINDS, canon, die, load) and tools/reconcile_pairs_day.py, written
# here from what the author's files say they do (read as text, never run on a maintainer's computer). The real ones run
# in octa_vlc_outside_test.py, in GitHub Actions, on this same made-up day, and must write the same bytes.
PAIRS_LIB = r'''
import hashlib, json, sys
KINDS = {"office": {"journal_producer": "octa-edge", "witness_producer": "octa-edge-witness", "journal_event": "decision", "witness_event": "REQUEST"},
         "site": {"journal_producer": "octa-edge-site", "witness_producer": "octa-witness-site", "journal_event": "request", "witness_event": "REQUEST"}}
def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
def die(m):
    print("reconcile_day: " + m, file=sys.stderr); sys.exit(2)
def load(path, producer, event):
    recs, head, seq = [], None, 0
    for i, line in enumerate([l for l in open(path, encoding="utf-8") if l.strip()], 1):
        r = json.loads(line); h = r.pop("hash", None)
        if i == 1 and r.get("chain") == "octa-chain.v2":
            want = hashlib.sha256(canon(r).encode()).hexdigest()
        elif i == 1:
            want = hashlib.sha256(str(r.get("policy_digest", "")).encode()).hexdigest()
        else:
            want = hashlib.sha256((head + canon(r)).encode()).hexdigest()
        if h != want:
            die("%s line %d: chain broken" % (path, i))
        if r.get("class") == event:
            if r.get("seq") != seq:
                die("sequence gap")
            seq += 1
        if r.get("class") == "END" and (r.get("head") != head or r.get("records") != seq):
            die("END does not match the chain")
        head = h; recs.append(r)
    if not recs or recs[0].get("class") != "EPOCH_START" or recs[0].get("producer") != producer or recs[-1].get("class") != "END":
        die("not the log")
    return recs, head
'''
PAIRS_TOOL = r'''
import argparse, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reconcile_day import KINDS, canon, die, load
NOT_COMPARED = {"seq", "hash", "at", "class", "decision_seq", "status", "prev"}
ap = argparse.ArgumentParser()
for k in ("--kind", "--journal", "--witness", "--out"):
    ap.add_argument(k)
a = ap.parse_args(); k = KINDS[a.kind]
J, _ = load(a.journal, k["journal_producer"], k["journal_event"]); W, _ = load(a.witness, k["witness_producer"], k["witness_event"])
if J[0].get("day") != W[0].get("day"):
    die("different days")
dec = {r.get("seq"): r for r in J if r.get("class") == k["journal_event"]}
named, wnc, mm, lags, paired = Counter(), [], [], [], 0
for r in [r for r in W if r.get("class") == k["witness_event"]]:
    s = r.get("decision_seq")
    if not isinstance(s, int) or isinstance(s, bool) or s < 0:
        continue
    named[s] += 1; d = dec.get(s)
    if d is None or named[s] > 1:
        wnc.append({"witness_seq": r.get("seq"), "decision_seq": s, "why": "no such decision" if d is None else "decision named more than once"}); continue
    diff = {f: {"journal": d.get(f), "witness": r.get(f)} for f in sorted((set(d) & set(r)) - NOT_COMPARED) if d.get(f) != r.get(f)}
    if diff:
        mm.append({"witness_seq": r.get("seq"), "decision_seq": s, "fields": diff}); continue
    paired += 1
    if isinstance(d.get("at"), int) and isinstance(r.get("at"), int):
        lags.append(r["at"] - d["at"])
cnw = [{"decision_seq": s} for s in sorted(dec) if named[s] == 0]
ok = not cnw and not wnc and not mm
out = {"verdict": "consistent" if ok else "divergent", "kind": a.kind, "day": J[0].get("day"), "join": "decision_seq, one to one, every shared field",
       "paired": paired, "claimed_not_witnessed": cnw, "witnessed_not_claimed": wnc, "field_mismatch": mm,
       "clock": {"max_lag_s": max(lags) if lags else None, "witness_earlier": sum(1 for x in lags if x < 0)}, "not_compared": sorted(NOT_COMPARED)}
open(a.out, "w", encoding="utf-8").write(canon(out) + "\n")
sys.exit(0 if ok else 1)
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


PRODUCER = {"office": ("octa-edge", "octa-edge-witness"), "site": ("octa-edge-site", "octa-witness-site")}


def day_logs(n, door):
    """the shapes of the published 2026-12-18 and 12-19 logs: the office journal says decision and carries run_id, which
    its witness does not; the site journal says request; every witness record says REQUEST and names decision_seq"""
    start = {"class": "EPOCH_START", "chain": "octa-chain.v2", "day": DAY, "producer": PRODUCER[door][0],
             "policy_digest": "%064x" % (11 if door == "office" else 12), "started_at": 1797638400}
    cover = {"class": "COVERAGE", "attached": "made-up handler", "basis": "made up for the test: one handler appends one record",
             "excluded_by_design": "made_up_exclusions", "n_attached": 1, "n_unattached": 0, "unattached_here": ""}
    J = [dict(start), dict(cover)]
    W = [dict(start, producer=PRODUCER[door][1], policy_digest="%064x" % (21 if door == "office" else 22)), dict(cover)]
    for i in range(n):
        if door == "office":
            d = {"actor": "desk-%d" % (i % 3), "verb": "read", "resource": "file-%d" % i, "allowed": i % 4 != 0,
                 "args_sha256": "%064x" % i}
            J.append(dict(d, **{"class": "decision", "seq": i, "at": 1797640000 + i, "reason": "rule", "run_id": "run-1"}))
        else:
            d = {"admin_key_present": False, "allowed": i % 2 == 0, "method": "GET", "route": "r-%d" % i, "size": "undeclared"}
            J.append(dict(d, **{"class": "request", "seq": i, "at": 1797640000 + i, "reason": "rule"}))
        W.append(dict(d, **{"class": "REQUEST", "seq": i, "at": 1797640000 + i, "status": 200, "decision_seq": i}))
    J.append({"class": "END", "lost_total": 0, "exported_at": 1797727500})
    W.append({"class": "END", "lost_total": 0, "exported_at": 1797727500})
    return chained(J), chained(W)


def made_adapter(name, kind="canonical_first_record"):
    """a made-up adapter: only what the stand-in and the row read (the root kind decides how the checker counts N)"""
    return json.dumps({"name": name, "integrity": {"mechanism": "sha256-chain-canonical", "root": {"kind": kind}}}, sort_keys=True).encode()


ADAPTER = {log: made_adapter("made-up " + log) for log in ("journal", "witness", "site-journal", "site-witness")}
ADAPTER_J, ADAPTER_W = ADAPTER["journal"], ADAPTER["witness"]
PIN = {"repo": "made-up", "commit": "c" * 40,
       "checker": {"path": "conformance.py", "spec": "stand-in", "sha256": sha(STANDIN.encode())},
       "pairs": {"commit": "d" * 40, "tool": {"path": "tools/reconcile_pairs_day.py", "sha256": sha(PAIRS_TOOL.encode())},
                 "lib": {"path": "tools/reconcile_day.py", "sha256": sha(PAIRS_LIB.encode())}},
       "adapters": {sha(ADAPTER[log]): (log + ".json", "witness" if log.endswith("witness") else "journal",
                                        "site" if log.startswith("site") else "office") for log in ADAPTER}}


def pair_with(tool, lib, door, jb, wb):
    """(exit, the pairs file's bytes) of a pairing tool and its module on one door's logs"""
    with tempfile.TemporaryDirectory() as td:
        for n, b in (("reconcile_pairs_day.py", tool), ("reconcile_day.py", lib), ("j.jsonl", jb), ("w.jsonl", wb)):
            open(os.path.join(td, n), "wb").write(b)
        code, b, _ = ov.pairs_run(sys.executable, os.path.join(td, "reconcile_pairs_day.py"), door, os.path.join(td, "j.jsonl"),
                                  os.path.join(td, "w.jsonl"), os.path.join(td, "out.json"))
        return code, b


# lines of absent.jsonl for other days, as the author writes them (two of his real lines for 2026-12-14 and 12-15)
ABSENT_OTHER_DAYS = (
    b'{"checked_at": 1797421053, "day": "2026-12-15", "log": "site-journal", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/journal/site/2026-12-15.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797425985, "day": "2026-12-14", "log": "journal", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/journal/2026-12-14.jsonl", "witness_http": 404}\n')


def world():
    files, anchors = {}, []
    for door, jl, wl, rec in ov.DOORS:
        J, W = day_logs(7 if door == "office" else 4, door)
        for log, recs in ((jl, J), (wl, W)):
            b = dump(recs)
            files["live/%s/%s.jsonl" % (DAY, log)] = b
            anchors.append({"day": DAY, "log": log, "export_sha256": sha(b), "head": recs[-1]["head"],
                            "records_before_end": len(recs) - 1, "events": recs[-1]["records"], "structural": 4,
                            "attested": 5})
            files["live/%s/%s.grade.json" % (DAY, log)] = json.dumps(
                {"adapter_sha256": sha(ADAPTER[log]), "structural_level": 4, "attested_level": 5, "mutation": None,
                 "head": recs[-1]["hash"]}).encode()
        files["live/%s/%s" % (DAY, rec)] = json.dumps(
            {"type": "octa-reconcile.v1", "kind": door, "day": DAY, "chain": "octa-chain.v2", "result": "consistent",
             "journal_head": J[-1]["hash"], "witness_head": W[-1]["hash"],
             "decisions": sum(1 for x in J if x["class"] in ("decision", "request")),
             "witnessed_answered_200": sum(1 for x in W if x["class"] == "REQUEST" and x.get("status") == 200), "claimed_not_witnessed": [], "witnessed_not_claimed": []}).encode()
        _, files["live/%s/%s" % (DAY, ov.PAIRS_STATED[door])] = pair_with(PAIRS_TOOL.encode(), PAIRS_LIB.encode(), door, dump(J), dump(W))
    files["anchors.jsonl"] = ("\n".join(json.dumps(a, sort_keys=True) for a in anchors) + "\n").encode()
    files["absent.jsonl"] = ABSENT_OTHER_DAYS   # the author's record of days a log did not exist: none on this day
    return files


def getter(files, checker=STANDIN.encode(), down=False, adapters=None, tool=PAIRS_TOOL.encode(), lib=PAIRS_LIB.encode()):
    adapters = adapters or ADAPTER
    def get(url, limit):
        if down:
            raise LV.NetError("down")
        if url == ov.RAW + "d" * 40 + "/tools/reconcile_pairs_day.py" and tool is not None:
            return 200, tool
        if url == ov.RAW + "d" * 40 + "/tools/reconcile_day.py" and lib is not None:
            return 200, lib
        if url == ov.ANCHORS_URL:
            return 200, files["anchors.jsonl"]
        if url == ov.RAW + PIN["commit"] + "/conformance.py":
            return 200, checker
        for log, ab in adapters.items():
            if url == ov.RAW + PIN["commit"] + "/registry/live/adapters/" + log + ".json":
                return 200, ab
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
            a.update(export_sha256=sha(b), head=recs[-1]["head"], records_before_end=len(recs) - 1,
                     events=recs[-1]["records"])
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
g = json.loads(W[k]); g["adapter_sha256"] = sha(ADAPTER["site-journal"]); W[k] = json.dumps(g).encode()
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


# A day the author could publish whole and self-consistent: each log re-chained, re-anchored, re-graded with the head it
# now has, and the reconcile rewritten to say what a reader that does not look closely would find. Each of these was ok
# before the reader and the row looked at the record shapes, the day, the producers and the number types.
def logrecs(W, log):
    return [json.loads(x) for x in W["live/%s/%s.jsonl" % (DAY, log)].decode().splitlines()]


def publish(W, log, recs):
    b = dump(chained(recs))
    W["live/%s/%s.jsonl" % (DAY, log)] = b
    reanchor(W, log)
    k = "live/%s/%s.grade.json" % (DAY, log)
    g = json.loads(W[k]); g["head"] = json.loads(b.decode().splitlines()[-1])["hash"]; W[k] = json.dumps(g).encode()


def restate(W, door):
    """the reconcile as a loose reader would write it: the end hashes, the decisions of either class, the answered requests"""
    jl, wl, rec = {d[0]: d[1:] for d in ov.DOORS}[door]
    J, Wr = logrecs(W, jl), logrecs(W, wl)
    k = "live/%s/%s" % (DAY, rec)
    rc = json.loads(W[k])
    rc.update(journal_head=J[-1]["hash"], witness_head=Wr[-1]["hash"],
              decisions=sum(1 for x in J if x.get("class") in ("decision", "request")),
              witnessed_answered_200=sum(1 for x in Wr if x.get("class") == "REQUEST" and x.get("status") == 200))
    W[k] = json.dumps(rc).encode()


W = copy.deepcopy(W0)
recs = logrecs(W, "witness")
for x in recs:
    if x.get("class") == "REQUEST":
        for f in ("actor", "verb", "resource", "args_sha256", "allowed"):
            x.pop(f)
publish(W, "witness", recs); restate(W, "office")
r = run(W)
check("forgery 1: a witness that names the decision but carries none of its content does not witness it",
      not r["doors"]["office"]["consistent"] and not r["ok"])

W = copy.deepcopy(W0)
J = logrecs(W, "journal"); Wr = logrecs(W, "witness")
last = [x for x in J if x.get("class") == "decision"][-1]
last["class"] = "Decision"
Wr = [x for x in Wr if x.get("decision_seq") != last["seq"]]
publish(W, "journal", J); publish(W, "witness", Wr); restate(W, "office")
r = run(W)
check("forgery 2: a decision written under another class (so nobody pairs it) is caught",
      not r["doors"]["office"]["consistent"] and not r["ok"])

W = copy.deepcopy(W0); k = "live/%s/journal.grade.json" % DAY
g = json.loads(W[k]); g["adapter_sha256"] = sha(ADAPTER["site-journal"]); W[k] = json.dumps(g).encode()
r = run(W)
check("forgery 3: the office journal graded with the site journal's adapter is caught",
      not r["ok"] and any("site" in p for p in r["logs"]["journal"]["problems"]))

W = copy.deepcopy(W0)
Wr = logrecs(W, "witness")
[x for x in Wr if x.get("decision_seq") == 1][0]["decision_seq"] = True
publish(W, "witness", Wr); restate(W, "office")
r = run(W)
check("forgery 4: a decision_seq of true is not decision 1", not r["doors"]["office"]["consistent"] and not r["ok"])

W = copy.deepcopy(W0)
J = logrecs(W, "journal"); J[0]["day"] = "2026-12-17"
publish(W, "journal", J); restate(W, "office")
r = run(W)
check("forgery 5: another day's journal, anchored under this day, is caught", not r["ok"]
      and any("day" in p for p in r["doors"]["office"]["problems"]))

W = copy.deepcopy(W0)
J, Wr = logrecs(W, "journal"), logrecs(W, "witness")
W["live/%s/journal.jsonl" % DAY], W["live/%s/witness.jsonl" % DAY] = dump(Wr), dump(J)
reanchor(W, "journal"); reanchor(W, "witness")
for log, recs in (("journal", Wr), ("witness", J)):
    k = "live/%s/%s.grade.json" % (DAY, log); g = json.loads(W[k]); g["head"] = recs[-1]["hash"]; W[k] = json.dumps(g).encode()
restate(W, "office")
r = run(W)
check("forgery 6: the office journal and witness swapped (0 decisions, 0 requests, consistent) is caught",
      not r["doors"]["office"]["consistent"] and not r["ok"])

W = copy.deepcopy(W0); k = "live/%s/journal.grade.json" % DAY
g = json.loads(W[k]); g["head"] = logrecs(W, "journal")[-1]["head"]; W[k] = json.dumps(g).encode()
r = run(W)
check("a grade.json whose head is the hash before END (the anchor's head), not END's, is caught",
      not r["ok"] and any("head" in p for p in r["logs"]["journal"]["problems"]))

W = copy.deepcopy(W0); k = "live/%s/journal.grade.json" % DAY
g = json.loads(W[k]); g["mutation"] = "flip-byte"; W[k] = json.dumps(g).encode()
r = run(W)
check("a grade.json made on a mutated log is caught", not r["ok"] and any("mutat" in p for p in r["logs"]["journal"]["problems"]))

W = copy.deepcopy(W0)
W["anchors.jsonl"] = W["anchors.jsonl"].replace(b'"events": 7', b'"events": 8', 1)
r = run(W)
check("an anchor whose event count is not END's is caught", not r["ok"] and any("events" in p for p in r["logs"]["journal"]["problems"]))

W = copy.deepcopy(W0)
J = logrecs(W, "journal")
out = []
for ln in W["anchors.jsonl"].decode().splitlines():
    a = json.loads(ln)
    if a["log"] == "journal":
        a.update(head=J[-3]["hash"], records_before_end=len(J) - 2)
    out.append(json.dumps(a, sort_keys=True))
W["anchors.jsonl"] = ("\n".join(out) + "\n").encode()
r = run(W)
check("an anchor one record short (N and the head of record N) is caught",
      not r["ok"] and any("records" in p for p in r["logs"]["journal"]["problems"]))

W = copy.deepcopy(W0); k = "live/%s/reconcile.json" % DAY
rc = json.loads(W[k]); rc["day"] = "2026-12-17"; W[k] = json.dumps(rc).encode()
r = run(W)
check("a reconcile for another day is shown to disagree", not r["doors"]["office"]["reconcile_agrees"] and not r["ok"])

J, Wr = logrecs(W0, "journal"), logrecs(W0, "witness")
J[0] = {"class": "EPOCH_START", "day": DAY, "producer": "octa-edge", "policy_digest": "ab" * 32, "started_at": 1}
prev = None
for i, x in enumerate(J):
    x.pop("hash", None)
    if x.get("class") == "END":
        x["head"] = prev
    x["hash"] = hashlib.sha256(("ab" * 32).encode()).hexdigest() if i == 0 else hashlib.sha256(prev.encode() + rd.canon(x)).hexdigest()
    prev = x["hash"]
v1 = rd.read(dump(J), dump(Wr), door="office", day=DAY)
J[0]["day"] = "2026-12-17"
v1b = rd.read(dump(J), dump(Wr), door="office", day=DAY)
check("octa-chain.v1: the reader says the day is not bound by the chain, and still reads the day the record names",
      v1["day_bound_by_chain"] is False and not v1["journal_problems"] and any("day" in p for p in v1b["journal_problems"]))
check("octa-chain.v2: the day is bound by the chain", rd.read(W0["live/%s/journal.jsonl" % DAY], W0["live/%s/witness.jsonl" % DAY],
                                                             door="office", day=DAY)["day_bound_by_chain"] is True)

# N for --expect-prefix-head. The first run on the author's own days (2026-12-18 and 12-19) came out L0 on all eight
# logs: the row passed records_before_end as N, and conformance.py counts the body, which leaves out the first record
# when the chain is rooted in it. The stand-in counted lines, so the made-up day hid the same mistake. These hold both.
r = run(W0)
check("N is the records before END less the root record, for every log (root kind canonical_first_record)",
      all(L["n_checked"] == L["records_before_end"] - 1 and L["root_kind"] == "canonical_first_record" for L in r["logs"].values()))
with tempfile.TemporaryDirectory() as td:
    ck, adp, lg = (os.path.join(td, x) for x in ("conformance.py", "a.json", "journal.jsonl"))
    open(ck, "w", encoding="utf-8", newline="\n").write(STANDIN); open(adp, "wb").write(ADAPTER["journal"]); open(lg, "wb").write(W0["live/%s/journal.jsonl" % DAY])
    recs = [json.loads(x) for x in W0["live/%s/journal.jsonl" % DAY].decode().splitlines()]
    head, rbe = recs[-1]["head"], len(recs) - 1
    _, wrong, _ = ov.check(sys.executable, ck, adp, lg, "%s@%d" % (head, rbe))
    _, right, _ = ov.check(sys.executable, ck, adp, lg, "%s@%d" % (head, rbe - 1))
    check("the stand-in counts as the checker does: N = records before END comes out L0 (the first run's mistake), N - 1 L4",
          LV._level(wrong, "structural_level") == 0 and LV._level(right, "structural_level") == 4)

other = {log: made_adapter("made-up " + log, "fixed") for log in ADAPTER}
W = copy.deepcopy(W0)
for log in other:
    k = "live/%s/%s.grade.json" % (DAY, log); g = json.loads(W[k]); g["adapter_sha256"] = sha(other[log]); W[k] = json.dumps(g).encode()
pin2 = dict(PIN, adapters={sha(other[log]): (log + ".json",) + PIN["adapters"][sha(ADAPTER[log])][1:] for log in other})
r = ov.run(day=DAY, get=getter(W, adapters=other), pin=pin2)
check("an adapter whose root is not the first record: N is the records before END, and the day is ok",
      r["ok"] and all(L["n_checked"] == L["records_before_end"] for L in r["logs"].values()))

bad = dict(ADAPTER, journal=json.dumps({"name": "no root kind", "integrity": {"mechanism": "sha256-chain-canonical"}}).encode())
W = copy.deepcopy(W0); k = "live/%s/journal.grade.json" % DAY
g = json.loads(W[k]); g["adapter_sha256"] = sha(bad["journal"]); W[k] = json.dumps(g).encode()
pin3 = dict(PIN, adapters=dict(PIN["adapters"], **{sha(bad["journal"]): ("journal.json", "journal", "office")}))
r = ov.run(day=DAY, get=getter(W, adapters=bad), pin=pin3)
check("an adapter whose root kind cannot be read is a row not run, with the reason", r["status"] == "not_run" and "root.kind" in r["reason"])

W = copy.deepcopy(W0)
out = []
for ln in W["anchors.jsonl"].decode().splitlines():
    a = json.loads(ln)
    if a["log"] == "site-witness":
        a["records_before_end"] = 1
    out.append(json.dumps(a, sort_keys=True))
W["anchors.jsonl"] = ("\n".join(out) + "\n").encode()
r = run(W)
check("an anchor that leaves no record in the counted body is a row not run, not a silent count", r["status"] == "not_run" and "leaves 0" in r["reason"])

# step 9: the author's pairing (reconcile_pairs_day.py, pinned apart), beside the reader
r = run(W0)
check("pairs: on the clean day the author's pairing agrees with the reader at both doors and is his committed file, byte for byte",
      r["ok"] and all(D["pairs"]["agrees_with_reader"] and D["pairs"]["stated_agrees"] is True and D["pairs"]["verdict"] == "consistent"
                      for D in r["doors"].values()))
check("pairs: it paired every decision (7 at the office, 4 at the site), with the clock as the reader counts it",
      r["doors"]["office"]["pairs"]["paired"] == 7 and r["doors"]["site"]["pairs"]["paired"] == 4
      and r["doors"]["office"]["pairs"]["clock"] == {"max_lag_s": 0, "witness_earlier": 0})
check("pairs: the pin of step 9 is in the row, apart from the checker's", r["pin"]["pairs"]["commit"] == "d" * 40
      and r["pin"]["commit"] == "c" * 40 and r["pin"]["pairs"]["tool_sha256"] == sha(PAIRS_TOOL.encode()))
check("pairs: the summary names the pairing", "the author's pairing agrees; his committed file agrees" in ov.summary(r))

W = copy.deepcopy(W0)
for door in ("office", "site"):
    del W["live/%s/%s" % (DAY, ov.PAIRS_STATED[door])]
r = run(W)
check("pairs: a day the author has not paired yet is ok and says so (not stated, not a fault)",
      r["ok"] and all(D["pairs"]["stated"] is None and D["pairs"]["stated_agrees"] is None and D["pairs"]["published"] is None
                      for D in r["doors"].values())
      and "his pairs file not committed" in ov.summary(r))

W = copy.deepcopy(W0); k = "live/%s/site-pairs.json" % DAY
pj = json.loads(W[k]); pj["paired"] += 1
W[k] = (json.dumps(pj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
r = run(W)
check("pairs: a committed site-pairs.json that is not what his own tool writes on the anchored logs is caught",
      not r["ok"] and r["doors"]["site"]["pairs"]["stated_agrees"] is False and r["doors"]["site"]["consistent"]
      and r["doors"]["site"]["pairs"]["published"]["fields_differ"] == ["paired"]
      and not r["doors"]["site"]["pairs"]["published"]["agrees_with_reader"])

r = run(W0, tool=PAIRS_TOOL.encode() + b"\n# changed\n")
check("pairs: a reconcile_pairs_day.py that is not the pinned one is a row not run",
      r["status"] == "not_run" and "reconcile_pairs_day.py is not the pinned one" in r["reason"])
r = run(W0, lib=None)
check("pairs: a reconcile_day.py that cannot be fetched is a row not run", r["status"] == "not_run" and "reconcile_day.py" in r["reason"])

W = copy.deepcopy(W0); k = "live/%s/witness.jsonl" % DAY
recs = [json.loads(x) for x in W[k].decode().splitlines()]
del recs[3]
W[k] = dump(chained(recs)); reanchor(W, "witness")
r = run(W)
Po = r["doors"]["office"]["pairs"]
check("pairs: a witness record removed (its sequence now has a gap): the author's tool cannot pair (exit 2), the reader finds a "
      "decision not witnessed, and the two agree that the door is not consistent",
      not r["ok"] and Po["exit"] == 2 and Po["agrees_with_reader"] and "stderr_tail" in Po)
W = copy.deepcopy(W0); k = "live/%s/witness.jsonl" % DAY
recs = [json.loads(x) for x in W[k].decode().splitlines()]
del recs[3]
for i, x in enumerate([x for x in recs if x.get("class") == "REQUEST"]):
    x["seq"] = i
W[k] = dump(chained(recs)); reanchor(W, "witness")
r = run(W)
Po = r["doors"]["office"]["pairs"]
check("pairs: a witness record removed and the rest renumbered: the author's pairing and the reader both find decision 1 not witnessed, and agree",
      not r["ok"] and Po["verdict"] == "divergent" and Po["exit"] == 1 and Po["claimed_not_witnessed"] == 1 and Po["agrees_with_reader"]
      and r["doors"]["office"]["decisions_not_witnessed"] == [1])

liar = PAIRS_TOOL.replace("ok = not cnw and not wnc and not mm", "ok = True; cnw = wnc = mm = []")
pin_l = dict(PIN, pairs=dict(PIN["pairs"], tool=dict(PIN["pairs"]["tool"], sha256=sha(liar.encode()))))
r = ov.run(day=DAY, get=getter(W, tool=liar.encode()), pin=pin_l)
check("pairs: a pairing that says consistent where the reader finds a decision not witnessed is shown to disagree",
      not r["ok"] and not r["doors"]["office"]["pairs"]["agrees_with_reader"])

W = copy.deepcopy(W0)
J, Wr = logrecs(W, "journal"), logrecs(W, "witness")
J[3]["at"] += 2
W["live/%s/journal.jsonl" % DAY] = b""   # placeholder, replaced below
publish(W, "journal", J); restate(W, "office")
_, W["live/%s/pairs.json" % DAY] = pair_with(PAIRS_TOOL.encode(), PAIRS_LIB.encode(), "office", W["live/%s/journal.jsonl" % DAY], dump(Wr))
r = run(W)
check("pairs: a witness that recorded before the journal (clock 2 s earlier) is counted the same by both: witness_earlier 1",
      r["doors"]["office"]["pairs"]["clock"]["witness_earlier"] == 1 and r["doors"]["office"]["pairs"]["agrees_with_reader"] and r["ok"])

W = copy.deepcopy(W0)
Wr = logrecs(W, "witness")
[x for x in Wr if x.get("decision_seq") == 2][0]["reason"] = "not the journal's"
publish(W, "witness", Wr); restate(W, "office")
r = run(W)
check("pairs: a field the reader leaves to each log (reason) but the author compares splits them, and the row says so",
      r["doors"]["office"]["consistent"] and not r["doors"]["office"]["pairs"]["agrees_with_reader"] and not r["ok"]
      and "DISAGREES (divergent" in ov.summary(r))

# the board's keeping of step 9 (board.json, history.json, BOARD.md)
r = run(W0)
h = ov.history_row(DAY, ov.board_row(r)); md = "\n".join(ov.to_md(ov.board_row(r), [h]))
check("pairs on the board: board.json keeps the pairing, history keeps it in a few words, BOARD.md names it per door",
      ov.board_row(r)["doors"]["site"]["pairs"]["paired"] == 4 and h["doors"]["office"]["pairs"] == "agrees; his committed file agrees"
      and "the author's pairing (`reconcile_pairs_day.py`, vlc-1 `dddddddd`) agrees; his committed file agrees." in md)
W = copy.deepcopy(W0); k = "live/%s/site-pairs.json" % DAY
pj = json.loads(W[k]); pj["paired"] += 1
W[k] = (json.dumps(pj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
r = run(W); md = "\n".join(ov.to_md(ov.board_row(r)))
check("pairs on the board: a committed file that is not his tool's output is in bold on BOARD.md",
      "**agrees; his committed file DISAGREES with the reader and is NOT what the pinned tool writes (paired)**" in md)
r = ov.run(day=DAY, get=getter(W0), pin=dict((k, v) for k, v in PIN.items() if k != "pairs"))
check("pairs on the board: a row with no step 9 (a pin without pairs) keeps the old lines", r["ok"]
      and ov.history_row(DAY, r)["doors"]["office"]["pairs"] is None and "pairing (`" not in "\n".join(ov.to_md(r)))

# step 10: his committed pairs.json and site-pairs.json, read on their own, beside the reader and beside the pinned tool
def pub(W, door, edit=None, raw=None):
    k = "live/%s/%s" % (DAY, ov.PAIRS_STATED[door])
    if raw is not None:
        W[k] = raw
        return
    pj = json.loads(W[k]); edit(pj)
    W[k] = (json.dumps(pj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()

r = run(W0)
Q = {d: D["pairs"]["published"] for d, D in r["doors"].items()}
check("published: on the clean day both committed files agree with the reader and the pinned tool, byte for byte, and the row keeps their sha256",
      r["ok"] and all(q["agrees_with_reader"] and q["agrees_with_tool"] and q["same_bytes"] and q["fields_extra"] == []
                      for q in Q.values())
      and Q["office"]["sha256"] == sha(W0["live/%s/pairs.json" % DAY]) and Q["site"]["sha256"] == sha(W0["live/%s/site-pairs.json" % DAY]))

W = copy.deepcopy(W0)
W["live/%s/pairs.json" % DAY] = (json.dumps(json.loads(W0["live/%s/pairs.json" % DAY]), indent=2) + "\n").encode()
r = run(W)
q = r["doors"]["office"]["pairs"]["published"]
check("published: the same content written another way (indented) is ok and is said to be not byte for byte",
      r["ok"] and q["agrees_with_reader"] and q["agrees_with_tool"] and not q["same_bytes"]
      and r["doors"]["office"]["pairs"]["stated_agrees"] is False and "his committed file agrees (not byte for byte)" in ov.summary(r))

W = copy.deepcopy(W0); pub(W, "site", lambda pj: pj.update(tool_commit="e" * 40))
r = run(W)
q = r["doors"]["site"]["pairs"]["published"]
check("published: a field a later tool of his writes as well is ok, named, and not a fault",
      r["ok"] and q["fields_extra"] == ["tool_commit"] and "not byte for byte: he writes tool_commit too" in ov.summary(r))

W = copy.deepcopy(W0); pub(W, "office", lambda pj: pj.pop("clock"))
r = run(W)
q = r["doors"]["office"]["pairs"]["published"]
check("published: a file that leaves out a field the pinned tool writes (clock) is caught",
      not r["ok"] and q["fields_missing"] == ["clock"] and not q["agrees_with_tool"] and r["doors"]["office"]["pairs"]["agrees_with_reader"])

W = copy.deepcopy(W0); pub(W, "office", lambda pj: pj.update(not_compared=sorted(pj["not_compared"] + ["reason"])))
r = run(W)
q = r["doors"]["office"]["pairs"]["published"]
check("published: a file written by a tool that compares otherwise (not_compared changed) is shown, not passed",
      not r["ok"] and q["fields_differ"] == ["not_compared"] and q["agrees_with_reader"] and not q["agrees_with_tool"])

W = copy.deepcopy(W0)
pub(W, "office", lambda pj: pj.update(verdict="divergent", claimed_not_witnessed=[{"decision_seq": 2, "why": "not witnessed"}]))
r = run(W)
q = r["doors"]["office"]["pairs"]["published"]
check("published: a file that says decision 2 was not witnessed, where the reader and his tool pair every decision, is caught",
      not r["ok"] and q["verdict"] == "divergent" and not q["agrees_with_reader"] and not q["agrees_with_tool"]
      and r["doors"]["office"]["pairs"]["agrees_with_reader"] and "his committed file DISAGREES with the reader" in ov.summary(r))

W = copy.deepcopy(W0); k = "live/%s/witness.jsonl" % DAY
recs = [json.loads(x) for x in W[k].decode().splitlines()]
del recs[3]
for i, x in enumerate([x for x in recs if x.get("class") == "REQUEST"]):
    x["seq"] = i
W[k] = dump(chained(recs)); reanchor(W, "witness")
r = run(W)          # pairs.json is still the clean day's: it says consistent where both readers find decision 1 not witnessed
q = r["doors"]["office"]["pairs"]["published"]
check("published: a committed file that says consistent on a day both readers find a decision not witnessed is caught twice",
      not r["ok"] and q["verdict"] == "consistent" and not q["agrees_with_reader"] and not q["agrees_with_tool"]
      and r["doors"]["office"]["pairs"]["agrees_with_reader"])

W = copy.deepcopy(W0); pub(W, "site", raw=b"<html>not json</html>\n")
r = run(W)
q = r["doors"]["site"]["pairs"]["published"]
check("published: a committed file that is not JSON is caught and said to be unreadable",
      not r["ok"] and not q["agrees_with_reader"] and not q["agrees_with_tool"] and "(unreadable)" in ov.summary(r))

W = copy.deepcopy(W0); del W["live/%s/site-pairs.json" % DAY]
r = run(W)
check("published: one door paired and the other not yet: the paired one is read, the other is not stated, and the row is ok",
      r["ok"] and r["doors"]["office"]["pairs"]["published"]["agrees_with_reader"] and r["doors"]["site"]["pairs"]["published"] is None)

W = copy.deepcopy(W0)
W["live/%s/pairs.json" % DAY] = (json.dumps(json.loads(W0["live/%s/pairs.json" % DAY]), indent=2) + "\n").encode()
pub(W, "site", lambda pj: pj.update(paired=pj["paired"] + 1))
r = run(W); h = ov.history_row(DAY, ov.board_row(r)); md = "\n".join(ov.to_md(ov.board_row(r), [h]))
check("published on the board: not byte for byte is plain, a file that disagrees is in bold, and history keeps both",
      "vlc-1 `dddddddd`) agrees; his committed file agrees (not byte for byte)." in md
      and "**agrees; his committed file DISAGREES with the reader and is NOT what the pinned tool writes (paired)**" in md
      and h["doors"]["office"]["pairs"] == "agrees; his committed file agrees (not byte for byte)" and not h["ok"])

# ---- step 2b: the author's own record of days a log did not exist (absent.jsonl) ----
# His real lines, as read from live-anchors on 2026-12-23 (absent.jsonl whole, and anchors.jsonl's lines for 2026-12-20 and
# 2026-12-21): on 12-20 the site door's two logs are absent and the office's are anchored; on 12-21 all four are anchored.
REAL_ABSENT = (
    b'{"checked_at": 1797421053, "day": "2026-12-15", "log": "site-journal", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/journal/site/2026-12-15.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797421053, "day": "2026-12-15", "log": "site-witness", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/witness/site/2026-12-15.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797425985, "day": "2026-12-14", "log": "journal", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/journal/2026-12-14.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797425985, "day": "2026-12-14", "log": "witness", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/witness/2026-12-14.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797837248, "day": "2026-12-20", "log": "site-journal", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/journal/site/2026-12-20.jsonl", "witness_http": 404}\n'
    b'{"checked_at": 1797837248, "day": "2026-12-20", "log": "site-witness", "meaning": "the witness reported no such day at checked_at; not signed by the witness", "url": "https://octa-witness.moorematthew131.workers.dev/v1/witness/site/2026-12-20.jsonl", "witness_http": 404}\n'
)
REAL_ANCHORS_1220 = (
    b'{"attested": 5, "day": "2026-12-20", "events": 10, "export_sha256": "d9d5f07a3818760a63d981ddf85abe6ca1e9b886ae0561fab4ee836a9c61ab2f", "head": "8c1993006820cade6c9f47ff036b7e59f6c93b82c5bb4e61374f89bb3afdfbf2", "log": "journal", "records_before_end": 12, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-20", "events": 10, "export_sha256": "789d57b6ce7253739dc99222c6dd12b6814a16b6a01d856d51a67c39d8d6460b", "head": "2c5444359ac5ee29de1f810803f74e716a8166f6a6dab39fb1d5a5e40e218bc9", "log": "witness", "records_before_end": 12, "structural": 4}\n'
    b'{"attested": 3, "day": "2026-12-20", "events": 4, "export_sha256": "23ec90669f1c2e990f657a78b4aadbee8eba0f7854a2668fe02b76d924b14ece", "head": "b93fc43e0dc51def23a63f188dd986ec93a9906725314a8f2f440124268f048b", "log": "egress", "records_before_end": 6, "structural": 4}\n'
    b'{"attested": 3, "day": "2026-12-20", "events": 1, "export_sha256": "15f11d9798b4ecea599fe5ff652e7b2056bf4a9bbc412d0f79a3ce39773cd608", "head": "d33346596126f2cbbe214e5b5f16d3dd9a26904c747940c6c763ffb747ffede6", "log": "botgate", "records_before_end": 3, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-20", "events": 4, "export_sha256": "67bb402eb2592419b1ee55785d50ebedfb5b9e2b1e648ea21f1add9cdc33d06c", "head": "2120d3c0ba2828939ef49d8210e1f974e38ba21043dc6ebb131a60f82c0a4391", "log": "egress-witness", "reconcile": "consistent", "records_before_end": 6, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-20", "events": 1, "export_sha256": "c63dd5d58beeef2e4ca9fb94e3740b637e18b091f27b2447209b9e62c3a93e73", "head": "87907196bae7d10c15215c0aaecd250559706d4490c797ba62e0af182e64f060", "log": "notary-botgate", "reconcile": "consistent", "records_before_end": 3, "structural": 4}\n'
)
REAL_ANCHORS_1221 = (
    b'{"attested": 5, "day": "2026-12-21", "events": 43, "export_sha256": "5714df7b755807efe36d826b48d36b846411c7f5593ddc3d5d78d8f6bb1105e5", "head": "e2ace63077b262ffa3fe6ef993c70a77334e40e92947d5632ce933ab9d0750ac", "log": "journal", "records_before_end": 45, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-21", "events": 43, "export_sha256": "cbd5674de0cce790f50b15177645449ea867b56d89bcfb99015d9b5dac721300", "head": "a1f0ba70626c662dd4cc3f71813d815d210a812774b3606b108907e910edae5c", "log": "witness", "records_before_end": 45, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-21", "events": 4, "export_sha256": "f2f54b10d8aff57005c7e55deec58e7630e29351487544251943e137f8ff83b0", "head": "ab66cb3c23c464f49c1aa0ccc872b780cff497949216ac82fb9dfef07e0aafd9", "log": "site-journal", "records_before_end": 6, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-21", "events": 4, "export_sha256": "dd0d58a4780fd4557a7defe72b5200508523c45a5621a41adab24c661e404d16", "head": "05ee27d18800c5538df81508709d33581ca1367316d3b6bb56fb3fdec1508d88", "log": "site-witness", "records_before_end": 6, "structural": 4}\n'
    b'{"attested": 3, "day": "2026-12-21", "events": 8, "export_sha256": "3206d5e708508420df5334db524893236e69c817bf6aa22e9bbe6c5d03d203da", "head": "635462d4281cf03cbb0c0a73bffc1d2e88aaf63bf26be3d9cf05e4f1deb43bc7", "log": "egress", "records_before_end": 10, "structural": 4}\n'
    b'{"attested": 3, "day": "2026-12-21", "events": 2, "export_sha256": "b8ab52347ed8d4253d43610c4825dd4c507813f55fb08ecc0cddcdbda238f04f", "head": "64b965616d96e12cdad816e9b4345d3d72066af7213291cba742b824eae96e59", "log": "botgate", "records_before_end": 4, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-21", "events": 8, "export_sha256": "7060930b53f5dd7582839f799cb3b9fcc9fa4594a76ecafa34e86a216800e0bd", "head": "f43a87ea0570ba2645c7ba960839d86aebaf78df606e7ae9b855edd97712c018", "log": "egress-witness", "reconcile": "consistent", "records_before_end": 10, "structural": 4}\n'
    b'{"attested": 5, "day": "2026-12-21", "events": 2, "export_sha256": "d7558ec6d26ef99a0682e913dac3a0da8baeeb10ba0a64d73745f00ef6ccf78e", "head": "44c5d7df3c2d109ea86b63d97ce83660d32e908b218f743895d380fabfdccbde", "log": "notary-botgate", "reconcile": "consistent", "records_before_end": 4, "structural": 4}\n'
)

ab, probs = ov.absent_lines(REAL_ABSENT, "2026-12-20")
check("absent, his real lines: on 2026-12-20 the site journal and witness, each with the sha256 of its own line, and nothing else",
      sorted(ab) == ["site-journal", "site-witness"] and not probs
      and ab["site-journal"][1] == "d8ac0b54ae146275d1b259b753eb6126946bd3f015d24af3e0a327cc7405fcf0"
      and ab["site-witness"][1] == "accf7abc4862ae1a7a21fba5d14f03cb77f4d5470465643ffa040d5033bbb048")
gone, probs = ov.absent_doors(ab, ov.anchored(REAL_ANCHORS_1220, "2026-12-20")[0], "2026-12-20")
check("absent, his real lines: 2026-12-20 leaves the site door ungraded with both lines, 404 and checked_at 1797837248, and no finding",
      list(gone) == ["site"] and gone["site"]["both"] and not probs
      and all(x["witness_http"] == 404 and x["checked_at"] == 1797837248 for x in gone["site"]["logs"].values()))
ab21 = ov.absent_lines(REAL_ABSENT, "2026-12-21")[0]
check("absent, his real lines: 2026-12-21 names no log, and all four logs are anchored",
      ab21 == {} and ov.absent_doors(ab21, ov.anchored(REAL_ANCHORS_1221, "2026-12-21")[0], "2026-12-21") == ({}, [])
      and sorted(set(ov.anchored(REAL_ANCHORS_1221, "2026-12-21")[0]) & {"journal", "witness", "site-journal", "site-witness"})
      == ["journal", "site-journal", "site-witness", "witness"])
ab14, probs = ov.absent_lines(REAL_ABSENT, "2026-12-14")
check("absent, his real lines: on 2026-12-14 it was the office door", sorted(ab14) == ["journal", "witness"] and not probs)


def absent_line(log, day=DAY, **over):
    """a line in the author's form (as his real ones), for a log of the made-up day"""
    a = {"checked_at": 1797700000, "day": day, "log": log,
         "meaning": "the witness reported no such day at checked_at; not signed by the witness",
         "url": "https://octa-witness.example/v1/%s/%s.jsonl" % (log, day), "witness_http": 404}
    a.update(over)
    return (json.dumps(a, sort_keys=True) + "\n").encode()


def set_absent(W, *lines):
    W["absent.jsonl"] = ABSENT_OTHER_DAYS + b"".join(lines)


def drop_door(W, door, anchors=True, files=True):
    """a door whose logs did not exist that day: neither anchored nor committed (each can be kept, to plant a fault)"""
    jl, wl, rec = {d[0]: d[1:] for d in ov.DOORS}[door]
    if files:
        for log in (jl, wl):
            del W["live/%s/%s.jsonl" % (DAY, log)], W["live/%s/%s.grade.json" % (DAY, log)]
        del W["live/%s/%s" % (DAY, rec)], W["live/%s/%s" % (DAY, ov.PAIRS_STATED[door])]
    if anchors:
        W["anchors.jsonl"] = b"".join(l + b"\n" for l in W["anchors.jsonl"].split(b"\n")
                                      if l and json.loads(l)["log"] not in (jl, wl))


W = copy.deepcopy(W0); drop_door(W, "site"); set_absent(W, absent_line("site-journal"), absent_line("site-witness"))
r = run(W); br = ov.board_row(r); h = ov.history_row(DAY, br); md = "\n".join(ov.to_md(br, [h]))
check("absent: a site door the author records as absent is not graded, and the office door is, and is ok",
      r["status"] == "ran" and r["ok"] and list(r["doors"]) == ["office"] and sorted(r["logs"]) == ["journal", "witness"]
      and list(r["doors_absent"]) == ["site"] and r["doors_absent"]["site"]["both"] and not r["absent"]["problems"])
check("absent: the row keeps each line's sha256 and checked_at, and the sha256 of absent.jsonl",
      r["doors_absent"]["site"]["logs"]["site-journal"]["line_sha256"] == sha(absent_line("site-journal").rstrip(b"\n"))
      and r["doors_absent"]["site"]["logs"]["site-witness"]["checked_at"] == 1797700000
      and r["absent"]["sha256"] == sha(W["absent.jsonl"]))
check("absent: the summary says it as the author's record, and never a plain ok",
      "site: %s, by the author's own record (absent.jsonl, checked_at 1797700000); not graded and not counted" % ov.ABSENT_SAYS in ov.summary(r)
      and ov.summary(r).endswith("; ok at the office door only; site not graded"))
check("absent: BOARD.md says every step held at the office door, the site door not graded, in the author's words, and history too",
      "**every step held at the office door; the site door was not graded**" in md
      and "- site: the witness reported no such day, by the author's own record" in md
      and "%s ok at the office door only (site: the witness reported no such day)" % DAY in md
      and h["doors_absent"] == ["site"] and list(h["doors"]) == ["office"] and h["ok"])
check("absent: the row is plain JSON that keep_board can hold (no link, a finite number)", bool(json.dumps(br, allow_nan=False))
      and "https://" not in json.dumps(br["doors_absent"]))

W = copy.deepcopy(W0); drop_door(W, "office"); set_absent(W, absent_line("journal"), absent_line("witness"))
r = run(W)
check("absent: the office door absent and the site graded: ok at the site door only, no beacon asked of a journal not read",
      r["ok"] and list(r["doors"]) == ["site"] and ov.summary(r).endswith("ok at the site door only; office not graded")
      and "beacon" not in r)

W = copy.deepcopy(W0); drop_door(W, "site"); set_absent(W, absent_line("site-journal"))
r = run(W)
check("absent: only one log of a door named (the site journal, not its witness) is a finding, and the door is not graded",
      r["status"] == "ran" and not r["ok"] and list(r["doors"]) == ["office"] and not r["doors_absent"]["site"]["both"]
      and any("not site-witness: one log of the site door absent" in p for p in r["absent"]["problems"])
      and "only site-journal is in the author's absent.jsonl (a finding)" in ov.summary(r) and ov.summary(r).endswith("NOT ok"))

W = copy.deepcopy(W0); set_absent(W, absent_line("site-journal"), absent_line("site-witness"))
r = run(W)
check("absent: a door named absent that is also anchored and committed is a finding, twice for each log",
      r["status"] == "ran" and not r["ok"] and sum("in absent.jsonl and in anchors.jsonl" in p for p in r["absent"]["problems"]) == 2
      and sum("is committed" in p for p in r["absent"]["problems"]) == 2)

W = copy.deepcopy(W0); drop_door(W, "site", files=False); set_absent(W, absent_line("site-journal"), absent_line("site-witness"))
r = run(W)
check("absent: named absent and not anchored, but its files committed under live/<day>/: a finding",
      not r["ok"] and sum("is committed" in p for p in r["absent"]["problems"]) == 2
      and not any("anchors.jsonl" in p for p in r["absent"]["problems"]))

W = copy.deepcopy(W0); drop_door(W, "site")
set_absent(W, absent_line("site-journal"), absent_line("site-witness"), absent_line("site-witness", checked_at=1797700999))
r = run(W)
check("absent: two different lines for one log on the day are a finding",
      not r["ok"] and any("two different lines for site-witness" in p for p in r["absent"]["problems"]))

W = copy.deepcopy(W0); drop_door(W, "site")
set_absent(W, absent_line("site-journal"), absent_line("site-witness"), absent_line("site-witness"))
check("absent: the same line twice is one line, not a finding", run(W)["ok"])

for http in (500, 200, None):
    W = copy.deepcopy(W0); drop_door(W, "site")
    set_absent(W, absent_line("site-journal"), absent_line("site-witness", witness_http=http))
    r = run(W)
    check("absent: a line whose witness_http is %r, not 404, is a finding" % http,
          not r["ok"] and any("witness_http %r, not 404" % http in p for p in r["absent"]["problems"]))

W = copy.deepcopy(W0); drop_door(W, "site"); set_absent(W, absent_line("site-journal"), absent_line("site-witness", checked_at="soon"))
check("absent: a line with no checked_at time is a finding", any("no checked_at" in p for p in run(W)["absent"]["problems"]))

W = copy.deepcopy(W0); drop_door(W, "site"); drop_door(W, "office")
set_absent(W, *[absent_line(x) for x in ("journal", "witness", "site-journal", "site-witness")])
r = run(W)
check("absent: both doors absent is a row not run, said as the author's record, and the row keeps what he said",
      r["status"] == "not_run" and "absent.jsonl names both front doors" in r["reason"] and ov.ABSENT_SAYS in r["reason"]
      and sorted(r["doors_absent"]) == ["office", "site"])

W = copy.deepcopy(W0); del W["absent.jsonl"]
r = run(W)
check("absent: an absent.jsonl that cannot be read is a row not run, not a day without absences",
      r["status"] == "not_run" and "absent.jsonl answered HTTP 404" in r["reason"])


def down_only(files, url_down):
    g = getter(files)
    def get(url, limit):
        if url == url_down:
            raise LV.NetError("down")
        return g(url, limit)
    return get


r = ov.run(day=DAY, get=down_only(W0, ov.ABSENT_URL), pin=PIN)
check("absent: absent.jsonl not reachable is a row not run", r["status"] == "not_run" and "absent.jsonl could not be fetched" in r["reason"])
W = copy.deepcopy(W0); drop_door(W, "site"); set_absent(W, absent_line("site-journal"), absent_line("site-witness"))
r = ov.run(day=DAY, get=down_only(W, ov.RAW + "live-anchors/live/%s/site-witness.jsonl" % DAY), pin=PIN)
check("absent: when it cannot be asked whether a named log is committed, the row is not run", r["status"] == "not_run"
      and "site-witness.jsonl could not be asked for" in r["reason"])

W = copy.deepcopy(W0); W["absent.jsonl"] = ABSENT_OTHER_DAYS + b"{not json\n"
r = run(W)
check("absent: a line of absent.jsonl that is not JSON is a finding (it could hide a door)", r["status"] == "ran" and not r["ok"]
      and r["absent"]["problems"] == ["absent.jsonl line 3 is not JSON"] and "absent.jsonl: absent.jsonl line 3 is not JSON" in ov.summary(r))

W = copy.deepcopy(W0); drop_door(W, "site")
r = run(W)
check("absent: a door neither anchored nor named in absent.jsonl is still not anchored yet, as before",
      r["status"] == "not_run" and "site-journal, site-witness is not anchored yet" in r["reason"])

W = copy.deepcopy(W0); set_absent(W, absent_line("site-journal", day="2026-12-17"), absent_line("site-witness", day="2026-12-17"))
check("absent: lines for another day change nothing", run(W)["ok"] and run(W)["doors_absent"] == {})

nr = ov.history_row(DAY, {"status": "ran", "ok": False, "doors_absent": {"site": {}}, "doors": {"office": {}}})
check("absent in history: a night not ok with a door absent reads NOT ok at the office door only",
      ov._night_word(nr) == "NOT ok at the office door only (site: the witness reported no such day)")


# ---- DROP: the loss a door declares (from 2026-12-22, the site writes a DROP record into both its logs) ----
def with_drop(W, door, lost_j, lost_w):
    """a DROP record before END in the door's journal and witness (None: none in that log), re-chained and re-anchored"""
    jl, wl, rec = {d[0]: d[1:] for d in ov.DOORS}[door]
    for log, n in ((jl, lost_j), (wl, lost_w)):
        recs = logrecs(W, log)
        if n is not None:
            recs.insert(len(recs) - 1, {"class": "DROP", "lost": n, "at": 1797650000})
            recs[-1]["lost_total"] = n if type(n) is int else 0
        publish(W, log, recs)
    restate(W, door)
    for d in ov.DOORS:
        if d[0] == door:
            J, Wt = W["live/%s/%s.jsonl" % (DAY, jl)], W["live/%s/%s.jsonl" % (DAY, wl)]
            _, W["live/%s/%s" % (DAY, ov.PAIRS_STATED[door])] = pair_with(PAIRS_TOOL.encode(), PAIRS_LIB.encode(), door, J, Wt)


W = copy.deepcopy(W0); with_drop(W, "site", 3, 3)
r = run(W); br = ov.board_row(r); h = ov.history_row(DAY, br); md = "\n".join(ov.to_md(br, [h]))
check("DROP: a site day that declares 3 lost in both logs is ok, and says so, unlike a day without",
      r["ok"] and r["doors"]["site"]["drop"]["lost"] == 3 and not r["doors"]["site"]["drop"]["problems"]
      and "the site declared up to 3 lost requests" in ov.summary(r) and "  - the site declared up to 3 lost requests." in md
      and h["doors"]["site"]["lost"] == 3 and h["doors"]["office"]["lost"] is None)
r0 = run(W0)
check("DROP: a day without one has no loss in its row and no such words", r0["doors"]["site"]["drop"]["lost"] is None
      and "declared up to" not in ov.summary(r0) and "declared up to" not in "\n".join(ov.to_md(ov.board_row(r0))))

W = copy.deepcopy(W0); with_drop(W, "site", 3, None)
r = run(W)
check("DROP: a DROP in the journal only is a finding", not r["ok"] and r["doors"]["site"]["drop"]["problems"] == ["a DROP record in the journal only"]
      and "**DROP records that do not agree (a DROP record in the journal only)**" in "\n".join(ov.to_md(ov.board_row(r))))
W = copy.deepcopy(W0); with_drop(W, "site", None, 2)
check("DROP: a DROP in the witness only is a finding", run(W)["doors"]["site"]["drop"]["problems"] == ["a DROP record in the witness only"])
W = copy.deepcopy(W0); with_drop(W, "site", 3, 2)
r = run(W)
check("DROP: counts that do not agree (3 and 2) are a finding", not r["ok"]
      and r["doors"]["site"]["drop"]["problems"] == ["the journal declares 3 lost, the witness 2"] and r["doors"]["site"]["drop"]["lost"] == 3)
for bad in (0, -1, "3", True, 1.0):
    W = copy.deepcopy(W0); with_drop(W, "site", bad, bad)
    r = run(W)
    check("DROP: a count of %r is not a positive integer, a finding (and the row runs)" % (bad,), r["status"] == "ran" and not r["ok"]
          and any("lost is not a positive integer" in p for p in r["doors"]["site"]["drop"]["problems"]))

jr, wr = dump(chained(day_logs(2, "site")[0])), dump(chained(day_logs(2, "site")[1]))
check("DROP: octa_read alone reads a day without DROP as no loss", rd.read(jr, wr, door="site", day=DAY)["drop"]
      == {"journal_records": 0, "witness_records": 0, "journal_lost": 0, "witness_lost": 0, "lost": None, "problems": []})


# ---- an adapter edition added after the pinned commit, read at the commit it names ----
NEWER = "e" * 40
ADAPTER_V5 = made_adapter("made-up site journal, later edition")
PIN5 = copy.deepcopy(PIN)
PIN5["adapters"][sha(ADAPTER_V5)] = ("site-journal-v5.json", "journal", "site", NEWER)


def getter5(files, at=NEWER):
    g = getter(files)
    def get(url, limit):
        if url == ov.RAW + at + "/registry/live/adapters/site-journal-v5.json":
            return 200, ADAPTER_V5
        return g(url, limit)
    return get


W = copy.deepcopy(W0); with_drop(W, "site", 4, 4)
k = "live/%s/site-journal.grade.json" % DAY
g = json.loads(W[k]); g["adapter_sha256"] = sha(ADAPTER_V5); W[k] = json.dumps(g).encode()
r = ov.run(day=DAY, get=getter5(W), pin=PIN5)
check("pin: a DROP day graded with an edition added later is read at that edition's own commit, and is ok",
      r["ok"] and r["logs"]["site-journal"]["adapter"] == "site-journal-v5.json"
      and r["pin"]["adapters_at"] == {"site-journal-v5.json": NEWER})
check("pin: BOARD.md names the edition and the commit it is read at, beside the pinned commit",
      "both pinned at vlc-1 `cccccccc` (`site-journal-v5.json` at `eeeeeeee`), against" in "\n".join(ov.to_md(ov.board_row(r)))
      and "both pinned at vlc-1 `cccccccc`, against" in "\n".join(ov.to_md(ov.board_row(run(W0)))))
r = ov.run(day=DAY, get=getter5(W, at=PIN["commit"]), pin=PIN5)
check("pin: the same edition offered only at the pinned commit is not read from there (a row not run)",
      r["status"] == "not_run" and "site-journal-v5.json answered HTTP 404" in r["reason"])
check("pin: the real pin adds octa-edge-site v5 and octa-witness-site v3 at vlc-1 e528eda, and keeps the 1.4.20-draft checker",
      ov.PIN["adapters"]["51b9d86dc1a63b4586fa661096ed5fa4d7a39fccfcb2ba7587c026a8551c35b2"]
      == ("octa-edge-site.vlc1-adapter.v5.json", "journal", "site", "e528edaa4c74cb9556c452e951c92e78079a8859")
      and ov.PIN["adapters"]["5c4b290a3f50c7d26e2f7afabd028cd99e9c34ae33e8ac82c99dcfc1c04de2f3"]
      == ("octa-witness-site.vlc1-adapter.v3.json", "witness", "site", "e528edaa4c74cb9556c452e951c92e78079a8859")
      and len(ov.PIN["adapters"]) == 12 and ov.PIN["commit"].startswith("ee50625d")
      and ov.PIN["checker"]["sha256"].startswith("8374c95a") and ov.PIN["checker"]["spec"] == "VLC-1 1.4.20-draft")


# ---- a text that reads as another record under the same hash (vlc-1 1.4.22-draft, which its author told us of) ----
def resay(W, old, new, logs=("journal", "witness")):
    """the author publishes each log with one text changed; no hash in it moves, because each is over the record as read"""
    for i, log in enumerate(logs):
        k = "live/%s/%s.jsonl" % (DAY, log)
        assert W[k].count(old) == 1, (log, W[k].count(old))
        W[k] = W[k].replace(old, new[i] if isinstance(new, tuple) else new)
        reanchor(W, log)
    pair_again(W)


def pair_again(W):
    """the author's pairs file for the office as the pinned tool writes it from the logs as they now are"""
    at = "live/%s/" % DAY
    b = pair_with(PAIRS_TOOL.encode(), PAIRS_LIB.encode(), "office", W[at + "journal.jsonl"], W[at + "witness.jsonl"])[1]
    if b is not None:
        W[at + ov.PAIRS_STATED["office"]] = b


def priced(cost):
    """a day whose decision 2 and the request that names it both say what was paid"""
    W = copy.deepcopy(W0)
    for log in ("journal", "witness"):
        recs = logrecs(W, log)
        [x for x in recs if x.get("class") in ("decision", "REQUEST")][2]["paid"] = cost
        publish(W, log, recs)
    restate(W, "office"); pair_again(W)
    return W


W = priced(2.5)
check("strict: a day with an ordinary number is ok", run(W)["ok"])
W = priced(10 ** 400)
check("strict: an integer of 401 digits is kept exactly, and the day is ok", run(W)["ok"])
check("strict: an integer of 640 digits is kept too", run(priced(10 ** 639))["ok"])
r = run(priced(-10 ** 640))
check("strict: a longer one is refused, and the day is not ok", not r["ok"]
      and r["doors"]["office"]["problems"][:1] == ["journal line 5: an integer of more than 640 digits"])
said = set()
for limit in (640, 4300, 0) if hasattr(sys, "set_int_max_str_digits") else ():
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(limit)
    try:
        for n in (640, 641, 4300, 4301):
            try:
                said.add((n, len(rd.canon(rd.loads('{"n":%s}' % ("7" * n))))))
            except ValueError as e:
                said.add((n, str(e)))
    finally:
        sys.set_int_max_str_digits(before)
check("strict: the limit a Python is given changes nothing", len(said) in (0, 4))
W = priced(1e-300)
check("strict: a very small number is a number", run(W)["ok"])

W = priced(float("inf"))
resay(W, b'"paid":Infinity', (b'"paid":1e999', b'"paid":7e400'))
r = run(W)
check("strict: the journal says 1e999 was paid and the witness 7e400, every hash holds, and the day is not ok",
      not r["ok"] and not r["doors"]["office"]["consistent"]
      and r["doors"]["office"]["problems"][:1] == ["journal line 5: a number no double can hold"]
      and any(p == "witness line 5: a number no double can hold" for p in r["doors"]["office"]["problems"])
      and r["doors"]["site"]["consistent"])
W = priced([1, {"x": [float("-inf")]}])
resay(W, b"-Infinity", b"-1e999")
check("strict: the same inside a list in an object in a list", not run(W)["ok"])
W = priced(float("nan"))
check("strict: NaN is not a number of JSON", "journal line 5: NaN is not a number of JSON" in run(W)["doors"]["office"]["problems"])

W = copy.deepcopy(W0)
resay(W, b'"allowed":false,"args_sha256":"%064x"' % 4, b'"allowed":true,"allowed":false,"args_sha256":"%064x"' % 4, logs=("journal",))
r = run(W)
check("strict: a decision that says allowed twice, true and then false, is not read as a refusal",
      not r["ok"] and r["doors"]["office"]["problems"][0] == "journal line 7: a member is named twice")
W = copy.deepcopy(W0)
resay(W, b'"allowed":false,"args_sha256":"%064x"' % 4, b'"\\u0061llowed":true,"allowed":false,"args_sha256":"%064x"' % 4, logs=("witness",))
check("strict: the same with one of the two names written with an escape",
      "witness line 7: a member is named twice" in run(W)["doors"]["office"]["problems"])
W = copy.deepcopy(W0)
resay(W, b'"resource":"file-3"', b'"resource":"file-3\\ud800"', logs=("journal",))
check("strict: half a surrogate pair is said, and the row does not break",
      "journal line 6: half a surrogate pair" in run(W)["doors"]["office"]["problems"])

W = copy.deepcopy(W0)
W["anchors.jsonl"] = W["anchors.jsonl"].replace(b'{"attested": 5, "day"', b'{"attested": 9, "attested": 5, "day"', 1)
r = run(W)
check("strict: an anchor line that says one member twice is not used, and is said", not r.get("ok") and
      ("anchors.jsonl line 1: a member is named twice" in json.dumps(r)))
W = copy.deepcopy(W0)
W["absent.jsonl"] += b'{"day": "%s", "day": "2026-12-01", "log": "journal", "witness_http": 404}\n' % DAY.encode()
r = run(W)
check("strict: a line of absent.jsonl that names two days is a finding", not r["ok"]
      and r["absent"]["problems"] == ["absent.jsonl line 3: a member is named twice"])
for k in ("journal.grade.json", "reconcile.json", ov.PAIRS_STATED["office"]):
    W = copy.deepcopy(W0); k = "live/%s/%s" % (DAY, k)
    W[k] = b'{"day":"2026-01-01",' + W[k].lstrip()[1:].replace(b'"adapter_sha256"', b'"day":"%s","adapter_sha256"' % DAY.encode(), 1)
    r = run(W)
    check("strict: %s with a member named twice does not agree with anything" % k.split("/")[-1], not r["ok"])
q = r["doors"]["office"]["pairs"]["published"]
check("strict: such a pairs file agrees neither with the reader nor with the pinned tool", not q["agrees_with_reader"] and not q["agrees_with_tool"])
check("strict: END, an adapter's root kind and a first record, each read on its own, are not read when a member is named twice",
      ov._last(b'{"class":"END","class":"END","hash":"b","head":"a","records":1}\n') == (None, None, None, None)
      and ov.root_kind(b'{"integrity":{"root":{"kind":"zero","kind":"zero"}}}') is None
      and ov.epoch_start(b'{"class":"EPOCH_START","class":"EPOCH_START"}\n') is None
      and ov.beacon_of(b'{"beacon":{},"beacon":{},"class":"EPOCH_START"}\n') is None)


# ---- which day a run reads when none is given ----
def at(s):
    return ov.day_to_read(datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M").replace(tzinfo=datetime.timezone.utc))


check("day: a run in the evening, at 18:53, 20:41 or 23:55 UTC, reads the day before",
      [at("2026-12-21T" + h) for h in ("18:53", "20:41", "23:55")] == ["2026-12-20"] * 3)
check("day: the same evening's run started late, at 02:24 or 11:59 UTC of the next day, reads the same day",
      [at("2026-12-22T" + h) for h in ("02:24", "11:59")] == ["2026-12-20"] * 2)
check("day: from 12:00 UTC on, the next day's", at("2026-12-22T12:00") == "2026-12-21" and at("2027-01-01T18:53") == "2026-12-31")

print("%d checks failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
