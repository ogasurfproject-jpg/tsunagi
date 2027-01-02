#!/usr/bin/env python3
"""Offline tests: making a night's board again (rederive.py), the receipts read from attestations
(rederive_receipts.py), and the anchors the keep job accepts (board_anchor.py). Nothing here reaches the network."""
import base64, copy, hashlib, importlib.util, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def load(name):
    spec = importlib.util.spec_from_file_location("t_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RD, RR, BA, BC = load("rederive"), load("rederive_receipts"), load("board_anchor"), load("board_core")
FAILED = []


def t(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond or detail == "" else ": " + str(detail)[-800:]))
    if not cond:
        FAILED.append(name)


board = json.load(open(os.path.join(ROOT, "ops", "tsunagi", "board.json"), encoding="utf-8"))
spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))

# ---- plan: what the night ran, from its board alone
ids, heads = RD.plan(board, spec)
t("plan: one job for every row of the registry", ids == [i["id"] for i in spec["implementations"]])
pinned = [i for i in spec["implementations"] if i.get("repo") and i.get("pin")]
named = [i for i in spec["implementations"] if i.get("repo") and not i.get("pin")
         and isinstance((board["implementations"].get(i["id"]) or {}).get("commit"), str)]
t("plan: a row with a repository runs the commit the night's board names, never a branch head",
  all(heads[i["id"]] == board["implementations"][i["id"]]["commit"] for i in named) and len(named) > 0)
t("plan: a pinned row runs its pin", all(heads[i["id"]] == i["pin"] for i in pinned))
b_err = copy.deepcopy(board)
k = named[0]["id"]
b_err["implementations"][k]["commit"] = None
b_err["implementations"][k]["clone_error"] = "fatal: repository not found"
_, h2 = RD.plan(b_err, spec)
t("plan: a row the night could not clone keeps the night's reason and is not run",
  isinstance(h2[k], dict) and "not run that night: fatal: repository not found" == h2[k]["error"])

# ---- verdict
again = copy.deepcopy(board)
again["measured_at"] = "2031-01-01T00:00:00Z"
for r in again["runs"]:
    r["seconds"] = 12.5
again.pop("ledger_vlc", None); again.pop("differential", None)
v1 = RD.verdict(board, again, "a" * 40, "b" * 40)
v2 = RD.verdict(board, copy.deepcopy(again), "a" * 40, "b" * 40)
t("same night made again twice: the same core both times, verdict same, no mismatch",
  v1["verdict"] == "same" and v1["core"] == v2["core"] == v1["board_core_sha256"] and v1["mismatches"] == [])
t("the result's bytes are the same both times (the attested subject is stable)", RD.result_bytes(v1) == RD.result_bytes(v2))
t("the result carries night, board_commit, tools_commit, board_core_sha256 and core",
  v1["night"] == board["measured_at"][:10] and v1["board_commit"] == "a" * 40 and v1["tools_commit"] == "b" * 40)

# What the first re-derivation met (REDERIVE.md section 1): every answer the same, and four hashes of raw output that
# holds a clock. They are listed apart and change no verdict; under v1 the same night would have been "differs".
clk = copy.deepcopy(again)
FIRST = {"a2aproject-a2a-dotnet|a2a-card-sign-v01/s0-control": "stdout_sha256", "a2aproject-a2a-python|a2a-card-sign-v01/s0-control": "stdout_sha256",
         "poke-nushi-vate-nenrin-s3-crosswalk|vate-nenrin-s3-crosswalk-v0": "report_sha256",
         "poke-nushi-vate-nenrin-s3-crosswalk|vate-nenrin-s3-crosswalk-v0#2": "report_sha256"}
kr = BC._keyed(clk["runs"])
hit = [k for k in FIRST if k in kr and FIRST[k] in kr[k]]
if not hit:   # those rows left the board: any run that printed something will do
    hit = [k for k in kr if "stdout_sha256" in kr[k]][:1]
    FIRST = {hit[0]: "stdout_sha256"}
for k in hit:
    kr[k][FIRST[k]] = "5" * 64
vc = RD.verdict(board, clk, "a" * 40, "b" * 40)
t("other bytes printed by a run, the same answers: same, with no mismatch, and each such output listed apart",
  vc["verdict"] == "same" and vc["core"] == vc["board_core_sha256"] and vc["mismatches"] == [] and vc["outputs_differ_total"] == len(hit)
  and all(x["rederived"] == "5" * 64 for x in vc["outputs_differ"]) and BC.core_sha256(clk, "hs-tsunagi-board-core-v1") != BC.core_sha256(board, "hs-tsunagi-board-core-v1"))
t("...and the summary says so, outside the verdict", "Outside the core, and no part of the verdict" in RD.md(vc) and "Cells that differ" not in RD.md(vc)
  and "Outside the core" not in RD.md(v1))
# On 2026-12-26 the author of the verdict record vectors tagged a newer draft. The night before had no such tag, and its board
# made again said "differs" in two cells, with every answer the same.
tag = copy.deepcopy(again)
two = [r for r in tag["runs"] if isinstance(r.get("per_vector"), dict)][:2]
two[0]["newer_tag"], two[1]["tag_check"] = "draft-x-05 exists", "the repository's tags could not be read: OSError"
vn = RD.verdict(board, tag, "a" * 40, "b" * 40)
t("a tag that came after the night, or tags that cannot be read today: same, and each such note listed apart",
  vn["verdict"] == "same" and vn["core"] == vn["board_core_sha256"] and vn["mismatches"] == []
  and [(x["cell"], x["path"], x["board"], x["rederived"]) for x in vn["notes_differ"]]
  == [("%s|%s" % (r["implementation"], r.get("corpus")), f, None, r[f]) for r, f in zip(two, ("newer_tag", "tag_check"))])
t("...and the summary says so", "Taken from the night, and no part of the verdict" in RD.md(vn) and "Taken from the night" not in RD.md(v1))
had = copy.deepcopy(board)
next(r for r in had["runs"] if r["implementation"] == two[0]["implementation"] and r.get("corpus") == two[0].get("corpus"))["newer_tag"] = "draft-x-04 exists"
vh = RD.verdict(had, again)
t("a note the night had and today does not: same as well, and the core is the night's",
  vh["verdict"] == "same" and vh["core"] == BC.core_sha256(had) != BC.core_sha256(board) and [x["rederived"] for x in vh["notes_differ"]] == [None])
