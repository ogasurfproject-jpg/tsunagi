"""Offline checks of the repeated exercise nosai-kvrm-reference-v1-5a0ac2b2: python3 -I tools/tsunagi/kvrm_reference_corpus_test.py

No network and none of the author's code: the referee (kvrm_reference_corpus.py) is given the published answers and the
answers after the author's fix, then answers broken one way at a time. The adapter (adapters/kvrm_reference.py) is run end
to end on a made-up runner of the same shape (this test's own code), in folders on disk laid out as the repository is,
standing for the pinned commit and a newer one, as the control row and the current row would run it. The adapter's own
ways to the pinned tree and the packages (git fetch and git archive in the row's checkout, pip from PyPI) are not run
here: the pull request preview runs both rows. pip's failure is given to the adapter by a made-up pip. The control gate,
the two registry rows, the pinned packages and the outside workflow's list are checked last.
"""
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
NAME = "nosai-kvrm-reference-v1-5a0ac2b2"
PIN = "5a0ac2b2fc1e82c5c8115823d2ea406d3bef5981"
FIX = "d66aa464efdfab51bbe6a1dab006ffa10e5ad3d1"
ADAPTER = os.path.join(HERE, "adapters", "kvrm_reference.py")
CONTROL, CURRENT = "robertcprice-kvrm-receiptos-v1-control", "robertcprice-kvrm-receiptos-v1-current"
FOLDER = "docs/attribution/fixtures/kvrm-receiptos-v1"
FAILS = []
COUNT = [0]


def check(what, cond, detail=""):
    COUNT[0] += 1
    print(("ok  " if cond else "NG  ") + what + ("" if cond else "  " + str(detail)[-900:]))
    if not cond:
        FAILS.append(what)


def by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def answers(cases):
    """The answers in a set, in the shape the adapter writes."""
    return {k: {"run_id": c["run_id"], "status": c["status"], "checks": [list(x) for x in c["checks"]],
                "not_run": list(c.get("not_run", [])), "four_column_checks": dict(c["four_column_checks"]),
                "receipt_sha256": c["receipt_sha256"], "registry_recomputed_digest": c["registry_recomputed_digest"],
                "registry_file": c["registry_file"], "runtime_supplied": c["runtime_supplied"], "receipt_id": c["receipt_id"],
                "exit": 0} for k, c in cases.items()}


# ---- a made-up program of the same shape (this test's own code, not the author's) -----------------------------------
RECEIPT_PY = r'''"""made up: verify_receipt for the test, with the author's fix (d66aa464) or without it"""
import fakedep
FIXED = %r
BREAK = %r
def verify_receipt(receipt, registry=None, runtime=None):
    checks = [{"check": "digest", "passed": True, "message": "receipt_id matches canonical content"}]
    if registry["digest"] != receipt["registry"]:
        checks.append({"check": "registry", "passed": False, "message": "registry digest mismatch"})
        if BREAK == "03-gate-trace-runs":
            checks.append({"check": "gate_trace", "passed": True, "message": "ran"})
        return {"status": "FAIL_INTEGRITY", "checks": checks, "message": None}
    checks.append({"check": "registry", "passed": True, "message": "registry digest matches"})
    checks.append({"check": "gate_trace", "passed": True, "message": "support gate re-evaluates identically"})
    if runtime is None:
        if not FIXED:
            return {"status": "PASS", "checks": checks, "message": "receipt verified"}
        not_run = ["scores", "replay"] if BREAK == "not-run-order" else ["replay", "scores"]
        return {"status": "VERIFY_PARTIAL", "checks": checks, "message": "not every check ran", "not_run": not_run}
    checks.append({"check": "replay", "passed": True, "message": "pipeline verdict reproduces"})
    checks.append({"check": "scores", "passed": BREAK != "scores-fail", "message": "candidate scores within q6 tolerance"})
    if BREAK == "message":
        checks[0]["message"] = "a new wording"
    return {"status": "PASS" if BREAK != "scores-fail" else "FAIL_REPLAY", "checks": checks,
            "message": "receipt verified" if BREAK != "message" else "all good"}
'''

RUNNER = r'''"""made up: a reference runner of the same shape as the author's, for the test"""
import argparse, hashlib, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
for src in (REPO_ROOT / "kvrm-core/src", REPO_ROOT / "kvrm-ai/src", HERE):
    sys.path.insert(0, str(src))
from kvrm_ai.receipt import verify_receipt
import kvrm_core
BREAK = %r
def cols(checks):
    by = {c["check"]: c["passed"] for c in checks}
    cell = lambda n: "never_ran" if n not in by else ("passed" if by[n] else "failed")
    return {"receipt_digest": cell("digest"), "registry_binding": cell("registry"), "gate_trace": cell("gate_trace"),
            "selector_scores": cell("scores")}
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--write-expected", action="store_true"); a = ap.parse_args()
    raw = (HERE / "receipt.json").read_bytes()
    receipt = json.loads(raw)
    runs = []
    for rid, reg, rt in (("run_01_matching_registry_and_runtime", "registry_match.json", True),
                         ("run_02_runtime_withheld", "registry_match.json", False),
                         ("run_03_drifted_registry_with_runtime", "registry_drifted.json", True)):
        regraw = (HERE / reg).read_bytes()
        registry = {"digest": hashlib.sha256(regraw).hexdigest()}
        rep = verify_receipt(json.loads(raw), registry=registry, runtime=object() if rt else None)
        digest = registry["digest"] if BREAK != "registry-digest" or rid[4:6] != "01" else "0" * 64
        runs.append({"run_id": rid, "description": "made up", "inputs": {
            "receipt_file": "receipt.json", "receipt_sha256": hashlib.sha256(raw).hexdigest(), "registry_file": reg,
            "registry_recomputed_digest": digest, "runtime_supplied": rt if BREAK != "runtime-flag" else True,
            "runtime_file": "runtime.py" if rt else None}, "kvrm_ai_report": rep, "four_column_checks": cols(rep["checks"])})
    if BREAK == "drop-03":
        runs = runs[:2]
    if BREAK == "01-twice":
        runs.append(dict(runs[0], kvrm_ai_report=dict(runs[0]["kvrm_ai_report"], status="FAIL_REPLAY")))
    doc = {"fixture_id": "nosai-kvrm-receiptos-v1", "verifier": "kvrm_ai.receipt.verify_receipt",
           "receipt_id": receipt["receipt_id"], "receipt_sha256": hashlib.sha256(raw).hexdigest(), "runs": runs}
    if a.write_expected and BREAK != "writes-nothing":
        (HERE / "expected_kvrm_results.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        print("Wrote")
    print("table")
    if BREAK == "exit-1":
        sys.exit(1)
if __name__ == "__main__":
    main()
'''

