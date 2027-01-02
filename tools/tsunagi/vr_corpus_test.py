"""Checks of vr_corpus.py, the board's referee for the verdict record corpus: python3 -I tools/tsunagi/vr_corpus_test.py

The corpus (the -03 tag of the test vectors) is built from the author's repository at the pinned commit, as in a board
run: the one commit is fetched from github.com, or read from a checkout of it named by TSUNAGI_VR_SOURCE, one
"commit=directory" to a line (then nothing goes over a network). The corpus loads only as pinned, nothing of the vectors is kept in this repository, the batch
carries no answer, this project's -03 reader (tools/vr03) is scored as it answers with c03 kept as the known difference,
a newer tag is reported without changing an answer, the adapter for the vectors' own checker reads a report as the
repository's run_all.py does (on a stand-in checker: the vectors' code is not run here), and every malformed answer
counts against the implementation.

The 72 blind cases (verdict-record-05-blind-61c4828) are built from two commits, the cases and the reveal. Every revealed
answer has to open the commitment its case carried; an answer, a salt or a commitment that was changed is refused. This
project's -05 reader and the answers it published before the reveal are scored on them.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vr_corpus as vc  # noqa: E402

NAME = "verdict-record-03-a867a23"
fails, count = [], [0]


def check(name, cond, detail=None):
    count[0] += 1
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond or detail is None else "  " + str(detail)[:300]))


def raises(fn, text):
    try:
        fn()
    except ValueError as e:
        return text in str(e)
    return False


cases, batch = vc.load(NAME)
doc = vc.read_pinned(NAME)
names = [b["name"] for b in batch]
check("91 vectors, a01 first, in file order", len(batch) == 91 and names[0] == "a01-baseline-released" and names == sorted(names))
check("the corpus names its repository, tag and commit", doc["repository"] == vc.PINS[NAME]["repo"]
      and doc["tag"] == "draft-wright-verdict-record-03" and doc["commit"] == vc.PINS[NAME]["commit"])
check("the batch carries no answer", all(sorted(b) == ["name", "vector"] and set(b["vector"]) <= set(vc.INPUTS) for b in batch)
      and not any(k in json.dumps(batch) for k in ('"expected"', '"decided_by"', '"depends_on_interpretation"')))
c03 = [k for k in cases if k.startswith("c03-")]
check("c03 is in the corpus with its -03 answer, unchanged (a FAIL at step 2)", len(c03) == 1
      and cases[c03[0]]["state"] == "refused" and cases[c03[0]]["named"] == "FAIL at step 2")

perfect = {k: {"state": w["state"], "steps": w["steps"], "named": w["named"]} for k, w in cases.items()}
r = vc.score(NAME, cases, perfect, 91)
check("the vectors' own answers score 91 of 91, no known difference named", r["reproduced"] == r["of"] == 91
      and "known_differences" not in r and r["scored_by"] == "board")
free = [k for k, w in cases.items() if w["steps"] is None and not w["no_step_runs"]]
loose = copy.deepcopy(perfect)
for k in free:
    loose[k]["steps"] = {"1": "PASS", "2": "PASS", "3": "PASS"}
check("where a vector gives no steps and does not say none run, any steps agree", vc.score(NAME, cases, loose, 91)["reproduced"] == 91,
      free)
k1, k2, k3, k4, k5, k6 = [k for k in names if not k.startswith("c03-")][:6]
bad = copy.deepcopy(perfect)
bad[k1]["state"] = "released" if bad[k1]["state"] != "released" else "held"
bad[k2]["named"] = "Section 9.9"
bad[k3] = {"error": "x"}
bad[k4] = dict(bad[k4], why="extra member")
bad[k5] = {"state": "held", "steps": {"4": "PASS"}, "named": None}
del bad[k6]
bad["z99-extra"] = perfect[names[0]]
r = vc.score(NAME, cases, bad, 91)
check("a wrong state, a wrong named step, an error, another shape, bad steps, a missing case: each counts against it",
      r["reproduced"] == 85 and sorted(k for k, v in r["per_vector"].items() if not v["ok"]) == sorted([k1, k2, k3, k4, k5, k6]))
check("an extra case is named", r["extra_cases"] == ["z99-extra"])
check("no output file, and an output that is not an object", "no readable" in vc.score(NAME, cases, None, 91)["problem"]
      and "not a JSON object" in vc.score(NAME, cases, [], 91)["problem"])

with tempfile.TemporaryDirectory() as d:
    src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        json.dump(batch, f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "..", "vr03", "vr_batch.py"), src, dst],
                       capture_output=True, text=True, encoding="utf-8")
    got = json.load(open(dst, encoding="utf-8")) if p.returncode == 0 else None
    r = vc.score(NAME, cases, got, 91)
    e = r["per_vector"].get(c03[0], {})
    check("this project's -03 reader: 90 of 91, c03 the one known difference, with its reason",
          r["reproduced"] == 90 and r.get("known_differences") == c03 and "Appendix C" in (e.get("reason") or "")
          and e.get("result") == "refused, Section 2.1", r.get("known_differences"))
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        json.dump([{"name": names[0], "vector": dict(batch[0]["vector"], expected={"state": "released"})}], f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "..", "vr03", "vr_batch.py"), src, dst],
                       capture_output=True, text=True, encoding="utf-8")
    check("the reader refuses a batch that carries an answer", p.returncode != 0 and "expected answer" in p.stderr)

errs = {k: {"error": "x"} for k in cases}
r = vc.score(NAME, cases, errs, 91)
check("a crash on c03 is not the known difference (only the Section 2.1 refusal is)", r["reproduced"] == 0
      and "known_differences" not in r and r["per_vector"][c03[0]]["reason"] is None)
other = dict(perfect, **{c03[0]: {"state": "refused", "steps": None, "named": "Section 2.2"}})
r = vc.score(NAME, cases, other, 91)
check("another refusal on c03 is not the known difference either", r["reproduced"] == 90 and "known_differences" not in r)

LS = "a\trefs/tags/draft-wright-verdict-record-03\nb\trefs/tags/draft-wright-verdict-record-03^{}\n"
check("no newer tag: nothing to say", vc.tag_note(NAME, LS) == {})
n = vc.tag_note(NAME, LS + "c\trefs/tags/draft-wright-verdict-record-05\nd\trefs/tags/draft-wright-verdict-record-05^{}\n"
                     "e\trefs/tags/draft-wright-verdict-record-04\nf\trefs/tags/other-07\n").get("newer_tag")
check("a newer tag is named, the newest, and the row still reads -03", n is not None and n.startswith("draft-wright-verdict-record-05 exists")
      and "still reads draft-wright-verdict-record-03" in n and "unchanged" in n, n)
check("an older tag or another name is not newer", vc.tag_note(NAME, "a\trefs/tags/draft-wright-verdict-record-02\nb\trefs/tags/x-09\n") == {})

# whatever an implementation's output holds, the scorer gives a cell the board can write and never raises
import random  # noqa: E402
rng = random.Random(3)
ATOMS = [None, True, 0, 1.5, "", "PASS", "FAIL", "NOT RUN", "refused", "Section 2.1", [], {}, ["PASS"], {"1": ["PASS"]},
         {"1": "PASS", "2": {"x": 1}}, {"1": "MAYBE"}, {"4": "PASS"}, float("nan")]
raised = []
for _ in range(300):
    res = {}
    for k in rng.sample(names, 20):
        res[k] = rng.choice([rng.choice(ATOMS), {"state": rng.choice(ATOMS), "steps": rng.choice(ATOMS), "named": rng.choice(ATOMS)},
                             {"error": rng.choice(ATOMS)}, dict(perfect[k], extra=1)])
    try:
        r = vc.score(NAME, cases, rng.choice([res, list(res), None, 7, res]), 91)
        json.dumps(r, allow_nan=True)
        assert 0 <= r["reproduced"] <= r["of"] == 91 and set(r["per_vector"]) == set(cases)
    except Exception as e:  # noqa: BLE001
        raised.append(type(e).__name__)
check("300 random outputs: the scorer never raises and every cell is in bounds", not raised, raised[:5])

# the adapter for the vectors' own checker, on a stand-in vrcheck (the vectors' code is not run here)
STAND_IN = '''
def run_vector(v):
    k = v["name"]
    if k == "r":
        return {"state": "refused", "steps": None, "refused_by_section": "2.1"}
    if k == "n":
        return {"state": "no verdict", "steps": None}
    if k == "f":
        return {"state": "refused", "steps": {"1": "PASS", "2": "FAIL", "3": "PASS"}, "named_step": "2"}
    if k == "p":
        return {"state": "released", "steps": {"1": "PASS", "2": "PASS", "3": "PASS"}, "named_step": None}
    raise KeyError("boom")
'''
with tempfile.TemporaryDirectory() as d:
    with open(os.path.join(d, "vrcheck.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(STAND_IN)
    src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        json.dump([{"name": k, "vector": {}} for k in ("r", "n", "f", "p", "x")], f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "adapters", "vr_check_batch.py"), src, dst],
                       cwd=d, capture_output=True, text=True, encoding="utf-8")
    got = json.load(open(dst, encoding="utf-8")) if p.returncode == 0 else {}
    check("the adapter reads a report as run_all.py does: section, nothing, the named step, PASS, and an error",
          got.get("r", {}).get("named") == "Section 2.1" and got.get("n", {}).get("named") is None
          and got.get("f", {}).get("named") == "FAIL at step 2" and got.get("p", {}).get("named") == "PASS"
          and "KeyError" in got.get("x", {}).get("error", ""), got or p.stderr)

# the blind cases
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
VR05 = os.path.join(ROOT, "tools", "vr05")
BLIND = "verdict-record-05-blind-61c4828"
bcases, bbatch = vc.load(BLIND)
check("72 blind cases, z001 to z072", [b["name"] for b in bbatch] == ["z%03d" % i for i in range(1, 73)] and len(bcases) == 72)
check("their batch carries no answer, no salt and no commitment", all(sorted(b) == ["name", "vector"] and set(b["vector"]) <= set(vc.INPUTS)
      for b in bbatch) and not any(k in json.dumps(bbatch) for k in ('"salt"', '"answer', '"expected"', '"plan"')))
check("48 are refused, 18 held and 6 released", sorted([w["state"] for w in bcases.values()].count(s) for s in ("refused", "held", "released")) == [6, 18, 48])
with open(os.path.join(VR05, "answers_61c4828.json"), encoding="utf-8") as f:
    published = {k: v for k, v in json.load(f)["answers"].items() if k in bcases}
check("the answers published before the reveal: 72 of 72", vc.score(BLIND, bcases, published, 72)["reproduced"] == 72)
with tempfile.TemporaryDirectory() as d:
    src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        json.dump(bbatch, f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(VR05, "vr_batch.py"), src, dst], capture_output=True, text=True, encoding="utf-8")
    r = vc.score(BLIND, bcases, json.load(open(dst, encoding="utf-8")) if p.returncode == 0 else None, 72)
    check("this project's -05 reader gives them again: 72 of 72, and nothing is a known difference",
          r["reproduced"] == r["of"] == 72 and "known_differences" not in r, p.stderr or r.get("problem"))
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        json.dump([{"name": "z001", "vector": dict(bbatch[0]["vector"], answer_commitment={})}], f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(VR05, "vr_batch.py"), src, dst], capture_output=True, text=True, encoding="utf-8")
    check("the -05 reader refuses a batch that holds more than the inputs", p.returncode != 0 and "more than the checker's inputs" in p.stderr)
one = {k: {"state": "refused", "steps": {"1": "FAIL", "2": "PASS", "3": "PASS"}, "named": "FAIL at step 1"} for k in bcases}
check("one answer for every case is far from 72", vc.score(BLIND, bcases, one, 72)["reproduced"] < 20)
n = vc.tag_note(BLIND, "a\trefs/tags/draft-wright-verdict-record-05\nb\trefs/tags/draft-wright-verdict-record-06\n").get("newer_tag", "")
check("a newer draft's tag is named there as well, and -05's own tag is not newer", n.startswith("draft-wright-verdict-record-06 exists")
      and "the cases of draft-wright-verdict-record-05" in n and vc.tag_note(BLIND, "a\trefs/tags/draft-wright-verdict-record-05\n") == {}, n)

with tempfile.TemporaryDirectory() as d:
    pin = vc.PINS[BLIND]
    good = [vc._taken(pin["repo"], pin["commit"], os.path.join(d, "s")), vc._taken(pin["repo"], pin["reveal_commit"], os.path.join(d, "r"))]
    check("the corpus is the pinned one, built here again", vc.blind_corpus_bytes(good[0], good[1], BLIND) == vc.build(BLIND))

    def tampered(what, change):
        """blind_corpus_bytes on copies in which one member was changed, or the error it gives."""
        s, r = os.path.join(d, what, "s"), os.path.join(d, what, "r")
        shutil.copytree(os.path.join(good[0], "blind"), os.path.join(s, "blind"))
        os.makedirs(os.path.join(r, "reveals"))
        shutil.copy(os.path.join(good[1], *vc.REVEAL.split("/")), os.path.join(r, "reveals"))
        case, reveal = os.path.join(s, "blind", "z007.json"), os.path.join(r, *vc.REVEAL.split("/"))
        c, v = json.load(open(case, encoding="utf-8")), json.load(open(reveal, encoding="utf-8"))
        change(c, v["cases"]["z007"])
        for path, doc in ((case, c), (reveal, v)):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(doc, f)
        return raises(lambda: vc.blind_corpus_bytes(s, r, BLIND), "z007.json: the revealed answer does not open its commitment")
    check("a revealed answer that was changed is refused", tampered("answer", lambda c, r: r["answer"].update(state="released")))
    check("a salt that was changed is refused", tampered("salt", lambda c, r: r.update(salt="0" * 64)))
    check("a commitment that was changed is refused", tampered("sha", lambda c, r: c["answer_commitment"].update(sha256="0" * 64)))
    check("fields in another order are refused", tampered("fields", lambda c, r: c["answer_commitment"]["fields"].reverse()))
    check("nothing changed, nothing refused", not tampered("same", lambda c, r: None))

saved = os.environ.pop(vc.SOURCE_ENV, None)
check("without a source named, a commit is fetched", vc._given("a" * 40) is None)
os.environ[vc.SOURCE_ENV] = "/x/vectors"
check("one directory stands for whichever commit is asked", vc._given("a" * 40) == "/x/vectors")
os.environ[vc.SOURCE_ENV] = "a" * 40 + "=/x/a=1\n" + "b" * 40 + "=/x/b"
check("one commit to a line: each its own directory, and a commit that is not there is fetched",
      [vc._given(c * 40) for c in "abc"] == ["/x/a=1", "/x/b", None])
del os.environ[vc.SOURCE_ENV]
if saved is not None:
    os.environ[vc.SOURCE_ENV] = saved

# nothing of the vectors is kept in this repository: no record of the corpus is in tools/
probe = [b["vector"]["record_b64"][:48] for b in batch[:5]] + [b["vector"]["record_b64"][:160] for b in bbatch[:5]]
hits = []
for dp, dn, fn in os.walk(os.path.join(ROOT, "tools")):
    dn[:] = [x for x in dn if x not in ("__pycache__", "node_modules", ".git")]
    for f in fn:
        with open(os.path.join(dp, f), "rb") as fh:
            raw = fh.read()
        if any(x.encode("ascii") in raw for x in probe):
            hits.append(os.path.relpath(os.path.join(dp, f), ROOT))
check("no record of the vectors is kept in tools/ (the corpus is built in each run)", len(probe) == 10 and not hits, hits)
check("only the pin is kept", sorted(vc.PINS[NAME]) == ["commit", "corpus_sha256", "repo", "tag"])

src = vc._given(vc.PINS[NAME]["commit"])
if src:
    with tempfile.TemporaryDirectory() as d:
        bad = os.path.join(d, "src")
        shutil.copytree(src, bad, ignore=shutil.ignore_patterns(".git"))
        fn = os.path.join(bad, c03[0] + ".json")
        v = json.load(open(fn, encoding="utf-8"))
        v["expected"]["named"] = "Section 2.1"
        with open(fn, "w", encoding="utf-8", newline="\n") as f:
            json.dump(v, f)
        given = os.environ[vc.SOURCE_ENV]
        os.environ[vc.SOURCE_ENV] = bad
        vc._BUILT.clear()
        check("an expected answer changed in the source is refused", raises(lambda: vc.load(NAME), "pinned sha256"))
        os.environ[vc.SOURCE_ENV] = given
else:
    check("an expected answer changed in the source is refused (needs TSUNAGI_VR_SOURCE; skipped)", True)

print(("%d of %d checks failed" % (len(fails), count[0])) if fails else ("vr_corpus: %d checks, ALL PASS" % count[0]))
sys.exit(1 if fails else 0)