two[0]["per_vector"][sorted(two[0]["per_vector"])[0]]["ok"] = "no"
vm = RD.verdict(board, tag)
t("a note and an answer that differ: differs, and only the answer is a mismatch", vm["verdict"] == "differs" and len(vm["mismatches"]) == 1 and len(vm["notes_differ"]) == 2)
t("the result names the definition of the core it used", v1["core_schema"] == BC.SCHEMA)

one = copy.deepcopy(again)
r0 = [r for r in one["runs"] if isinstance(r.get("per_vector"), dict) and r["per_vector"]][0]
case = sorted(r0["per_vector"])[0]
r0["per_vector"][case]["ok"] = not r0["per_vector"][case].get("ok")
v3 = RD.verdict(board, one)
t("one cell answered otherwise: differs, and that cell is the one mismatch (cell is <implementation id>|<corpus>)",
  v3["verdict"] == "differs" and len(v3["mismatches"]) == 1 and v3["mismatches"][0]["cell"] == "%s|%s" % (r0["implementation"], r0.get("corpus"))
  and v3["mismatches"][0]["path"] == "per_vector.%s.ok" % case)

gone_id = None
for iid, h in board["implementations"].items():
    if isinstance(h.get("commit"), str) and not h.get("clone_error") and not h.get("ours") and any(r["implementation"] == iid for r in board["runs"]):
        gone_id = iid
        break
fp = copy.deepcopy(again)
fp["implementations"][gone_id]["clone_error"] = ("the commit this run resolved %s could not be fetched: fatal: remote error: upload-pack: "
                                                 "not our ref %s" % (board["implementations"][gone_id]["commit"], board["implementations"][gone_id]["commit"]))
for r in fp["runs"]:
    if r["implementation"] == gone_id:
        for k2 in list(r):
            if k2 not in ("implementation", "corpus", "ours", "commit"):
                r.pop(k2)
        r.update({"status": "not run", "passed": False})
fp["summary"]["passed"] -= 1
v4 = RD.verdict(board, fp)
t("a row whose commit was force pushed away: not_re_derivable, named with the reason, and no other cell differs",
  v4["verdict"] == "not_re_derivable" and [x["implementation"] for x in v4["not_re_derivable"]] == [gone_id]
  and "can no longer be fetched" in v4["not_re_derivable"][0]["why"] and v4["mismatches"] == [])
fp2 = copy.deepcopy(fp)
ix = next(n for n, r in enumerate(fp2["runs"]) if r["implementation"] != gone_id and isinstance(r.get("per_vector"), dict) and r["per_vector"])
c2 = sorted(fp2["runs"][ix]["per_vector"])[0]
fp2["runs"][ix]["per_vector"][c2]["ok"] = not fp2["runs"][ix]["per_vector"][c2].get("ok")
v5 = RD.verdict(board, fp2)
t("a force pushed row and another cell that differs: differs, only the other cell listed",
  v5["verdict"] == "differs" and [m["cell"] for m in v5["mismatches"]] == ["%s|%s" % (fp2["runs"][ix]["implementation"], fp2["runs"][ix].get("corpus"))])
cut_b = copy.deepcopy(board); cut_a = copy.deepcopy(again)
ic = next(n for n, r in enumerate(cut_b["runs"]) if not r["ours"] and isinstance(r.get("per_vector"), dict) and r["per_vector"])
rc = cut_b["runs"][ic]
size = len(json.dumps(rc["per_vector"], ensure_ascii=False).encode("utf-8"))
rc["per_vector"] = {"...": RD.CUT % size}
t("an answer the night cut to a note: made again in full, it is cut the same way and agrees", RD.verdict(cut_b, cut_a)["verdict"] == "same")
ra = cut_a["runs"][ic]
ra["per_vector"][sorted(ra["per_vector"])[0]]["extra"] = "x" * 10
t("...and when its bytes differ, the cut note's length differs and the cell is listed", RD.verdict(cut_b, cut_a)["verdict"] == "differs")

# A float or a big integer in a cell is kept as its JSON text, so the result survives actions/attest, which writes the
# predicate again with JSON.stringify (node, as the action does), and the receipt reads the subject's bytes back.
fl = copy.deepcopy(board)
fr = fl["runs"][0]
fr["per_vector"] = {"f-1": {"ok": True, "got": 2.0, "big": 9007199254740993, "tiny": 1e-07, "half": 0.5}}
fl2 = copy.deepcopy(fl)
fl2["runs"][0]["per_vector"]["f-1"].update(got=3.0, big=9007199254740995, tiny=2e-07, half=1.5)
vf = RD.verdict(fl, fl2, "a" * 40, "b" * 40)
rawf = RD.result_bytes(vf)
vals = [m["board"] for m in vf["mismatches"]] + [m["rederived"] for m in vf["mismatches"]]
t("a float or an integer above 2^53 - 1 in a cell is kept as its JSON text in the result",
  vf["verdict"] == "differs" and {"json": "2.0"} in vals and {"json": "9007199254740993"} in vals and {"json": "1e-07"} in vals)
node = shutil.which("node")
if node:
    rt = subprocess.run([node, "-e", "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(JSON.parse(s))))"],
                        input=rawf, capture_output=True)
    back = json.loads(rt.stdout.decode("utf-8"))
    t("...and after JSON.parse and JSON.stringify in node, its canonical bytes are still the subject's",
      rt.returncode == 0 and RD.result_bytes(back) == rawf)
else:
    print("skip the node round trip (no node here)")

# ---- cases of a re-derivation's own (the referee that counts them is run_board.py, tested in fresh_cases_test.py)
def fresh(seed, right=3):
    wrong = [{"case": "fresh-2", "what": "a | b", "want": "fail", "got": "pass"}] if right == 2 else []
    return {"status": "not_run", "reason": "x", "fresh": {"schema": "hs-tsunagi-fresh-v1", "seed": seed, "corpora": [
        {"corpus": "c1", "cases": 3, "cases_sha256": "1" * 64, "all_right": right, "skipped": {"z": "not | cloned", "b": "no time"},
         "rows": [{"implementation": "a", "ours": False, "right": right, "of": 3, "wrong": wrong, "extra": 1}]}]}}


own = dict(copy.deepcopy(again), differential=fresh("5" * 64, 2))
v0, vo = RD.verdict(board, again, "a" * 40, "b" * 40), RD.verdict(board, own, "a" * 40, "b" * 40)
t("own cases: outside the core: the verdict and every other member are what they were",
  {k: x for k, x in vo.items() if k != "fresh"} == v0 and vo["verdict"] == "same" and "fresh" not in v0)