INPUTS = {"receipt.json": None, "registry_match.json": b'{"actions": ["issue_refund"]}\n',
          "registry_drifted.json": b'{"actions": ["issue_refund", "drift"]}\n', "runtime.py": b"# made up runtime\n",
          "runtime_config.json": b'{"seed": 0}\n', "MANIFEST.json": b'{"files": []}\n', "README.md": b"made up\n"}


def tree(root, fixed=False, brk=None, runner_brk=None, inputs=True):
    """A checkout laid out as the repository is: code, runner and (unless inputs=False) the fixture's inputs."""
    os.makedirs(os.path.join(root, "kvrm-core", "src", "kvrm_core"), exist_ok=True)
    open(os.path.join(root, "kvrm-core", "src", "kvrm_core", "__init__.py"), "w", encoding="utf-8", newline="\n").write("import fakedep\n")
    os.makedirs(os.path.join(root, "kvrm-ai", "src", "kvrm_ai"), exist_ok=True)
    open(os.path.join(root, "kvrm-ai", "src", "kvrm_ai", "__init__.py"), "w", encoding="utf-8", newline="\n").write("")
    open(os.path.join(root, "kvrm-ai", "src", "kvrm_ai", "receipt.py"), "w", encoding="utf-8", newline="\n").write(RECEIPT_PY % (fixed, brk))
    here = os.path.join(root, FOLDER)
    os.makedirs(here, exist_ok=True)
    open(os.path.join(here, "run_kvrm_reference.py"), "w", encoding="utf-8", newline="\n").write(RUNNER % (runner_brk,))
    if inputs:
        m = hashlib.sha256(INPUTS["registry_match.json"]).hexdigest()
        for n, b in INPUTS.items():
            if b is None:
                b = json.dumps({"receipt_id": "kvrx-" + "f" * 64, "registry": m}).encode()
            open(os.path.join(here, n), "wb").write(b)
    return root


def adapter(cwd, corpus_path, t, tag, tar, site):
    """setup (from the tar of the pinned folder and a made-up site) then run, as the board runs a row: (setup exit, setup
    output, answers or None, run stderr)."""
    s = subprocess.run([sys.executable, "-I", "-B", ADAPTER, "setup", corpus_path, "--from-tar", tar, "--site-from", site],
                       cwd=cwd, capture_output=True, text=True, timeout=600, encoding="utf-8")
    if s.returncode != 0:
        return s.returncode, s.stdout + s.stderr, None, ""
    inp, out = os.path.join(t, tag + "-in.json"), os.path.join(t, tag + "-out.json")
    json.dump([{"name": n} for n in ("01", "02", "03")], open(inp, "w", encoding="utf-8", newline="\n"))
    r = subprocess.run([sys.executable, "-I", "-B", ADAPTER, "run", corpus_path, inp, out], cwd=cwd, capture_output=True,
                       text=True, timeout=600, encoding="utf-8")
    got = json.load(open(out, encoding="utf-8")) if r.returncode == 0 and os.path.exists(out) else None
    return 0, s.stdout, got, r.stderr


