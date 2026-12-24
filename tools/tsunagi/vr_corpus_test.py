"""Checks of vr_corpus.py, the board's referee for the verdict record corpus: python3 -I tools/tsunagi/vr_corpus_test.py

The corpus (the -03 tag of the test vectors) is built from the author's repository at the pinned commit, as in a board
run: the one commit is fetched from github.com, or read from a checkout of it named by TSUNAGI_VR_SOURCE (then nothing
goes over a network). The corpus loads only as pinned, nothing of the vectors is kept in this repository, the batch
carries no answer, this project's -03 reader (tools/vr03) is scored as it answers with c03 kept as the known difference,
a newer tag is reported without changing an answer, the adapter for the vectors' own checker reads a report as the
repository's run_all.py does (on a stand-in checker: the vectors' code is not run here), and every malformed answer
counts against the implementation.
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
    with open(src, "w", encoding="utf-8") as f:
        json.dump(batch, f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "..", "vr03", "vr_batch.py"), src, dst],
                       capture_output=True, text=True)
    got = json.load(open(dst)) if p.returncode == 0 else None
    r = vc.score(NAME, cases, got, 91)
    e = r["per_vector"].get(c03[0], {})
    check("this project's -03 reader: 90 of 91, c03 the one known difference, with its reason",
          r["reproduced"] == 90 and r.get("known_differences") == c03 and "Appendix C" in (e.get("reason") or "")
          and e.get("result") == "refused, Section 2.1", r.get("known_differences"))
    with open(src, "w", encoding="utf-8") as f:
        json.dump([{"name": names[0], "vector": dict(batch[0]["vector"], expected={"state": "released"})}], f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "..", "vr03", "vr_batch.py"), src, dst],
                       capture_output=True, text=True)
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
    with open(os.path.join(d, "vrcheck.py"), "w", encoding="utf-8") as f:
        f.write(STAND_IN)
    src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
    with open(src, "w", encoding="utf-8") as f:
        json.dump([{"name": k, "vector": {}} for k in ("r", "n", "f", "p", "x")], f)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "adapters", "vr_check_batch.py"), src, dst],
                       cwd=d, capture_output=True, text=True)
    got = json.load(open(dst)) if p.returncode == 0 else {}
    check("the adapter reads a report as run_all.py does: section, nothing, the named step, PASS, and an error",
          got.get("r", {}).get("named") == "Section 2.1" and got.get("n", {}).get("named") is None
          and got.get("f", {}).get("named") == "FAIL at step 2" and got.get("p", {}).get("named") == "PASS"
          and "KeyError" in got.get("x", {}).get("error", ""), got or p.stderr)

# nothing of the vectors is kept in this repository: no record of the corpus is in tools/
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
probe = [b["vector"]["record_b64"][:48] for b in batch[:5]]
hits = []
for dp, dn, fn in os.walk(os.path.join(ROOT, "tools")):
    dn[:] = [x for x in dn if x not in ("__pycache__", "node_modules", ".git")]
    for f in fn:
        with open(os.path.join(dp, f), "rb") as fh:
            raw = fh.read()
        if any(x.encode("ascii") in raw for x in probe):
            hits.append(os.path.relpath(os.path.join(dp, f), ROOT))
check("no record of the vectors is kept in tools/ (the corpus is built in each run)", len(probe) == 5 and not hits, hits)
check("only the pin is kept", sorted(vc.PINS[NAME]) == ["commit", "corpus_sha256", "repo", "tag"])

src = os.environ.get(vc.SOURCE_ENV)
if src:
    with tempfile.TemporaryDirectory() as d:
        bad = os.path.join(d, "src")
        shutil.copytree(src, bad, ignore=shutil.ignore_patterns(".git"))
        fn = os.path.join(bad, c03[0] + ".json")
        v = json.load(open(fn, encoding="utf-8"))
        v["expected"]["named"] = "Section 2.1"
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(v, f)
        os.environ[vc.SOURCE_ENV] = bad
        vc._BUILT.clear()
        check("an expected answer changed in the source is refused", raises(lambda: vc.load(NAME), "pinned sha256"))
        os.environ[vc.SOURCE_ENV] = src
else:
    check("an expected answer changed in the source is refused (needs TSUNAGI_VR_SOURCE; skipped)", True)

print(("%d of %d checks failed" % (len(fails), count[0])) if fails else ("vr_corpus: %d checks, ALL PASS" % count[0]))
sys.exit(1 if fails else 0)