t("own cases: counted over the rows that read them, each wrong answer and each row that did not read them named",
  (vo["fresh"]["cases"], vo["fresh"]["right"], vo["fresh"]["answers"], vo["fresh"]["seed"]) == (3, 2, 3, "5" * 64)
  and vo["fresh"]["rows"] == [{"corpus": "c1", "implementation": "a", "right": 2, "of": 3, "extra": 1, "wrong": fresh("", 2)["fresh"]["corpora"][0]["rows"][0]["wrong"]}]
  and [(x["implementation"], x["why"]) for x in vo["fresh"]["not_read"]] == [("b", "no time"), ("z", "not | cloned")] and "as_the_night" not in vo["fresh"])
m = RD.md(vo)
t("own cases: the summary says them in words", "3 cases that did not exist before this run" in m and "2 of 3 answers are right" in m and "- wrong: a on `c1`, fresh-2 (a ? b): pass, not fail" in m
  and "- not read: z on `c1`: not ? cloned" in m and "did not exist" not in RD.md(v0))
night_f = dict(copy.deepcopy(board), differential=fresh("5" * 64, 2))
va, vb, vc_ = (RD.verdict(night_f, dict(copy.deepcopy(again), differential=f)) for f in (fresh("5" * 64, 2), fresh("5" * 64, 3), fresh("6" * 64, 2)))
t("own cases: with the night's seed it says whether the answers are the night's, with another seed it does not",
  va["fresh"]["as_the_night"] is True and vb["fresh"]["as_the_night"] is False and "as_the_night" not in vc_["fresh"]
  and "answered as it did that night" in RD.md(va) and "is not what it was that night" in RD.md(vb) and "The night's own 3 fresh cases" in RD.md(va))
other = copy.deepcopy(night_f)
other["differential"]["fresh"]["corpora"][0]["skipped"] = {"z": "it could not be cloned this time", "b": "no time"}
other["differential"]["fresh"]["corpora"][0]["rows"][0]["ours"] = True
fewer = copy.deepcopy(night_f)
fewer["differential"]["fresh"]["corpora"][0]["rows"] = []
swapped = copy.deepcopy(night_f)   # as many right, and another answer on the one that is wrong
swapped["differential"]["fresh"]["corpora"][0]["rows"][0]["wrong"][0]["got"] = "error: x"
bent = copy.deepcopy(night_f)
bent["differential"]["fresh"]["corpora"] = [{"corpus": "c1"}]
t("own cases: it is the answers that are compared, not the reason why a row did not read them; a row less, or a record of another shape, is not the night's",
  [RD.verdict(x, dict(copy.deepcopy(again), differential=fresh("5" * 64, 2)), "a" * 40, "b" * 40)["fresh"]["as_the_night"] for x in (other, fewer, swapped, bent)] == [True, False, False, False])
many = fresh("7" * 64)
many["fresh"]["corpora"] = [dict(many["fresh"]["corpora"][0], corpus="c%d" % n, cases=40, rows=[{"implementation": "i%d" % k, "ours": False, "right": 0, "of": 40, "wrong": [
    {"case": "fresh-%03d" % w, "what": "\u6f22" * 95, "want": "sha256:" + "0" * 64, "got": "".join(chr(0x4e00 + (n * 7919 + k * 104729 + w * 1299709 + j * 15485863) % 20000) for j in range(200))}
    for w in range(12)]} for k in range(10)]) for n in range(15)]
vm = RD.verdict(board, dict(copy.deepcopy(again), differential=many), "a" * 40, "b" * 40)
raw = RD.result_bytes(vm)
sys.path.insert(0, HERE)   # python3 -I leaves it out
import plan_board as PB   # noqa: E402
parts, sha_ = PB.pack_parts(raw, 4)
t("own cases: 150 rows that are wrong everywhere, in words that do not pack, still travel: 300 are listed, all are counted",
  sum(len(r["wrong"]) for r in vm["fresh"]["rows"]) == RD.OWN_WRONG == 300 and vm["fresh"]["answers"] == 6000 and vm["fresh"]["right"] == 0
  and sha_ and PB.unpack_parts(parts, sha_) == raw and "- wrong: i9 on `c14`: 40 more" in RD.md(vm) and "- wrong: i0 on `c0`: 28 more" in RD.md(vm))
t("own cases: a board whose record of them is not one gives none", all("fresh" not in RD.verdict(board, dict(copy.deepcopy(again), differential=x))
                                                                     for x in (None, 5, {}, {"fresh": None}, {"fresh": {"seed": 5, "corpora": []}}, {"fresh": {"seed": "5" * 64}})))
with tempfile.TemporaryDirectory() as d_:
    for name_, o in (("night.json", board), ("own.json", own), ("none.json", again)):
        json.dump(o, open(os.path.join(d_, name_), "w"))
    def cli(name_):
        o_ = os.path.join(d_, "out-" + name_)
        p_ = subprocess.run([sys.executable, "-I", os.path.join(HERE, "rederive.py"), "verdict", "--board", os.path.join(d_, "night.json"), "--rederived", os.path.join(d_, name_),
                             "--github-output", o_], capture_output=True, text=True)
        return p_.returncode, p_.stdout.split("\n"), open(o_).read()
    a_, b_ = cli("own.json"), cli("none.json")
    t("own cases: printed on a line of their own, and a job's output", a_[0] == b_[0] == 0 and "TSUNAGI_OWN_CASES 3 2 3" in a_[1] and "own_cases=2 right of 3 answers to 3 cases\n" in a_[2]
      and not any("OWN_CASES" in x for x in b_[1]) and "own_cases" not in b_[2] and a_[1][0] == b_[1][0])

# ---- receipts read from the attestation
REPO, SUBJ = "someone/their-ci", None
res = RD.verdict(board, own, "c" * 40, "d" * 40)      # with cases of its own: the receipts read it as they read one without
raw = RD.result_bytes(res)
SUBJ = hashlib.sha256(raw).hexdigest()


def bundle(statement):
    return {"dsseEnvelope": {"payloadType": "application/vnd.in-toto+json",
                             "payload": base64.b64encode(json.dumps(statement).encode()).decode(), "signatures": []}}


def stmt(pred=None, name=RR.SUBJECT_NAME, digest=None, ptype=RR.PREDICATE):
    return {"_type": "https://in-toto.io/Statement/v1", "subject": [{"name": name, "digest": {"sha256": digest or SUBJ}}],
            "predicateType": ptype, "predicate": pred if pred is not None else json.loads(raw)}