def main():
    kc = by_path("kvrm_reference_corpus_under_test", os.path.join(HERE, "kvrm_reference_corpus.py"))
    rb = by_path("run_board_under_test", os.path.join(HERE, "run_board.py"))
    ka = by_path("kvrm_reference_adapter_under_test", ADAPTER)

    # ---- the pinned corpus ----
    C = kc.read_pinned(NAME)
    pub, batch = kc.load(NAME)
    aft, batch2 = kc.load(NAME, "after-d66aa464")
    check("two answer sets, the published one the default", kc.answers_of(NAME) == ["published", "after-d66aa464"]
          and kc.load(NAME)[0] == kc.load(NAME, "published")[0])
    check("three runs, each named once: 01 PASS, 02 PASS, 03 FAIL_INTEGRITY, as published",
          [pub[k]["status"] for k in ("01", "02", "03")] == ["PASS", "PASS", "FAIL_INTEGRITY"])
    check("after the author's fix: 01 PASS, 02 VERIFY_PARTIAL with replay and scores not run, 03 FAIL_INTEGRITY",
          [aft[k]["status"] for k in ("01", "02", "03")] == ["PASS", "VERIFY_PARTIAL", "FAIL_INTEGRITY"]
          and [aft[k]["not_run"] for k in ("01", "02", "03")] == [[], ["replay", "scores"], []])
    same = all({f: v for f, v in aft[k].items() if f not in ("status", "not_run", "answers")}
               == {f: v for f, v in pub[k].items() if f not in ("status", "answers")} for k in pub)
    check("the two sets differ only in run 02's status and in not_run", same and aft["01"]["status"] == pub["01"]["status"]
          and aft["03"]["status"] == pub["03"]["status"])
    check("the four columns, as the table in the fixture's README",
          [tuple(pub[k]["four_column_checks"][c] for c in kc.COLUMNS) for k in ("01", "02", "03")]
          == [("passed",) * 4, ("passed", "passed", "passed", "never_ran"), ("passed", "failed", "never_ran", "never_ran")])
    check("checks in order, with their result: run 01 has five, run 02 three, run 03 two",
          [len(pub[k]["checks"]) for k in ("01", "02", "03")] == [5, 3, 2]
          and pub["03"]["checks"] == [["digest", True], ["registry", False]])
    check("the registry digests the runner recomputed: 01 and 02 the matching registry, 03 the drifted one",
          pub["01"]["registry_recomputed_digest"] == pub["02"]["registry_recomputed_digest"]
          == "f5d2b041ef6dfb7ff09b560596cb257c723f75c9de059905c38208484b522bce"
          and pub["03"]["registry_recomputed_digest"] == "0baabe15ed1e6b8bf45876414d0712cfe1d86ec3427626f7a6df3e2e95a27b70"
          and [pub[k]["runtime_supplied"] for k in ("01", "02", "03")] == [True, False, True])
    check("one receipt for all three runs, with its sha256 and id",
          {pub[k]["receipt_sha256"] for k in pub} == {"b832f329be76f29934e1a9054b10e2bb232f253f987a682f942f378ad25cae7d"}
          and C["receipt_id"] == "kvrx-f03661a42af5915ac4a0a8543acb0def8408e175557f8e28e6e679ae23c05968")
    src = C["source"]
    check("the pin names the author's folder and commit, with the nine files and their lengths",
          src["commit"] == PIN and NAME.endswith(PIN[:8]) and src["folder"] == FOLDER and len(src["files"]) == 9
          and src["files"]["run_kvrm_reference.py"] == {"sha256": "a0031770800ba3f1455367c5f5c3d3058337198d938bc1ff93c0692d41643da4", "bytes": 7183}
          and src["files"]["runtime.py"]["sha256"].startswith("da9b222b2d17") and set(src["inputs"]) < set(src["files"])
          and "expected_kvrm_results.json" not in src["inputs"] and src["runner"] not in src["inputs"])
    check("the after-fix set names the author's commit", C["answers"]["after-d66aa464"]["commit"] == FIX)
    check("the batch carries the run names and nothing about the answers",
          batch == batch2 == [{"name": "01"}, {"name": "02"}, {"name": "03"}])
    try:
        kc.load(NAME, "tomorrow")
        refused = False
    except ValueError:
        refused = True
    check("an answer set the corpus does not hold is refused", refused)
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, "expected"))
        raw = open(os.path.join(HERE, "expected", kc.FILES[NAME][0]), "rb").read()
        open(os.path.join(t, "expected", kc.FILES[NAME][0]), "wb").write(raw.replace(b"VERIFY_PARTIAL", b"PASS", 1))
        saved = kc.HERE
        kc.HERE = t
        try:
            kc.load(NAME)
            refused = False
        except ValueError:
            refused = True
        kc.HERE = saved
        check("a pinned file changed by one word is refused before anything runs", refused)
    for what, fn in (("a run without a status", lambda d: d["answers"]["published"]["cases"][0].pop("status")),
                     ("a status nobody knows", lambda d: d["answers"]["published"]["cases"][0].update(status="OK")),
                     ("a run named twice", lambda d: d["answers"]["published"]["cases"][1].update(name="01")),
                     ("not_run in the published set", lambda d: d["answers"]["published"]["cases"][1].update(not_run=[])),
                     ("no not_run in the after-fix set", lambda d: d["answers"]["after-d66aa464"]["cases"][1].pop("not_run")),
                     ("a check result that is not true or false", lambda d: d["answers"]["published"]["cases"][0]["checks"][0].__setitem__(1, 1)),
                     ("a default set the corpus does not hold", lambda d: d.update(default_answers="other")),
                     ("a malformed receipt id", lambda d: d.update(receipt_id="kvrx-short"))):
        d = copy.deepcopy(C)
        fn(d)
        try:
            for a in (None, "after-d66aa464"):
                kc.from_doc(d, a, 3)
            refused = False
        except ValueError:
            refused = True
        check("a corpus document with %s is refused" % what, refused)

    # ---- the referee ----
    for label, cases in (("published", pub), ("after-d66aa464", aft)):
        res = kc.score(NAME, cases, answers(cases), 3)
        nf = 13 if label == "published" else 14
        check("%s: its own answers reproduce 3 of 3, with %d findings each" % (label, nf),
              res["reproduced"] == res["of"] == 3 and all(len(v["findings"]) == nf for v in res["per_vector"].values()), res)
    res = kc.score(NAME, aft, answers(aft), 3)
    check("run 02's status is shown beside the result", res.get("watch") == {"run 02 status": "VERIFY_PARTIAL"})
    res = kc.score(NAME, pub, answers(aft), 3)
    check("the answers after the fix, read against the published set, fail run 02 on its status only",
          res["reproduced"] == 2 and res["per_vector"]["02"]["result"] == "differs: status" and res["watch"] == {"run 02 status": "VERIFY_PARTIAL"}, res)
    res = kc.score(NAME, aft, answers(pub), 3)
    check("the published answers, read against the set after the fix, fail run 02 on its status and not_run",
          res["reproduced"] == 2 and res["per_vector"]["02"]["result"] == "differs: status, not_run", res)

    def broken(fn, cases=aft):
        a = answers(cases)
        fn(a)
        return kc.score(NAME, cases, a, 3)
    r = broken(lambda a: a["03"]["checks"].append(["gate_trace", True]))
    check("a program in which gate_trace runs in run 03 fails run 03 on its checks", r["reproduced"] == 2
          and r["per_vector"]["03"]["result"] == "differs: checks", r)
    r = broken(lambda a: a["02"].update(not_run=["scores", "replay"]))
    check("not_run in another order fails the run", r["per_vector"]["02"]["result"] == "differs: not_run")
    r = broken(lambda a: a["01"]["checks"].__setitem__(4, ["scores", False]))
    check("one check that failed fails the run on its checks", r["per_vector"]["01"]["result"] == "differs: checks")
    r = broken(lambda a: a["02"].update(not_run=["replay, scores"]))
    check("not_run is compared as a list, not as the text it is shown as", r["per_vector"]["02"]["result"] == "differs: not_run")
    r = broken(lambda a: a["01"].update(not_run=["(none)"]))
    check("a not_run of one name that reads like empty is not empty", r["per_vector"]["01"]["result"] == "differs: not_run")
    r = broken(lambda a: a["03"].update(checks=[["digest:passed, registry", False]]))
    check("checks are compared as a list, not as the text they are shown as", r["per_vector"]["03"]["result"] == "differs: checks")
    r = broken(lambda a: a["01"]["checks"].reverse())
    check("the same checks in another order fail the run", r["per_vector"]["01"]["result"] == "differs: checks")
    r = broken(lambda a: a["03"]["four_column_checks"].update(gate_trace="passed"))
    check("a column that moved fails the run on that column", r["per_vector"]["03"]["result"] == "differs: gate_trace")
    r = broken(lambda a: a["01"].update(registry_recomputed_digest="0" * 64))
    check("another registry digest fails the run", r["per_vector"]["01"]["result"] == "differs: registry_recomputed_digest")
    r = broken(lambda a: [x.update(receipt_sha256="1" * 64) for x in a.values()])
    check("another receipt fails every run", r["reproduced"] == 0)
    r = broken(lambda a: a["02"].update(runtime_supplied=1))
    check("runtime_supplied must be false itself, not a number equal to it", r["per_vector"]["02"]["result"] == "differs: runtime_supplied")
    r = broken(lambda a: a["02"].update(runtime_supplied=0))
    check("runtime_supplied must be false itself, not 0", r["per_vector"]["02"]["result"] == "differs: runtime_supplied")
    r = broken(lambda a: a["01"].update(exit=False))
    check("the exit code must be the number 0, not false", r["per_vector"]["01"]["result"] == "differs: exit")
    r = broken(lambda a: a["01"].update(exit=1))
    check("the runner's exit code other than 0 fails the run", r["per_vector"]["01"]["result"] == "differs: exit")
    r = broken(lambda a: a["01"].update(run_id="run_01_other"))
    check("another run id fails the run", r["per_vector"]["01"]["result"] == "differs: run_id")
    r = broken(lambda a: a["02"].update(checks="digest, registry"))
    check("checks that are not a list of [name, result] fail the run", r["per_vector"]["02"]["result"] == "differs: checks")
    r = broken(lambda a: a["02"].update(status="PASS <b>"))
    check("a status the corpus does not know is shown as something else, never as the text it wrote",
          r["watch"] == {"run 02 status": "something else"} and r["reproduced"] == 2)
    r = broken(lambda a: a.pop("03"))
    check("a missing run counts against the program", r["reproduced"] == 2 and r["per_vector"]["03"]["problem"] == "missing")
    r = broken(lambda a: a.update({"02": {"error": "boom"}}))
    check("an error is recorded as the problem", r["per_vector"]["02"]["problem"] == "error: boom" and r["reproduced"] == 2)
    r = broken(lambda a: a.update({"04": a["01"]}))
    check("an extra run is listed", r.get("extra_cases") == ["04"])
    r = broken(lambda a: a["01"].update(code={"run_kvrm_reference.py": "ab" * 32}))
    check("the code's sha256 is kept beside the findings, never scored", r["reproduced"] == 3 and "code" in r["per_vector"]["01"])
    check("no output, or one that is not an object, reproduces nothing and says why",
          kc.score(NAME, aft, None, 3)["reproduced"] == 0 and "problem" in kc.score(NAME, aft, [1], 3)
          and kc.score(NAME, aft, None, 3)["watch"] == {"run 02 status": "not answered"})

    # ---- the adapter, end to end, on a made-up runner in folders on disk (no git, no pip) ----
    with tempfile.TemporaryDirectory() as t:
        pinned = tree(os.path.join(t, "pinned"))
        tar = os.path.join(t, "pinned.tar")
        with tarfile.open(tar, "w") as tf:   # as git archive gives it: the folders on the way, then the folder
            tf.add(os.path.join(pinned, FOLDER), arcname=FOLDER)
        site = os.path.join(t, "site")
        os.makedirs(site)
        open(os.path.join(site, "fakedep.py"), "w", encoding="utf-8", newline="\n").write("")
        doc = copy.deepcopy(C)
        doc["corpus"] = "test-made-up"
        here = os.path.join(pinned, FOLDER)
        doc["source"]["files"] = {n: {"sha256": hashlib.sha256(open(os.path.join(here, n), "rb").read()).hexdigest(),
                                      "bytes": os.path.getsize(os.path.join(here, n))}
                                  for n in list(INPUTS) + ["run_kvrm_reference.py"]}
        rid = "kvrx-" + "f" * 64
        doc["receipt_id"] = rid
        rsha = hashlib.sha256(open(os.path.join(here, "receipt.json"), "rb").read()).hexdigest()
        dm = hashlib.sha256(INPUTS["registry_match.json"]).hexdigest()
        dd = hashlib.sha256(INPUTS["registry_drifted.json"]).hexdigest()
        for sname in ("published", "after-d66aa464"):
            for c in doc["answers"][sname]["cases"]:
                c.update(receipt_sha256=rsha, registry_recomputed_digest=dd if c["name"] == "03" else dm)
        cpath = os.path.join(t, "corpus.json")
        json.dump(doc, open(cpath, "w", encoding="utf-8", newline="\n"))
        tpub, _ = kc.from_doc(doc, None, 3)
        taft, _ = kc.from_doc(doc, "after-d66aa464", 3)

        def checkout(tag, **kw):
            d = tree(os.path.join(t, tag), **kw)
            return d

        ctl = checkout("control")
        before = sorted(os.listdir(ctl))
        code, said, got, err = adapter(ctl, cpath, t, "control", tar, site)
        res = kc.score(doc["corpus"], tpub, got, 3)
        check("control row: the pinned code and runner over the pinned inputs give the published answers, 3 of 3",
              code == 0 and res["reproduced"] == 3 and res["watch"] == {"run 02 status": "PASS"}, (said, err, res))
        check("control row: the adapter records the runner's sha256 and the code's receipt.py beside the answers",
              got and got["01"]["code"]["run_kvrm_reference.py"] == doc["source"]["files"]["run_kvrm_reference.py"]["sha256"]
              and len(got["01"]["code"]["kvrm_ai/receipt.py"]) == 64)
        check("control row: the adapter adds only its own copy to the row's checkout, and the fixture holds no answer file",
              sorted(os.listdir(ctl)) == sorted(before + [".tsunagi-kvrm"])
              and not os.path.exists(os.path.join(ctl, FOLDER, "expected_kvrm_results.json")), os.listdir(ctl))
        check("control row: the made-up package came from the site the setup prepared (only it is on PYTHONPATH)",
              os.path.isfile(os.path.join(ctl, ".tsunagi-kvrm", "site", "fakedep.py")))

        cur = checkout("current", fixed=True)
        for n in ("receipt.json", "registry_drifted.json"):   # the newest commit changed inputs: the pinned ones are read
            open(os.path.join(cur, FOLDER, n), "w", encoding="utf-8", newline="\n").write('{"changed": "after the pin"}')
        code, said, got, err = adapter(cur, cpath, t, "current", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("current row: the newest code (with the fix) over the pinned inputs, even where the newest commit changed them: 3 of 3 after the fix",
              code == 0 and res["reproduced"] == 3 and res["watch"] == {"run 02 status": "VERIFY_PARTIAL"}, (said, err, res))
        res = kc.score(doc["corpus"], tpub, got, 3)
        check("current row: read against the published file instead, the author's own fix would be a difference on run 02",
              res["reproduced"] == 2 and res["per_vector"]["02"]["result"] == "differs: status", res)
        code, said, got, err = adapter(checkout("current-old"), cpath, t, "current-old", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("current row: code that says PASS for run 02 again fails run 02 on its status and not_run",
              res["reproduced"] == 2 and res["per_vector"]["02"]["result"] == "differs: status, not_run", res)

        for kw, run, finding in (({"fixed": True, "brk": "03-gate-trace-runs"}, "03", "checks, gate_trace"),
                                 ({"fixed": True, "brk": "not-run-order"}, "02", "not_run"),
                                 ({"fixed": True, "brk": "scores-fail"}, "01", "status, checks, selector_scores"),
                                 ({"fixed": True, "runner_brk": "registry-digest"}, "01", "registry_recomputed_digest"),
                                 ({"fixed": True, "runner_brk": "runtime-flag"}, "02", "runtime_supplied")):
            tag = "cur-" + (kw.get("brk") or kw.get("runner_brk"))
            code, said, got, err = adapter(checkout(tag, **kw), cpath, t, tag, tar, site)
            res = kc.score(doc["corpus"], taft, got, 3)
            pv = res["per_vector"]
            check("current row, broken on purpose (%s): run %s fails on %s and the others pass" % (tag[4:], run, finding),
                  code == 0 and res["reproduced"] == 2 and pv[run]["result"] == "differs: " + finding
                  and all(pv[k]["ok"] for k in pv if k != run), (said, err, res))
        code, said, got, err = adapter(checkout("cur-message", fixed=True, brk="message"), cpath, t, "cur-message", tar, site)
        check("messages are not compared: new wording still passes 3 of 3",
              kc.score(doc["corpus"], taft, got, 3)["reproduced"] == 3)
        code, said, got, err = adapter(checkout("cur-exit", fixed=True, runner_brk="exit-1"), cpath, t, "cur-exit", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a runner that writes its file and exits 1 fails every run on its exit code",
              res["reproduced"] == 0 and all(v["result"] == "differs: exit" for v in res["per_vector"].values()), res)
        code, said, got, err = adapter(checkout("cur-none", fixed=True, runner_brk="writes-nothing"), cpath, t, "cur-none", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a runner that writes no file fails every run and says so",
              res["reproduced"] == 0 and "wrote no readable expected_kvrm_results.json" in res["per_vector"]["01"]["problem"], res)
        code, said, got, err = adapter(checkout("cur-drop", fixed=True, runner_brk="drop-03"), cpath, t, "cur-drop", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a run the runner no longer writes fails that run and says so",
              res["reproduced"] == 2 and "wrote no run 03" in res["per_vector"]["03"]["problem"], res)
        code, said, got, err = adapter(checkout("cur-twice", fixed=True, runner_brk="01-twice"), cpath, t, "cur-twice", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a run the runner writes twice fails that run and says so, whichever came first",
              res["reproduced"] == 2 and "more than once" in res["per_vector"]["01"]["problem"], res)
        pre = copy.deepcopy(doc)
        pre["source"]["inputs"].append("expected_kvrm_results.json")
        pre["source"]["files"]["expected_kvrm_results.json"] = doc["source"]["files"]["README.md"]
        ppath = os.path.join(t, "pre.json")
        json.dump(pre, open(ppath, "w", encoding="utf-8", newline="\n"))
        prew = checkout("cur-pre", fixed=True)
        shutil.copyfile(os.path.join(prew, FOLDER, "README.md"), os.path.join(pinned, FOLDER, "expected_kvrm_results.json"))
        with tarfile.open(os.path.join(t, "pre.tar"), "w") as tf:
            tf.add(os.path.join(pinned, FOLDER), arcname=FOLDER)
        os.remove(os.path.join(pinned, FOLDER, "expected_kvrm_results.json"))
        code, said, got, err = adapter(prew, ppath, t, "cur-pre", os.path.join(t, "pre.tar"), site)
        check("a copy that would hold the answer file before the run is refused, and nothing runs",
              code == 0 and got and all(v == {"error": "the copy holds expected_kvrm_results.json before the run"} for v in got.values()), (said, got))
        gone = checkout("cur-gone", fixed=True)
        os.remove(os.path.join(gone, FOLDER, "run_kvrm_reference.py"))
        code, said, got, err = adapter(gone, cpath, t, "cur-gone", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a runner no longer in the folder at the newest commit fails every run and says so",
              res["reproduced"] == 0 and "run_kvrm_reference.py is not at" in res["per_vector"]["01"]["problem"], res)
        gone = checkout("cur-nocode", fixed=True)
        shutil.rmtree(os.path.join(gone, "kvrm-core"))
        code, said, got, err = adapter(gone, cpath, t, "cur-nocode", tar, site)
        res = kc.score(doc["corpus"], taft, got, 3)
        check("a code directory no longer in the newest commit fails every run and says so",
              res["reproduced"] == 0 and "kvrm-core/src is not a directory" in res["per_vector"]["01"]["problem"], res)

        bad = copy.deepcopy(doc)
        bad["source"]["files"]["runtime.py"]["sha256"] = "1" * 64
        bpath = os.path.join(t, "bad.json")
        json.dump(bad, open(bpath, "w", encoding="utf-8", newline="\n"))
        code, said, got, _ = adapter(checkout("refused"), bpath, t, "refused", tar, site)
        check("setup refuses a pinned folder whose files are not the ones the corpus names: that night is not checked",
              code != 0 and got is None and "not checked" in said and "runtime.py" in said, said)
        bad["source"]["files"]["runtime.py"] = dict(doc["source"]["files"]["runtime.py"], bytes=doc["source"]["files"]["runtime.py"]["bytes"] + 1)
        json.dump(bad, open(bpath, "w", encoding="utf-8", newline="\n"))
        code, said, got, _ = adapter(checkout("refused2"), bpath, t, "refused2", tar, site)
        check("and one whose length is not the corpus's", code != 0 and "runtime.py" in said, said)
        for what, member in (("a path that climbs out", "../outside.txt"), ("a path outside the folder", "docs/other.txt"),
                             ("a path that climbs out from inside the folder", FOLDER + "/../../../outside.txt"),   # from .tsunagi-kvrm/fixture: t/outside.txt
                             ("an absolute path", "/tmp/outside-kvrm.txt")):
            evil = os.path.join(t, "evil.tar")
            with tarfile.open(evil, "w") as tf:
                tf.add(os.path.join(pinned, FOLDER), arcname=FOLDER)
                info = tarfile.TarInfo(member)
                info.size = 1
                tf.addfile(info, io.BytesIO(b"x"))
            code, said, got, _ = adapter(checkout("evil-%d" % len(member)), cpath, t, "evil", evil, site)
            check("setup refuses a tree holding %s, and writes nothing there" % what,
                  code != 0 and "not checked" in said and not os.path.exists(os.path.join(t, "outside.txt")), said)
        evil = os.path.join(t, "link.tar")
        with tarfile.open(evil, "w") as tf:
            tf.add(os.path.join(pinned, FOLDER), arcname=FOLDER)
            info = tarfile.TarInfo(FOLDER + "/link")
            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tf.addfile(info)
        code, said, got, _ = adapter(checkout("link"), cpath, t, "link", evil, site)
        check("setup refuses a link in the pinned tree", code != 0 and "not a plain file" in said, said)
        out = os.path.join(t, "nosetup-out.json")
        json.dump([{"name": "01"}], open(os.path.join(t, "nosetup-in.json"), "w", encoding="utf-8", newline="\n"))
        subprocess.run([sys.executable, "-I", "-B", ADAPTER, "run", cpath, os.path.join(t, "nosetup-in.json"), out],
                       cwd=checkout("nosetup"), capture_output=True, text=True, timeout=120, encoding="utf-8")
        check("run without setup writes an error for every run and runs nothing",
              json.load(open(out, encoding="utf-8")) == {"01": {"error": "not checked: the pinned fixture was not prepared (setup did not run)"}})

        # pip that cannot reach PyPI: the setup is not checked, with pip's words, and the board calls it a failed fetch
        fake = os.path.join(t, "fakepy")
        open(fake, "w", encoding="utf-8", newline="\n").write("#!/bin/sh\necho 'WARNING: Retrying ... ReadTimeoutError' >&2\n"
                              "echo 'ERROR: Could not fetch URL https://pypi.org/simple/numpy/' >&2\nexit 1\n")
        os.chmod(fake, 0o755)
        if os.name != "nt":
            p = subprocess.run([sys.executable, "-I", "-B", "-c",
                                "import importlib.util,sys;s=importlib.util.spec_from_file_location('a',%r);m=importlib.util.module_from_spec(s);"
                                "s.loader.exec_module(m);m.install(%r,python=%r)" % (ADAPTER, os.path.join(t, "pipsite"), fake)],
                               capture_output=True, text=True, timeout=60, encoding="utf-8")
        else:   # Windows starts no #! script: the same pip, failing with the same words, stands in for subprocess.run itself
            p = subprocess.run([sys.executable, "-I", "-B", "-c",
                                "import importlib.util,subprocess,sys;s=importlib.util.spec_from_file_location('a',%r);m=importlib.util.module_from_spec(s);"
                                "s.loader.exec_module(m);m.subprocess.run=lambda a,**k:subprocess.CompletedProcess(a,1,'',"
                                "'WARNING: Retrying ... ReadTimeoutError\\nERROR: Could not fetch URL https://pypi.org/simple/numpy/\\n');"
                                "m.install(%r,python=%r)" % (ADAPTER, os.path.join(t, "pipsite"), fake)],
                               capture_output=True, text=True, timeout=60, encoding="utf-8")
        check("pip failing: setup exits, not checked, with pip's own words" + ("" if os.name != "nt" else
              " (Windows: pip's answer is made up, no process was started for it)"),
              p.returncode != 0 and "not checked: the pinned packages" in p.stderr and "Could not fetch URL" in p.stderr, p.stderr)
        check("pip failing on the network: the board's reason says a fetch over the network failed",
              rb.FETCH_REASON.match(rb.setup_failed_reason(p.returncode, p.stderr, p.stdout)) is not None,
              rb.setup_failed_reason(p.returncode, p.stderr, p.stdout))
        check("the adapter installs with hashes required, wheels only, no dependency resolution, into the row's own directory",
              all(x in open(ADAPTER, encoding="utf-8").read() for x in ('"--require-hashes"', '"--only-binary=:all:"', '"--no-deps"', '"--target"')))

        # the whole board, run_board() itself, on the two rows: the made-up corpus pinned in place of the real one
        os.makedirs(os.path.join(t, "board", "expected"))
        raw = open(cpath, "rb").read()
        open(os.path.join(t, "board", "expected", "made-up.json"), "wb").write(raw)
        saved = (rb.KVRMREF.HERE, rb.KVRMREF.FILES, rb.KVRMREF.CORPORA)
        rb.KVRMREF.HERE = os.path.join(t, "board")
        rb.KVRMREF.FILES = {"test-made-up": ("made-up.json", hashlib.sha256(raw).hexdigest())}
        rb.KVRMREF.CORPORA = {"test-made-up": 3}

        def board(tag, ctl_dir, cur_dir, ctl_tar=tar, cur_answers="after-d66aa464"):
            def impl(iid, d, tr, extra, ans):
                a = [sys.executable, "-I", "-B", "@board/adapters/kvrm_reference.py"]
                r = {"corpus": "test-made-up", "cwd": d, "setup": a + ["setup", cpath, "--from-tar", tr, "--site-from", site],
                     "cmd": a + ["run", cpath, "@in", "@out"], "parse": "batch_kvrm_reference_referee", "total": 3}
                if ans:
                    r["answers"] = ans
                return dict({"id": iid, "ours": False, "author": "a", "repo": None, "language": "Python", "runs": [r]}, **extra)
            spec_t = {"implementations": [impl(CONTROL, ctl_dir, ctl_tar, {}, None),
                                          impl(CURRENT, cur_dir, tar, {"control": CONTROL}, cur_answers)], "pairs": []}
            return rb.run_board(spec_t, os.path.join(t, "ext-" + tag))[0]
        try:
            rows = board("good", checkout("b-ctl"), checkout("b-cur", fixed=True))
            check("run_board: both rows pass 3 of 3, scored by the board: the control on the published answers (02 PASS), the current after the fix (02 VERIFY_PARTIAL)",
                  [(r["status"], r.get("passed"), r.get("reproduced"), r["scored_by"]) for r in rows] == [("ran", True, 3, "board")] * 2
                  and [r["watch"] for r in rows] == [{"run 02 status": "PASS"}, {"run 02 status": "VERIFY_PARTIAL"}], rows)
            rows = board("cur-old", checkout("b2-ctl"), checkout("b2-cur"))
            check("run_board: a current program that says PASS for run 02 again is a FAIL 2 of 3 beside a passing control",
                  rows[0]["passed"] and rows[1]["status"] == "ran" and rows[1]["passed"] is False and rows[1]["reproduced"] == 2
                  and rows[1]["per_vector"]["02"]["findings"]["status"]["result"] == "PASS", rows[1])
            rows = board("ctl-broken", checkout("b3-ctl", fixed=True), checkout("b3-cur", fixed=True))
            check("run_board: when the control fails, the current row is not checked, though its own run matched",
                  rows[0]["passed"] is False and rows[1]["status"] == "not_run" and "per_vector" not in rows[1]
                  and rows[1]["reason"].startswith("not checked: the control row"), rows)
            rows = board("ctl-refused", checkout("b4-ctl"), checkout("b4-cur", fixed=True), ctl_tar=os.path.join(t, "link.tar"))
            check("run_board: a control whose pinned tree is refused is not run, and the current row is not checked",
                  [r["status"] for r in rows] == ["not_run", "not_run"] and "not checked" in rows[0]["reason"]
                  and rows[1]["reason"].startswith("not checked: the control row"), rows)
            rows = board("bad-answers", checkout("b5-ctl"), checkout("b5-cur", fixed=True), cur_answers="tomorrow")
            check("run_board: a run that names answers the corpus does not hold is not run, and says so",
                  rows[0]["passed"] and rows[1]["status"] == "not_run" and "does not hold" in rows[1]["reason"], rows[1])
        finally:
            rb.KVRMREF.HERE, rb.KVRMREF.FILES, rb.KVRMREF.CORPORA = saved

    # ---- the board: the registry rows, the gate, the table, the packages, the outside list ----
    check("run_board scores the corpus itself", "batch_kvrm_reference_referee" in rb.BOARD_SCORED and NAME in rb.KVRMREF.CORPORA)
    spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
    reg = {i["id"]: i for i in spec["implementations"]}
    c, u = reg.get(CONTROL), reg.get(CURRENT)
    check("two registry rows: the control pinned at the corpus's commit, the current at the default head naming its control",
          c and u and c.get("pin") == src["commit"] and "pin" not in u and u.get("control") == CONTROL
          and c["repo"] == u["repo"] == src["repo"] and "control" not in c and c["license"] == u["license"] == "MIT")
    runs = [r for i in (c or {}, u or {}) for r in i.get("runs", [])]
    check("both run the corpus through the board's adapter, with its setup, counting all three runs",
          len(runs) == 2 and all(r["corpus"] == NAME and r["parse"] == "batch_kvrm_reference_referee" and r["total"] == 3
                                 and r["cmd"][:5] == ["python3", "-I", "-B", "@board/adapters/kvrm_reference.py", "run"]
                                 and r["setup"][4] == "setup" and len(r["setup"]) == 6 for r in runs))
    check("the control is compared with the published answers, the current with the answers after d66aa464",
          "answers" not in runs[0] and runs[1].get("answers") == "after-d66aa464")
    words = ((c or {}).get("note", "") + " " + (u or {}).get("note", "")).lower()
    check("the rows' notes ask the author's question, name the fix and say what a pass does not show",
          "gives, tonight, the answers its author published" in words and "not a certification or a ranking" in words
          and "d66aa464" in words and "nosai-federation/community#17" in words
          and not any(w in words.replace("a certification or a ranking", "") for w in ("proof", "certif", "rank", "endorse")))
    dash = re.compile("[\u2012\u2013\u2014\u2015\u2212]")
    texts = [open(os.path.join(HERE, f), encoding="utf-8").read() for f in
             ("kvrm_reference_corpus.py", "adapters/kvrm_reference.py", "kvrm_reference_corpus_test.py",
              "requirements/kvrm.txt", "expected/" + kc.FILES[NAME][0])]
    check("no dash in the new files or the notes", not any(dash.search(x) for x in texts + [words]))

    def row(iid, status="ran", passed=True):
        r = {"implementation": iid, "ours": False, "corpus": NAME, "commit": "a" * 40, "pinned": iid == CONTROL, "mode": "rerun",
             "scored_by": "board", "expected_total": 3, "status": status}
        if status == "ran":
            r.update({"passed": passed, "reproduced": 3 if passed else 2, "of": 3, "per_vector": {}, "exit": 0, "seconds": 1.0})
        else:
            r["reason"] = "setup failed"
        return r
    rows = rb.control_gate(spec, [row(CONTROL), row(CURRENT, passed=False)])
    check("gate: with the control passing, the current row keeps its own result, a failure included",
          rows[1]["status"] == "ran" and rows[1]["passed"] is False)
    rows = rb.control_gate(spec, [row(CONTROL, passed=False), row(CURRENT)])
    check("gate: with the control failing, the current row is not checked and keeps none of its answers",
          rows[1]["status"] == "not_run" and "per_vector" not in rows[1] and rows[1]["reason"].startswith("not checked: the control row " + CONTROL))
    board = {"board_sha256": "0" * 64, "measured_at": "2026-12-27T00:00:00Z",
             "summary": {"passed": 1, "runs": 1, "outside_passed": 1}, "pairs": [],
             "implementations": {CURRENT: {"author": "robertcprice", "repo": u["repo"] if u else ""}},
             "runs": [dict(row(CURRENT), watch={"run 02 status": "VERIFY_PARTIAL"})]}
    md = rb.to_md(board)
    check("the table shows run 02's status beside the result", "pass 3/3 (run 02 status: VERIFY_PARTIAL)" in md, md[-600:])

    req = open(os.path.join(HERE, "requirements", "kvrm.txt"), encoding="utf-8").read()
    pins = dict(re.findall(r"^([a-z0-9-]+)==([0-9.]+) \\$", req, re.M))
    check("the packages are pinned at the versions of the author's requirements-lock.txt, with every one scikit-learn needs",
          pins == {"annotated-types": "0.7.0", "joblib": "1.5.3", "narwhals": "2.22.1", "numpy": "2.4.6", "pydantic": "2.13.4",
                   "pydantic-core": "2.46.4", "scikit-learn": "1.9.0", "scipy": "1.17.1", "threadpoolctl": "3.6.0",
                   "typing-extensions": "4.15.0", "typing-inspection": "0.4.2"}, pins)
    blocks = re.split(r"\n(?=[a-z])", req[req.index("\nannotated-types") + 1:])
    check("every package line carries sha256 hashes and nothing else",
          len(blocks) == 11 and all(re.fullmatch(r"[a-z0-9-]+==[0-9.]+ \\\n(    --hash=sha256:[0-9a-f]{64} \\\n)*    --hash=sha256:[0-9a-f]{64}\n?", b)
                                    for b in blocks), blocks[:1])

    sys.path.insert(0, os.path.join(HERE, "selftest"))
    sys.path.insert(0, HERE)
    import ci_run
    import outside_rows
    commits = {"implementations": {CURRENT: {"commit": "9" * 40}}}
    jobs = [j for j in outside_rows.jobs(spec, commits, "board") if j["repository"] == "robertcprice/KVRM"]
    check("tsunagi-conformance-outside calls robertcprice/KVRM once, without a row, at the commit the board ran",
          jobs == [{"name": "robertcprice/KVRM", "repository": "robertcprice/KVRM", "ref": "9" * 40, "row": ""}], jobs)
    check("and leaves it out until a nightly board has run it",
          not [j for j in outside_rows.jobs(spec, {"implementations": {}}, "board") if j["repository"] == "robertcprice/KVRM"])
    ids, left = ci_run.rows_of(spec, "https://github.com/robertcprice/KVRM")
    one = ci_run.rows_spec(spec, ids)
    got = {i["id"]: i for i in one["implementations"]}
    check("the one file an author copies runs the current row and brings the control along at its pin",
          ids == [CURRENT] and left == [CONTROL] and sorted(got) == [CONTROL, CURRENT] and got[CONTROL].get("pin") == PIN
          and "pin" not in got[CURRENT] and got[CURRENT]["runs"][0].get("answers") == "after-d66aa464")
    check("a single row can be scored on the corpus, on its published answers", ci_run.corpora(ci_run.board_module()).get(NAME)
          == ("batch_kvrm_reference_referee", 3))

    print("")
    if FAILS:
        print("FAIL %d of %d (kvrm reference corpus)" % (len(FAILS), COUNT[0]))
        return 1
    print("ALL PASS (kvrm reference corpus: %d checks)" % COUNT[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
