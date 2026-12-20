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
       "adapters": {sha(ADAPTER[log]): (log + ".json", "witness" if log.endswith("witness") else "journal",
                                        "site" if log.startswith("site") else "office") for log in ADAPTER}}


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
    files["anchors.jsonl"] = ("\n".join(json.dumps(a, sort_keys=True) for a in anchors) + "\n").encode()
    return files


def getter(files, checker=STANDIN.encode(), down=False, adapters=None):
    adapters = adapters or ADAPTER
    def get(url, limit):
        if down:
            raise LV.NetError("down")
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
    open(ck, "w").write(STANDIN); open(adp, "wb").write(ADAPTER["journal"]); open(lg, "wb").write(W0["live/%s/journal.jsonl" % DAY])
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

print("%d checks failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