def cert(repo=REPO, owner=None, signer=None, digest=None, runner="github-hosted", run=None, tlog=True):
    owner = owner or repo.split("/")[0]
    v = {"verificationResult": {"signature": {"certificate": {
        "issuer": RR.ISSUER, "sourceRepositoryURI": "https://github.com/" + repo,
        "sourceRepositoryOwnerURI": "https://github.com/" + owner,
        "buildSignerURI": signer or "https://github.com/%s/%s@refs/heads/main" % (RR.HOME, RR.WF),
        "buildSignerDigest": digest or "d" * 40, "runnerEnvironment": runner,
        "runInvocationURI": run or "https://github.com/%s/actions/runs/777/attempts/2" % repo}},
        "verifiedTimestamps": ([{"type": "Tlog", "timestamp": "2026-12-22T01:02:03Z"}] if tlog else [{"type": "TimestampAuthority", "timestamp": "2026-12-22T01:02:03Z"}])}}
    return [v]


NIGHT_CORE = (res["board_core_sha256"], res["night"], None)


def chk(row, bundles, ver, ours=lambda s: s == "d" * 40, core=NIGHT_CORE):
    return RR.check_row(row, lambda r: bundles, lambda rawb, b, repo: ver, ours, lambda c: core)


row = {"repo": REPO, "subject_sha256": SUBJ}
g = chk(row, [bundle(stmt())], cert())
t("receipt: a run outside the organization, public Rekor time, same core: named, agrees, counted as outside",
  g["named"] and g["agrees"] and not g["self"] and g["public_tlog"] and g["hand"] == "someone" and g["run_id"] == 777 and g["run_attempt"] == 2
  and g["core"] == res["core"] and g["night"] == res["night"] and g["tlog_time"] == "2026-12-22T01:02:03Z" and set(RR.FIELD_NAMES) <= set(g))
s = chk({"repo": "ogasurfproject-jpg/tsunagi-check", "subject_sha256": SUBJ}, [bundle(stmt())], cert(repo="ogasurfproject-jpg/tsunagi-check"))
t("receipt: a run of this project's organization is named self and not counted outside",
  s["named"] and s["self"] and RR.counts([s])["self"] == 1 and RR.counts([s])["outside_public"] == 0)
p = chk(row, [bundle(stmt())], cert(tlog=False, run="https://github.com/%s/actions/runs/778/attempts/1" % REPO))   # another run: one run is one row
t("receipt: a private repository's attestation (no public Rekor time): named, no public clock, counted apart",
  p["named"] and not p["public_tlog"] and RR.counts([p])["outside_no_public_clock"] == 1 and RR.counts([p])["outside_public"] == 0)
for label, kw in (("another calling repository", {"repo": "other/repo"}),
                  ("a signer workflow that is not tsunagi-rederive.yml", {"signer": "https://github.com/someone/their-ci/.github/workflows/fake.yml@refs/heads/main"}),
                  ("a signer commit that is not the result's tools_commit", {"digest": "e" * 40}),
                  ("a self-hosted runner", {"runner": "self-hosted"}),
                  ("a run of another repository", {"run": "https://github.com/other/repo/actions/runs/1/attempts/1"})):
    x = chk(row, [bundle(stmt())], cert(**kw))
    t("receipt: %s is not named" % label, not x["named"] and not x["agrees"] and x["why"].startswith("certificate:"))
x = chk(row, [bundle(stmt())], cert(), ours=lambda s: False)
t("receipt: a signer commit outside this repository's history is not named", not x["named"])
x = chk(row, [bundle(stmt())], None)
t("receipt: a bundle gh attestation verify does not verify is not named", not x["named"])
x = chk(row, [], cert())
t("receipt: no attestation for the subject: not named", not x["named"] and "no attestation" in x["why"])
bad = json.loads(raw); bad["core"] = "0" * 64
x = chk(row, [bundle(stmt(pred=bad))], cert())
t("receipt: a predicate whose bytes are not the subject is not read", not x["named"])
x = chk(row, [bundle(stmt(ptype="https://slsa.dev/provenance/v1"))], cert())
t("receipt: another predicate type is not read", not x["named"])
x = chk(row, [bundle(stmt())], cert(), core=("f" * 64, res["night"], None))
t("receipt: named, but the night's core recomputed here is another: disagrees, still shown", x["named"] and not x["agrees"] and "night's board core is" in x["why"])
old = json.loads(raw); old.pop("core_schema"); old.pop("outputs_differ"); old.pop("outputs_differ_total")
osub = hashlib.sha256(RD.result_bytes(old)).hexdigest()
x = chk({"repo": REPO, "subject_sha256": osub}, [bundle(stmt(pred=old, digest=osub))], cert())
t("receipt: a result made with the core before v2 is named, not compared, and the tally lists it as dropped",
  x["named"] and not x["agrees"] and x["night_core"] is None and "older definition of the board core" in x["why"]
  and len(RR.tally_of([x], res["night"])["dropped"]) == 1)
x = chk({"repo": REPO, "subject_sha256": SUBJ, "note": "trust me"}, [bundle(stmt())], cert())
t("receipt: a row with fields of its own (a self report) is not read", not x["named"] and "form" in x["why"])
x = chk({"repo": REPO, "subject_sha256": SUBJ, "bundle": "elsewhere.json"}, [bundle(stmt())], cert())
t("receipt: a bundle path outside ops/tsunagi/rederivations/<subject>.json is not read", not x["named"])

plain = load("run_board").plain
seen = [g, s, p, chk(row, [], cert())]
sec = RR.render(seen, plain)
t("render: counts outside with a public clock, named without one, self, and not named apart",
  "(1, of which 1 agree)" in sec and "no public clock (a private repository): 1" in sec and "never counted): 1" in sec and "not shown: 1" in sec)
t("render: the run link carries run id and attempt; self is marked as self; a private repository's row says no public clock",
  "/actions/runs/777/attempts/2" in sec and "| self |" in sec and "named, no public clock" in sec and "rederivation-rules-v0" in sec)

# ---- the rules (REDERIVATION_RULES.md, tally_rederivations.py) on rows read from attestations
def drow(repo, run_id, cell_path, value, digest="9" * 64):
    r2 = json.loads(raw)
    r2["verdict"] = "differs"; r2["core"] = digest
    r2["mismatches"] = [{"cell": cell_path[0], "path": cell_path[1], "board": True, "rederived": value}]
    b2 = RD.BC.canonical(r2).encode("utf-8")
    sub = hashlib.sha256(b2).hexdigest()
    st = {"_type": "https://in-toto.io/Statement/v1", "subject": [{"name": RR.SUBJECT_NAME, "digest": {"sha256": sub}}],
          "predicateType": RR.PREDICATE, "predicate": r2}
    return RR.check_row({"repo": repo, "subject_sha256": sub}, lambda r: [bundle(st)], lambda rb_, b, rp: cert(repo=repo, run="https://github.com/%s/actions/runs/%d/attempts/1" % (repo, run_id)),
                        lambda x: x == "d" * 40, lambda c: NIGHT_CORE)


one = drow("alice/ci", 901, ("impl|corp", "per_vector.x.ok"), False)
s1 = RR.render([one], plain, today=res["night"])
t("rules: one new hand's mismatch is an unconfirmed discrepancy, not disputed", "| `impl` | `corp` | unconfirmed |" in s1 and "| new |" in s1)
two = drow("bob/ci", 902, ("impl|corp", "per_vector.x.ok"), False)
s2 = RR.render([one, two], plain, today=res["night"])
t("rules: the same discrepancy from a second independent hand makes the cell disputed", "| `impl` | `corp` | disputed |" in s2 and "disputed" in s2.split("History")[-1])
sf = drow("ogasurfproject-jpg/check", 903, ("impl|corp", "per_vector.x.ok"), False)
s3 = RR.render([one, sf], plain, today=res["night"])
t("rules: a self row is shown as self and confirms nothing", "| `impl` | `corp` | unconfirmed |" in s3 and "| self |" in s3)
s4 = RR.render([one, chk(row, [], cert())], plain, today=res["night"])
t("rules: a row that is not named never reaches the tally (no crash on its empty night)", "| `impl` | `corp` | unconfirmed |" in s4 and "not shown: 1" in s4)
t("receipt: the night's board core recomputed here is kept as night_core", g["night_core"] == res["board_core_sha256"])

# The night is the one of the newest board in this repository, so the day it is counted on is that night too. A day written down here
# (it was 2026-12-20) falls out of the tally's seven nights as soon as the boards have moved on.
# Two boards on one UTC day (<day>.2.board.txt): each row is counted against the board it re-derived, and they do not mix.
CORE2 = "7" * 64
def same_day(repo, run_id, night_core, agree=True):
    r2 = json.loads(raw)
    r2["core"] = night_core if agree else "6" * 64
    r2["verdict"] = "same" if agree else "differs"
    r2["mismatches"] = [] if agree else [{"cell": "impl|corp", "path": "passed", "board": True, "rederived": False}]
    b2 = RD.BC.canonical(r2).encode("utf-8"); sub = hashlib.sha256(b2).hexdigest()
    st = {"_type": "https://in-toto.io/Statement/v1", "subject": [{"name": RR.SUBJECT_NAME, "digest": {"sha256": sub}}],
          "predicateType": RR.PREDICATE, "predicate": r2}
    return RR.check_row({"repo": repo, "subject_sha256": sub}, lambda r: [bundle(st)],
                        lambda rb_, b, rp: cert(repo=repo, run="https://github.com/%s/actions/runs/%d/attempts/1" % (repo, run_id)),
                        lambda x: x == "d" * 40, lambda c: (night_core, res["night"], None))
first = same_day("carol/ci", 911, res["board_core_sha256"])
second = same_day("dave/ci", 912, CORE2)
tt = RR.tally_of([first, second], res["night"])
byrun = {r["run"]: r for r in tt["rows"]}
t("two boards on one day: both re-derivations are counted, each against its own board, nothing dropped",
  first["night"] == second["night"] and len(tt["rows"]) == 2 and tt["dropped"] == []
  and byrun[first["run"]]["verdict"] == "agrees" and byrun[second["run"]]["verdict"] == "agrees"
  and byrun[first["run"]]["night_core"] == res["board_core_sha256"] and byrun[second["run"]]["night_core"] == CORE2)
mixed = RR.tally_of([first, same_day("erin/ci", 913, CORE2, agree=False)], res["night"])
br = {r["run"]: r for r in mixed["rows"]}
t("two boards on one day: a mismatch against the second board does not touch the row that agreed with the first",
  br[first["run"]]["verdict"] == "agrees" and [r["verdict"] for r in mixed["rows"] if r["run"] != first["run"]] == ["disagrees"]
  and "impl|corp" in mixed["cells"])
nocore = dict(first, night_core=None, run="https://github.com/carol/ci/actions/runs/914/attempts/1")
t("a named row whose board could not be read here (no night_core) is listed as dropped by the tally",
  [d["run"] for d in RR.tally_of([nocore], res["night"])["dropped"]] == [nocore["run"]])
md0 = "# board\n\ntext\n"
md1 = RR.put_section(md0, sec)
md2 = RR.put_section(md1, RR.render([g], plain))
t("render: the section is replaced on the next night, never added twice", md2.count(RR.START) == 1 and md2.count("## Re-derived by") == 1)
evil = dict(g, why="| [x](https://evil) <b>`", repo=REPO)
t("render: text from a row cannot break the table or become a link", "https://evil" not in RR.render([evil], plain) and "<b>" not in RR.render([evil], plain))
txt, sha = RR.pack(seen)
t("receipts travel packed with their sha256", RR.unpack(txt, sha) == json.loads(json.dumps(seen)) and RR.unpack(txt, "0" * 64) is None)

# ---- the line people add (2026-12-26): a file one person mistypes, the same run twice, an API that does not answer
def rows_text(*rows, sep=",\n  ", tail="\n"):
    return ("[\n  " + sep.join(json.dumps(r) for r in rows) + "\n]" + tail).encode()


r1 = {"repo": REPO, "subject_sha256": SUBJ}
rows, probs = RR.read_rows(rows_text(r1))
t("rows: a file in the form is read, no problem", rows == [r1] and probs == [])
for label, raw_, word in (("one comma missing between two rows", rows_text(r1, r1, sep="\n  "), "comma"),
                          ("a comma after the last row", b'[\n  ' + json.dumps(r1).encode() + b',\n]\n', "comma"),
                          ("an empty file", b"", "[]"),
                          ("only white space", b"\n \n", "[]"),
                          ("a byte order mark", b"\xef\xbb\xbf" + rows_text(r1), "byte order mark"),
                          ("not UTF-8", b'[{"repo": "\xff"}]', "UTF-8"),
                          ("an object, not a list", json.dumps(r1).encode(), "list")):
    rows, probs = RR.read_rows(raw_)
    t("rows: %s cannot be read, and says how to put it right" % label, rows is None and len(probs) == 1 and word in probs[0], probs)
rows, probs = RR.read_rows(b"[]")
t("rows: [] is no rows and no problem", rows == [] and probs == [])
many = [{"repo": "o%d/r" % i, "subject_sha256": "%064x" % i} for i in range(RR.MAX_ROWS + 3)]
rows, probs = RR.read_rows(json.dumps(many).encode())
t("rows: more than %d rows: the first %d are read, and it is a problem (red), not a silent cut" % (RR.MAX_ROWS, RR.MAX_ROWS),
  len(rows) == RR.MAX_ROWS and len(probs) == 1 and str(RR.MAX_ROWS + 3) in probs[0])
rows, probs = RR.read_rows(json.dumps([r1, {"repo": REPO}]).encode())
t("rows: a row not in the form is read as not named, and named as a problem with its number", len(rows) == 2 and probs and "row 2" in probs[0])
k, d = RR.same_rows([r1, dict(r1), {"repo": REPO.upper(), "subject_sha256": SUBJ}, {"repo": "x/y", "subject_sha256": SUBJ}])
t("rows: the same row again (repository names in any case) is dropped before anything is fetched, with the row it repeats",
  k == [r1, {"repo": "x/y", "subject_sha256": SUBJ}] and [x["row"] for x in d] == [2, 3] and all("row 1" in x["why"] for x in d))
g2 = dict(g, subject_sha256="1" * 64)       # another row, the same run id and attempt
kept1, again1 = RR.one_per_run([g, g2, s])
t("rows: one run is one row: a second named row of the same run id and attempt is dropped", kept1 == [g, s] and len(again1) == 1
  and "777" in again1[0]["why"])
sec3 = RR.render([g, dict(g), dict(g)], plain)
t("render: the same run three times counts once, shows once, and says how many rows it dropped",
  "(1, of which 1 agree)" in sec3 and sec3.count("/actions/runs/777/attempts/2") == 1 and "dropped because they repeat" in sec3 and "(2)" in sec3)
other_attempt = dict(g, run_attempt=3, run="https://github.com/someone/their-ci/actions/runs/777/attempts/3")
t("render: another attempt of the same run is another run", "(2, of which 2 agree)" in RR.render([g, other_attempt], plain))
a1 = RR.render([g, s, p], plain)
t("render: the order of the rows changes nothing", a1 == RR.render([p, g, s], plain) == RR.render([s, p, g], plain))
t("render: rows that are not read are said, and the night is red", "not read, so tonight's run is red (1)" in RR.render([g], plain, problems=["row 2 is not in the form"]))

# an API that does not answer is not an attestation that is missing
class FakeHTTP:
    def __init__(self, codes):
        self.codes, self.calls = list(codes), 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        c = self.codes.pop(0) if self.codes else self.codes_last
        if c == "down":
            raise RR.urllib.error.URLError("connection refused")
        if c == 200:
            return io.BytesIO(b'{"attestations": []}')
        hdr = {"x-ratelimit-remaining": "0"} if c == "403rl" else {}
        raise RR.urllib.error.HTTPError(req.full_url, 403 if c == "403rl" else c, "x", hdr, None)
import io, contextlib
real_open, real_sleep = RR.urllib.request.urlopen, RR.time.sleep
waits = []
RR.time.sleep = lambda x: waits.append(x)
try:
    for label, codes, want in (("404", [404], "none"), ("a refusal (403)", [403], "none"), ("200 with nothing", [200], "empty"),
                               ("no connection, then an answer", ["down", 200], "empty"), ("503 four times", [503] * 4, "unanswered"),
                               ("429, 502, 500, 504", [429, 502, 500, 504], "unanswered"), ("a rate limit four times", ["403rl"] * 4, "unanswered"),
                               ("no connection four times", ["down"] * 4, "unanswered")):
        f = FakeHTTP(codes); f.codes_last = 200
        RR.urllib.request.urlopen = f
        waits.clear()
        try:
            got = RR.api_get("http://127.0.0.1:9", "/x")
            got = "none" if got is None else ("empty" if got == {"attestations": []} else got)
        except RR.Unanswered:
            got = "unanswered"
        t("api: %s is %s (%d asks)" % (label, want, f.calls), got == want and f.calls == len(codes) and len(waits) == len(codes) - 1, (got, f.calls, waits))
finally:
    RR.urllib.request.urlopen, RR.time.sleep = real_open, real_sleep
t("api: asks at most %d times, waiting %s seconds between" % (RR.API_TRIES, RR.API_WAIT), RR.API_TRIES == 4 and sum(RR.API_WAIT) <= 120)
def no_answer(r):
    raise RR.Unanswered("HTTP 503, 4 tries")
u = RR.check_row(row, no_answer, lambda *a: cert(), lambda x: True, lambda c: NIGHT_CORE)
t("receipt: an API that does not answer leaves the row unanswered, not 'not named' for good", u["unanswered"] and not u["named"] and "did not answer" in u["why"])

# the night: check, then render, then night_alarm (the keep job's order), in a directory like ops/tsunagi
NA = load("night_alarm")
td2 = tempfile.mkdtemp(prefix="receipts-night-")
try:
    PREV = "# board\n\n%s\n## Re-derived by\n\nTHE NIGHT BEFORE\n%s\n" % (RR.START, RR.END)
    def night(payload, board_day="2026-12-26", bsha="a" * 64, md=PREV, fresh=False):
        if fresh:
            for f in os.listdir(td2):
                os.remove(os.path.join(td2, f))
        bd = dict(board, measured_at=board_day + "T19:30:00Z", board_sha256=bsha)
        open(os.path.join(td2, "board.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(bd))
        open(os.path.join(td2, "history.json"), "w", encoding="utf-8", newline="\n").write(json.dumps({"schema": "hs-tsunagi-history-v0", "cells": {}}))
        if md is not None:
            open(os.path.join(td2, "BOARD.md"), "w", encoding="utf-8", newline="\n").write(md)
        txt_, sha_ = RR.pack(payload) if payload is not None else ("", "")
        os.environ["RECEIPTS"], os.environ["RECEIPTS_SHA256"] = txt_, sha_
        with contextlib.redirect_stdout(io.StringIO()):
            RR.main(["render", "--board-md", os.path.join(td2, "BOARD.md")])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = NA.main(["--board", os.path.join(td2, "board.json"), "--history", os.path.join(td2, "history.json")])
        return open(os.path.join(td2, "BOARD.md"), encoding="utf-8").read(), code, buf.getvalue()
    ok_payload = {"schema": "hs-tsunagi-receipts-v2", "unreadable": False, "problems": [], "dropped": [], "receipts": [g]}
    md_, code, out = night(ok_payload, fresh=True)
    t("night: rows read: the section is tonight's, and no alarm", "THE NIGHT BEFORE" not in md_ and "(1, of which 1 agree)" in md_ and code == 0, out)
    md_, code, out = night({"schema": "hs-tsunagi-receipts-v2", "unreadable": True, "problems": ["it is not JSON (Expecting ',' delimiter at line 3, column 3)"],
                            "dropped": [], "receipts": []}, fresh=True)
    t("night: a file that cannot be read keeps the night before's section and is red on the first night",
      "THE NIGHT BEFORE" in md_ and "None yet." not in md_ and code == 1 and "RED receipts: ops/tsunagi/rederivations.json could not be read" in out, out)
    md_, code, out = night(None, fresh=True)
    t("night: nothing from the seal job keeps the section and is red", "THE NIGHT BEFORE" in md_ and code == 1 and "seal job" in out, out)
    down = dict(ok_payload, receipts=[u])
    md_, code, out = night(down, board_day="2026-12-26", bsha="1" * 64, fresh=True)
    t("night: the API not answering, first UTC day: the section stays, still green", "THE NIGHT BEFORE" in md_ and code == 0, out)
    md_, code, out = night(down, board_day="2026-12-26", bsha="2" * 64, md=None)
    t("night: a second board of the same UTC day without the API is still one day", code == 0, out)
    md_, code, out = night(down, board_day="2026-12-27", bsha="3" * 64, md=None)
    t("night: the API not answering on %d UTC days in a row is red" % load("run_board").FETCH_RED_NIGHTS,
      "THE NIGHT BEFORE" in md_ and code == 1 and "2 UTC days in a row (since 2026-12-26)" in out, out)
    md_, code, out = night(ok_payload, board_day="2026-12-28", bsha="4" * 64, md=None)
    t("night: the API answering again ends it", code == 0 and "(1, of which 1 agree)" in md_, out)
    md_, code, out = night(down, board_day="2026-12-29", bsha="5" * 64, md=None)
    t("night: and the count starts again from one", code == 0, out)
    md_, code, out = night(dict(ok_payload, problems=["row 2 is not in the form"]), board_day="2026-12-30", bsha="6" * 64, md=None)
    t("night: rows that are not read: the others are shown, the section says so, and the night is red",
      "(1, of which 1 agree)" in md_ and "not read, so tonight's run is red (1): row 2 is not in the form" in md_ and code == 1 and "not read" in out, out)
    open(os.path.join(td2, "board.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(dict(board, measured_at="2026-12-31T19:30:00Z", board_sha256="7" * 64)))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = NA.main(["--board", os.path.join(td2, "board.json"), "--history", os.path.join(td2, "history.json")])
    t("night: a record of another board (render did not finish tonight) is red", code == 1 and "were not read for the board" in buf.getvalue(), buf.getvalue())
finally:
    shutil.rmtree(td2)

# the pull request check: the pull request's file as data, read as the next night will read it
pv = lambda tx, n: plain(tx, n)
def pr(raw_, base_rows=(), bundles=None, ver=None, ours=lambda x: x == "d" * 40):
    gb = bundles if callable(bundles) else (lambda r: bundles if bundles is not None else [bundle(stmt())])
    return RR.pr_report(raw_, list(base_rows), gb, lambda rawb, b, repo: (ver if ver is not None else cert(repo=repo)), ours, lambda c: NIGHT_CORE, pv)
lines, red = pr(rows_text(r1))
txtp = "\n".join(lines)
t("pr: a new line that is named: not red, and the row BOARD.md would show", not red and "named, outside; agrees" in txtp and "/actions/runs/777/attempts/2" in txtp and "**Readable.**" in txtp, txtp)
for label, raw_ in (("one comma missing", rows_text(r1, r1, sep="\n  ")), ("a comma after the last row", b'[' + json.dumps(r1).encode() + b',]'),
                    ("an empty file", b""), ("a byte order mark", b"\xef\xbb\xbf" + rows_text(r1))):
    lines, red = pr(raw_)
    t("pr: %s is red, and says how to put it right" % label, red and "**Red.**" in lines[2] and "The file: it " in lines[2], lines)
lines, red = pr(None)
t("pr: removing the file is red", red)
lines, red = pr(rows_text(r1, r1))
t("pr: the same line twice is red, and the repeat is not checked a second time",
  red and any("the same row as row 1" in x for x in lines) and not any(x.startswith("Row 2 (") for x in lines)
  and not any("already the row of" in x for x in lines), lines)
lines, red = pr(rows_text(r1), bundles=[])
t("pr: a new line with no attestation is red, with what the line must name", red and any("subject_sha256 is the result" in x for x in lines), lines)
lines, red = pr(rows_text(r1), bundles=no_answer)
t("pr: the API not answering is red, and says to run it again", red and any("Run this check again later" in x for x in lines), lines)
lines, red = pr(rows_text(r1), base_rows=[r1])
t("pr: a line already on main is not checked again", not red and "No new row." in lines)
lines, red = pr(b"[]", base_rows=[r1])
t("pr: taking out a line already on main is said (not red)", not red and any("takes out 1 row" in x for x in lines), lines)
pred2 = json.loads(raw); pred2["outputs_differ_total"] = 99
sub2 = hashlib.sha256(RD.result_bytes(pred2)).hexdigest()
by_sub = {SUBJ: bundle(stmt()), sub2: bundle(stmt(pred=pred2, digest=sub2))}
lines, red = pr(rows_text(r1, {"repo": REPO, "subject_sha256": sub2}), bundles=lambda r: [by_sub[r["subject_sha256"]]])
t("pr: two new lines that name one run are red", red and any("already the row of" in x for x in lines), lines)
dis = drow("alice/ci", 901, ("impl|corp", "per_vector.x.ok"), False)
lines, red = pr(rows_text({"repo": "alice/ci", "subject_sha256": dis["subject_sha256"]}), bundles=lambda r: [bundle(dict(stmt(), subject=[{"name": RR.SUBJECT_NAME, "digest": {"sha256": "0" * 64}}]))])
t("pr: a line whose attestation is of another subject is red", red)

# ---- anchors
td = tempfile.mkdtemp(prefix="anchor-test-")
try:
    braw = json.dumps(board, ensure_ascii=False, indent=2, sort_keys=True).encode() + b"\n"
    text = BA.text_for(board, braw)
    lines = text.splitlines()
    t("anchor text: schema, measured_at, repository_commit, board_sha256, board_core_sha256, board_json_sha256",
      lines[0] == BA.SCHEMA and lines[4] == "board_core_sha256 " + BC.core_sha256(board) and lines[5] == "board_json_sha256 " + hashlib.sha256(braw).hexdigest())
    an = os.path.join(td, "anchors")
    os.makedirs(an)
    base, same = BA.name_for(board, an, text)
    t("anchor name: the board's UTC day", base == board["measured_at"][:10] and not same)

    def ots(digest_hex, tail=b"\xf0\x10calendar"):
        return BA.OTS_MAGIC + b"\x01\x08" + bytes.fromhex(digest_hex) + tail

    tsha = hashlib.sha256(text.encode()).hexdigest()
    w, r = BA.accept({base + ".board.txt": text.encode(), base + ".board.ots": ots(tsha)}, board, braw, an)
    t("accept: the .txt of the board being kept and an .ots of its sha256 are written", sorted(w) == [base + ".board.ots", base + ".board.txt"] and r == [])
    base2, same2 = BA.name_for(board, an, text)
    t("anchor name: the same board again is already anchored", same2 and base2 == base)
    other = dict(board, measured_at=board["measured_at"][:11] + "23:59:59Z")
    otext = BA.text_for(other, braw)
    t("anchor name: a second board on the same day is <day>.2", BA.name_for(other, an, otext) == (base + ".2", False))
    w, r = BA.accept({base + ".board.txt": b"x"}, board, braw, an)
    t("accept: a file already on main is never rewritten", w == [] and "never rewritten" in r[0])
    w, r = BA.accept({base + ".2.board.txt": b"not this board\n"}, board, braw, an)
    t("accept: a .txt that does not name the board being kept is refused", w == [] and "does not name" in r[0])
    w, r = BA.accept({base + ".2.board.txt": text.encode(), base + ".2.board.ots": ots("0" * 64)}, board, braw, an)
    t("accept: an .ots of another digest is refused (its .txt is still written)", base + ".2.board.ots" not in w and any("not an OpenTimestamps proof" in x for x in r))
    w, r = BA.accept({"../evil.board.txt": text.encode(), "x.sh": b"", base + ".3.board.ots": ots(tsha)}, board, braw, an)
    t("accept: names not of the anchor form, and an .ots with no .txt, are refused", w == [] and len(r) == 3)
    t("todo: an .ots with no .upgraded is listed", BA.todo(an) == [base + ".board.ots"])
    w, r = BA.accept({base + ".board.ots.upgraded": ots(tsha, b"\x00\x05\x88\x96\x0d\x73\xd7\x19\x01bitcoin")}, board, braw, an)
    t("accept: an .upgraded that commits to the same digest is written beside the .ots, which is unchanged",
      w == [base + ".board.ots.upgraded"] and open(os.path.join(an, base + ".board.ots"), "rb").read() == ots(tsha))
    t("todo: once upgraded it is not listed", BA.todo(an) == [])
    w, r = BA.accept({base + ".2.board.ots.upgraded": ots(tsha)}, board, braw, an)
    t("accept: an .upgraded with no .ots on main is refused", w == [] and "no .ots on main" in r[0])
    t("ots_digest: not an OpenTimestamps file is None", BA.ots_digest(b"hello") is None and BA.ots_digest(BA.OTS_MAGIC + b"\x01\x02" + b"0" * 32) is None)
    found = []
    for dp, dn, fn in os.walk(os.path.join(ROOT, "workers")):
        found += [os.path.join(dp, f) for f in fn if f.endswith(".ots")]
    if found:
        dg = BA.ots_digest(open(found[0], "rb").read())
        t("ots_digest reads a real OpenTimestamps file of this checkout (%s)" % os.path.relpath(found[0], ROOT), dg is not None and len(dg) == 64)
    else:
        print("skip reading a real .ots (none in this checkout)")
    packed, psha = BA.pack_dir(an)
    files = BA.unpack(packed, psha)
    t("anchors travel packed with their sha256", sorted(files) == sorted(os.listdir(an)) and BA.unpack(packed, "0" * 64) is None)
finally:
    shutil.rmtree(td)

# ---- a file that cannot be read: exit 4, one line, nothing compared
td = tempfile.mkdtemp(prefix="rederive-read-")
try:
    good = json.dumps(board).encode()
    bp, op = os.path.join(td, "board.json"), os.path.join(td, "out.json")
    open(bp, "wb").write(good)

    def cli(*args):
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "rederive.py")] + list(args), capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout, r.stderr
    rc, out, err = cli("verdict", "--board", bp, "--rederived", bp, "--out", op)
    said = out.splitlines()   # a second line when the night's board has fresh cases: the same board answers them as it did
    t("read: the same board twice is a verdict, exit 0", rc == 0 and said[0].endswith(" same") and err == ""
      and [x.startswith("TSUNAGI_OWN_CASES ") and x.endswith(" as-the-night") for x in said[1:]] == [True] * bool(RD.own_cases(board, board)), (rc, out, err))
    damaged = {"empty": b"", "cut short": good[:len(good) // 2], "UTF-8 with a byte order mark": b"\xef\xbb\xbf" + good,
               "UTF-16LE as PowerShell 5.1 writes it": b"\xff\xfe" + good.decode().encode("utf-16-le"), "UTF-16BE": b"\xfe\xff" + good.decode().encode("utf-16-be"),
               "UTF-16LE without a mark": good.decode().encode("utf-16-le"), "a byte that is not UTF-8": good.replace(b'"schema"', b'"sch\xe9ma"', 1),
               "two JSON texts": good + good, "nested too deep": b"[" * 200000}
    for name, b in damaged.items():
        dp = os.path.join(td, "damaged.json")
        open(dp, "wb").write(b)
        for args in (("verdict", "--board", dp, "--rederived", bp), ("verdict", "--board", bp, "--rederived", dp), ("plan", "--board", dp, "--out", os.path.join(td, "p")),
                     ("plan", "--board", bp, "--implementations", dp, "--out", os.path.join(td, "p"))):
            if os.path.exists(op):
                os.remove(op)
            rc, out, err = cli(*(args + (("--out", op) if args[0] == "verdict" else ())))
            t("read: %s, %s %s: exit 4, one line, no verdict, nothing written" % (name, args[0], "board" if args[2] == dp else "other file"),
              rc == 4 and out == "" and err.startswith("rederive: could not read ") and err.count("\n") == 1 and "Nothing was compared." in err
              and not os.path.exists(op) and not os.path.exists(os.path.join(td, "p")), (rc, out[:200], err[-300:]))
    for missing in (os.path.join(td, "no-such.json"), td):
        rc, out, err = cli("verdict", "--board", missing, "--rederived", bp)
        t("read: %s: exit 4" % ("a directory" if missing == td else "no such file"), rc == 4 and out == "" and "could not read" in err, (rc, out, err))
finally:
    shutil.rmtree(td)

if FAILED:
    print("\nFAILED: %d" % len(FAILED))
    sys.exit(1)
print("\nALL PASS (tsunagi: re-derivation, receipts and anchors)")
