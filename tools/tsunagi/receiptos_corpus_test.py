"""Offline checks of the repeated exercise nosai-kvrm-receiptos-v1-1691f0d0: python3 -I tools/tsunagi/receiptos_corpus_test.py

No network and none of the author's code: the referee (receiptos_corpus.py) is given the published answers, then answers
broken one way at a time. The adapter (adapters/receiptos_batch.py) is run end to end on a made-up program of the same
shape, in folders on disk standing for the pinned commit and a newer one, as the control row and the current row would
run it; evaluators broken on purpose must make the current row fail on the run they break. The adapter's own way to the
pinned tree (git fetch and git archive in the row's checkout) is not run here: the pull request preview runs both rows.
The control gate in run_board.py and the two registry rows are checked last. Needs node.
"""
import copy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "nosai-kvrm-receiptos-v1-1691f0d0"
ADAPTER = os.path.join(HERE, "adapters", "receiptos_batch.py")
CONTROL, CURRENT = "pipavlo82-receiptos-v1-control", "pipavlo82-receiptos-v1-current"
FAILS = []
COUNT = [0]


def check(what, cond, detail=""):
    COUNT[0] += 1
    print(("ok  " if cond else "NG  ") + what + ("" if cond else "  " + str(detail)[-800:]))
    if not cond:
        FAILS.append(what)


def by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def published(cases):
    """The answers the author published, in the shape the adapter writes."""
    out = {}
    for k, c in cases.items():
        out[k] = {"files": copy.deepcopy(c["files"]), "checks": dict(c["checks"]), "outcome": c["outcome"],
                  "reasonCode": c["reasonCode"], "selectorInvoked": c["selectorInvoked"],
                  "audit": {"outcome": c["outcome"], "result_digest_matches": True}, "audit_summary": c["audit_summary"]}
    return out


# ---- a made-up program of the same shape (this test's own code, not the author's) -----------------------------------
STATES = {"01": (["passed", "passed", "passed", "passed"], "VERIFIED", "ALL_FOUR_PASSED", True),
          "02": (["passed", "passed", "passed", "never_ran"], "UNVERIFIABLE", "RUNTIME_WITHHELD", False),
          "03": (["passed", "failed", "never_ran", "never_ran"], "REFUTED", "REGISTRY_MISMATCH", False)}
NAMES = ["receipt_digest", "registry_binding", "gate_trace", "selector_scores"]

CHECK_PY = r'''import hashlib, json, os, sys
STATES = %r
NAMES = %r
BREAK = %r
def files(run):
    st, outcome, code, sel = STATES[run]
    checks = dict(zip(NAMES, st))
    if BREAK == "02-verified" and run == "02":
        outcome, code = "VERIFIED", "ALL_FOUR_PASSED"
    if BREAK == "03-gate-trace-runs" and run == "03":
        checks["gate_trace"] = "passed"
    ev = json.dumps({"run": run, "input": "evidence of run " + run}, sort_keys=True).encode()
    if BREAK == "one-byte" and run == "01":
        ev = ev[:-1] + b" "
    res = json.dumps({"checks": checks, "outcome": outcome, "reasonCode": code, "selectorInvoked": sel}, sort_keys=True).encode()
    rec = json.dumps({"run": run, "resultDigest": hashlib.sha256(res).hexdigest()}, sort_keys=True).encode()
    return {"evidence.json": ev, "receipt.json": rec, "result.json": res}
if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--emit":
        for run in sorted(STATES):
            d = os.path.join(sys.argv[2], "records", run)
            os.makedirs(d)
            for n, b in files(run).items():
                open(os.path.join(d, n), "wb").write(b)
    else:
        print("12/12 check states agree")
'''

AUDIT_MJS = r'''import fs from "node:fs";
import crypto from "node:crypto";
let n = 0;
for (const run of ["01", "02", "03"]) {
  const res = fs.readFileSync(`records/${run}/result.json`);
  const rec = JSON.parse(fs.readFileSync(`records/${run}/receipt.json`, "utf8"));
  const r = JSON.parse(res);
  if (crypto.createHash("sha256").update(res).digest("hex") !== rec.resultDigest) throw new Error("digest");
  n += 3;
  console.log(`${run} ${r.outcome} ${rec.resultDigest}`);
}
console.log(`${n}/9 canonical files match. Selector invoked once.`);
'''


def program(folder, brk=None):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "check.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(CHECK_PY % (STATES, NAMES, brk))
    with open(os.path.join(folder, "audit.mjs"), "w", encoding="utf-8", newline="\n") as f:
        f.write(AUDIT_MJS.replace("${run} ${r.outcome} ${rec.resultDigest}",
                                  "${run} ${r.outcome} ${run === \"02\" ? \"0\".repeat(64) : rec.resultDigest}")
                if brk == "audit-wrong-digest" else AUDIT_MJS)


def adapter(cwd, corpus_path, t, tag, tar):
    """setup (from the tar of the pinned folder) then run, as the board runs a row: (setup exit, setup output, answers or
    None, run stderr)."""
    env = dict(os.environ)
    s = subprocess.run([sys.executable, "-I", "-B", ADAPTER, "setup", corpus_path, "--from-tar", tar], cwd=cwd,
                       capture_output=True, text=True, timeout=600, env=env, encoding="utf-8")
    if s.returncode != 0:
        return s.returncode, s.stdout + s.stderr, None, ""
    inp, out = os.path.join(t, tag + "-in.json"), os.path.join(t, tag + "-out.json")
    json.dump([{"name": n} for n in ("01", "02", "03")], open(inp, "w", encoding="utf-8", newline="\n"))
    r = subprocess.run([sys.executable, "-I", "-B", ADAPTER, "run", corpus_path, inp, out], cwd=cwd, capture_output=True,
                       text=True, timeout=600, env=env, encoding="utf-8")
    got = json.load(open(out, encoding="utf-8")) if r.returncode == 0 and os.path.exists(out) else None
    return 0, s.stdout, got, r.stderr


def main():
    rc = by_path("receiptos_corpus_under_test", os.path.join(HERE, "receiptos_corpus.py"))
    rb = by_path("run_board_under_test", os.path.join(HERE, "run_board.py"))

    # ---- the pinned corpus ----
    cases, batch = rc.load(NAME)
    C = rc.read_pinned(NAME)
    check("three runs, each named once, 01 VERIFIED, 02 UNVERIFIABLE, 03 REFUTED",
          sorted(cases) == ["01", "02", "03"] == sorted(rc.CORPORA and cases)
          and [cases[k]["outcome"] for k in ("01", "02", "03")] == ["VERIFIED", "UNVERIFIABLE", "REFUTED"])
    check("twelve check states, as published: 02's selector_scores and 03's gate_trace never ran",
          sum(len(c["checks"]) for c in cases.values()) == 12 and cases["02"]["checks"]["selector_scores"] == "never_ran"
          and cases["03"]["checks"]["gate_trace"] == "never_ran" and cases["03"]["checks"]["registry_binding"] == "failed")
    check("nine canonical files, each with its sha256 and length",
          sum(len(c["files"]) for c in cases.values()) == 9
          and all(len(v["sha256"]) == 64 and v["bytes"] > 0 for c in cases.values() for v in c["files"].values()))
    check("the pin names the author's folder and commit", C["source"]["commit"] == "1691f0d0c8f945a222712d52d5bf03c1f001c54a"
          and C["source"]["folder"] == "nosai-kvrm-receiptos-v1-20261220" and NAME.endswith(C["source"]["commit"][:8]))
    check("the batch carries the run names and nothing about the answers", batch == [{"name": "01"}, {"name": "02"}, {"name": "03"}])
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, "expected"))
        raw = open(os.path.join(HERE, "expected", rc.FILES[NAME][0]), "rb").read()
        open(os.path.join(t, "expected", rc.FILES[NAME][0]), "wb").write(raw.replace(b"never_ran", b"passed", 1))
        saved = rc.HERE
        rc.HERE = t
        try:
            rc.load(NAME)
            refused = False
        except ValueError:
            refused = True
        rc.HERE = saved
        check("a pinned file changed by one word is refused before anything runs", refused)

    # ---- the referee ----
    right = published(cases)
    res = rc.score(NAME, cases, right, 3)
    check("the published answers reproduce 3 of 3, with 13 findings each",
          res["reproduced"] == res["of"] == 3 and all(len(v["findings"]) == 13 for v in res["per_vector"].values()), res)
    check("run 02's selector_scores is shown as never_ran beside the result",
          res.get("watch") == {"run 02 selector_scores": "never_ran"}
          and res["per_vector"]["02"]["findings"]["check selector_scores"] == {"ok": True, "result": "never_ran", "want": "never_ran"})

    def broken(fn):
        a = copy.deepcopy(right)
        fn(a)
        return rc.score(NAME, cases, a, 3)
    r = broken(lambda a: a["02"].update(outcome="VERIFIED"))
    check("a program that says VERIFIED for run 02 fails run 02 on its outcome",
          r["reproduced"] == 2 and not r["per_vector"]["02"]["ok"] and r["per_vector"]["02"]["result"] == "differs: outcome", r)
    r = broken(lambda a: a["01"]["files"]["evidence.json"].update(sha256="0" * 64))
    check("one of the nine files with other bytes fails its run on that file",
          r["reproduced"] == 2 and r["per_vector"]["01"]["result"] == "differs: file evidence.json", r)
    r = broken(lambda a: a["01"]["files"]["receipt.json"].update(bytes=399))
    check("the same bytes counted one longer fail the run", r["reproduced"] == 2 and not r["per_vector"]["01"]["ok"])
    r = broken(lambda a: a["03"]["checks"].update(gate_trace="passed"))
    check("a program in which gate_trace runs in run 03 fails run 03 on that check",
          r["reproduced"] == 2 and r["per_vector"]["03"]["result"] == "differs: check gate_trace", r)
    r = broken(lambda a: a["02"]["checks"].update(selector_scores="passed"))
    check("selector_scores running in run 02 fails run 02, and the board shows what it became",
          r["reproduced"] == 2 and r["watch"] == {"run 02 selector_scores": "passed"}, r)
    r = broken(lambda a: a["02"]["checks"].update(selector_scores="ran fine <b>"))
    check("a state the corpus does not know is shown as something else, never as the text it wrote",
          r["watch"] == {"run 02 selector_scores": "something else"} and r["reproduced"] == 2)
    r = broken(lambda a: a["01"].update(selectorInvoked=1))
    check("selectorInvoked must be true itself, not a number equal to it", not r["per_vector"]["01"]["ok"])
    r = broken(lambda a: a["03"].update(reasonCode="REGISTRY_OK"))
    check("another reason code fails the run", r["per_vector"]["03"]["result"] == "differs: reasonCode")
    r = broken(lambda a: [x.update(audit_summary="8/9 canonical files match. Selector invoked once.") for x in a.values()])
    check("another audit summary fails every run", r["reproduced"] == 0)
    r = broken(lambda a: a["02"]["audit"].update(result_digest_matches=False))
    check("an audit digest that is not the written receipt's fails the run", r["per_vector"]["02"]["result"] == "differs: audit resultDigest")
    r = broken(lambda a: a.pop("03"))
    check("a missing run counts against the program", r["reproduced"] == 2 and r["per_vector"]["03"]["problem"] == "missing")
    r = broken(lambda a: a.update({"02": {"error": "boom"}}))
    check("an error is recorded as the problem", r["per_vector"]["02"]["problem"] == "error: boom" and r["reproduced"] == 2)
    r = broken(lambda a: a.update({"04": a["01"]}))
    check("an extra run is listed", r.get("extra_cases") == ["04"])
    check("no output, or one that is not an object, reproduces nothing and says why",
          rc.score(NAME, cases, None, 3)["reproduced"] == 0 and "problem" in rc.score(NAME, cases, [1], 3)
          and rc.score(NAME, cases, None, 3)["watch"] == {"run 02 selector_scores": "not answered"})

    # ---- the adapter, end to end, on a made-up program in folders on disk (no git: the pinned tree comes as a tar) ----
    have = shutil.which("node")
    check("node is there to run audit.mjs (the preview and the nightly board have it)", bool(have))
    if have:
        with tempfile.TemporaryDirectory() as t:
            folder = "nosai-kvrm-receiptos-v1-20261220"
            pinned = os.path.join(t, "pinned")
            program(os.path.join(pinned, folder))
            subprocess.run([sys.executable, "-I", "-B", "-S", "check.py", "--emit", "."], cwd=os.path.join(pinned, folder), check=True)
            tar = os.path.join(t, "pinned.tar")
            with tarfile.open(tar, "w") as tf:
                tf.add(os.path.join(pinned, folder), arcname=folder)
            doc = copy.deepcopy(C)
            doc["corpus"] = "test-made-up"
            doc["source"]["evaluators"] = {e: hashlib.sha256(open(os.path.join(pinned, folder, e), "rb").read()).hexdigest()
                                           for e in ("check.py", "audit.mjs")}
            for c in doc["cases"]:
                for n in rc.FILE_NAMES:
                    b = open(os.path.join(pinned, folder, "records", c["name"], n), "rb").read()
                    c["files"][n] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
            cpath = os.path.join(t, "corpus.json")
            json.dump(doc, open(cpath, "w", encoding="utf-8", newline="\n"))
            tc, _ = rc.from_doc(doc, 3)

            def checkout(tag, brk=None, change_inputs=False, drop=None):
                """A row's checkout: the folder as a newer commit might have it."""
                d = os.path.join(t, tag)
                shutil.copytree(pinned, d)
                if brk:
                    program(os.path.join(d, folder), brk)
                if change_inputs:
                    open(os.path.join(d, folder, "records", "02", "result.json"), "w", encoding="utf-8", newline="\n").write('{"changed": "after the pin"}')
                if drop:
                    os.remove(os.path.join(d, folder, drop))
                return d

            ctl = checkout("control")
            before = sorted(os.listdir(ctl))
            code, said, got, err = adapter(ctl, cpath, t, "control", tar)
            res = rc.score(doc["corpus"], tc, got, 3)
            check("control row: the pinned program over the pinned inputs gives the published answers, 3 of 3",
                  code == 0 and res["reproduced"] == 3 and res["watch"] == {"run 02 selector_scores": "never_ran"}, (said, err, res))
            check("control row: the adapter records the evaluators' sha256 and both exit codes beside the answers",
                  got and got["01"]["evaluator"] == doc["source"]["evaluators"] and got["01"]["exits"] == {"check.py": 0, "audit.mjs": 0})
            check("control row: the adapter adds only its own copy to the row's checkout",
                  sorted(os.listdir(ctl)) == sorted(before + [".tsunagi-receiptos"]), os.listdir(ctl))

            code, said, got, err = adapter(checkout("current-same", change_inputs=True), cpath, t, "current-same", tar)
            res = rc.score(doc["corpus"], tc, got, 3)
            check("current row: the newest program, unchanged, reads the pinned inputs even where the newest commit changed them: 3 of 3",
                  code == 0 and res["reproduced"] == 3, (said, err, res))

            for brk, run, finding in (("02-verified", "02", "outcome"), ("one-byte", "01", "file evidence.json"),
                                      ("03-gate-trace-runs", "03", "check gate_trace"),
                                      ("audit-wrong-digest", "02", "differs: audit resultDigest")):
                code, said, got, err = adapter(checkout("current-" + brk, brk=brk), cpath, t, "current-" + brk, tar)
                res = rc.score(doc["corpus"], tc, got, 3)
                pv = res["per_vector"]
                check("current row, evaluator broken on purpose (%s): run %s fails on %s and the others pass" % (brk, run, finding),
                      code == 0 and res["reproduced"] == 2 and not pv[run]["ok"] and finding in pv[run]["result"]
                      and all(pv[k]["ok"] for k in pv if k != run), (said, err, res))

            bad = copy.deepcopy(doc)
            bad["cases"][1]["files"]["result.json"]["sha256"] = "1" * 64
            bpath = os.path.join(t, "bad.json")
            json.dump(bad, open(bpath, "w", encoding="utf-8", newline="\n"))
            code, said, got, _ = adapter(checkout("refused"), bpath, t, "refused", tar)
            check("setup refuses a pinned folder that is not the one the corpus names: that night is not checked",
                  code != 0 and got is None and "not checked" in said and "records/02/result.json" in said, said)
            for what, member in (("a path that climbs out", "../outside.txt"), ("a path outside the folder", "other/x.txt"),
                                 ("a path that climbs out from inside the folder", folder + "/../../outside.txt")):
                evil = os.path.join(t, "evil.tar")
                with tarfile.open(evil, "w") as tf:
                    tf.add(os.path.join(pinned, folder), arcname=folder)
                    info = tarfile.TarInfo(member)
                    info.size = 1
                    tf.addfile(info, io.BytesIO(b"x"))
                code, said, got, _ = adapter(checkout("evil-" + str(len(member))), cpath, t, "evil", evil)
                check("setup refuses a tree holding %s, and writes nothing there" % what,
                      code != 0 and "not checked" in said and not os.path.exists(os.path.join(t, "outside.txt")), said)
            evil = os.path.join(t, "link.tar")
            with tarfile.open(evil, "w") as tf:
                tf.add(os.path.join(pinned, folder), arcname=folder)
                info = tarfile.TarInfo(folder + "/link")
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                tf.addfile(info)
            code, said, got, _ = adapter(checkout("link"), cpath, t, "link", evil)
            check("setup refuses a link in the pinned tree", code != 0 and "not a plain file" in said, said)
            code, said, got, err = adapter(checkout("moved", drop="check.py"), cpath, t, "moved", tar)
            res = rc.score(doc["corpus"], tc, got, 3)
            check("an evaluator no longer in the folder at the newest commit fails every run and says so",
                  res["reproduced"] == 0 and "check.py is not at" in res["per_vector"]["01"]["problem"], res)

            # the whole board, run_board() itself, on the two rows: the made-up corpus pinned in place of the real one
            os.makedirs(os.path.join(t, "board", "expected"))
            raw = open(cpath, "rb").read()
            open(os.path.join(t, "board", "expected", "made-up.json"), "wb").write(raw)
            saved = (rb.RECEIPTOS.HERE, rb.RECEIPTOS.FILES, rb.RECEIPTOS.CORPORA)
            rb.RECEIPTOS.HERE = os.path.join(t, "board")
            rb.RECEIPTOS.FILES = {"test-made-up": ("made-up.json", hashlib.sha256(raw).hexdigest())}
            rb.RECEIPTOS.CORPORA = {"test-made-up": 3}

            def board(tag, ctl_dir, cur_dir, ctl_tar=tar):
                def impl(iid, d, tr, extra):
                    a = [sys.executable, "-I", "-B", "@board/adapters/receiptos_batch.py"]
                    return dict({"id": iid, "ours": False, "author": "a", "repo": None, "language": "Python and JavaScript",
                                 "runs": [{"corpus": "test-made-up", "cwd": d, "setup": a + ["setup", cpath, "--from-tar", tr],
                                           "cmd": a + ["run", cpath, "@in", "@out"], "parse": "batch_receiptos_referee", "total": 3}]}, **extra)
                spec_t = {"implementations": [impl(CONTROL, ctl_dir, ctl_tar, {}), impl(CURRENT, cur_dir, tar, {"control": CONTROL})],
                          "pairs": []}
                return rb.run_board(spec_t, os.path.join(t, "ext-" + tag))[0]
            try:
                rows = board("good", checkout("b-ctl"), checkout("b-cur"))
                check("run_board: both rows pass 3 of 3, scored by the board, with run 02's selector_scores beside each",
                      [(r["status"], r.get("passed"), r.get("reproduced"), r["scored_by"]) for r in rows] == [("ran", True, 3, "board")] * 2
                      and all(r["watch"] == {"run 02 selector_scores": "never_ran"} for r in rows), rows)
                rows = board("cur-broken", checkout("b2-ctl"), checkout("b2-cur", brk="02-verified"))
                check("run_board: a current program that says VERIFIED for run 02 is a FAIL 2 of 3 beside a passing control",
                      rows[0]["passed"] and rows[1]["status"] == "ran" and rows[1]["passed"] is False and rows[1]["reproduced"] == 2
                      and "outcome" in rows[1]["per_vector"]["02"]["findings"] and not rows[1]["per_vector"]["02"]["findings"]["outcome"]["ok"]
                      and rows[1]["per_vector"]["02"]["findings"]["outcome"]["result"] == "VERIFIED",
                      (rows[0].get("passed"), rows[1]["status"], rows[1].get("reproduced"), rows[1].get("per_vector", {}).get("02", {}).get("result")))
                rows = board("ctl-broken", checkout("b3-ctl", brk="one-byte"), checkout("b3-cur"))
                check("run_board: when the control fails, the current row is not checked, though its own run matched",
                      rows[0]["passed"] is False and rows[1]["status"] == "not_run" and "per_vector" not in rows[1]
                      and rows[1]["reason"].startswith("not checked: the control row"), rows)
                rows = board("ctl-refused", checkout("b4-ctl"), checkout("b4-cur"), ctl_tar=os.path.join(t, "link.tar"))
                check("run_board: a control whose pinned tree is refused is not run, and the current row is not checked",
                      [r["status"] for r in rows] == ["not_run", "not_run"] and "not checked" in rows[0]["reason"]
                      and rows[1]["reason"].startswith("not checked: the control row"), rows)
            finally:
                rb.RECEIPTOS.HERE, rb.RECEIPTOS.FILES, rb.RECEIPTOS.CORPORA = saved

    # ---- the board: the control gate, the registry rows, the table ----
    check("run_board scores the corpus itself", "batch_receiptos_referee" in rb.BOARD_SCORED and NAME in rb.RECEIPTOS.CORPORA)
    spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
    reg = {i["id"]: i for i in spec["implementations"]}
    c, u = reg.get(CONTROL), reg.get(CURRENT)
    check("two registry rows: the control pinned at the corpus's commit, the current at the default head naming its control",
          c and u and c.get("pin") == C["source"]["commit"] and "pin" not in u and u.get("control") == CONTROL
          and c["repo"] == u["repo"] == C["source"]["repo"] and "control" not in c)
    runs = [r for i in (c or {}, u or {}) for r in i.get("runs", [])]
    check("both run the corpus through the board's adapter, with its setup, counting all three runs",
          len(runs) == 2 and all(r["corpus"] == NAME and r["parse"] == "batch_receiptos_referee" and r["total"] == 3
                                 and r["cmd"][:5] == ["python3", "-I", "-B", "@board/adapters/receiptos_batch.py", "run"]
                                 and r["setup"][4] == "setup" for r in runs))
    words = " ".join((c or {}).get("note", "") + (u or {}).get("note", "") for _ in [0]).lower()
    check("the rows' notes ask the author's question and say what a pass does not show",
          "gives, tonight, the answers its author published" in words and "not a certification or a ranking" in words
          and not any(w in words.replace("a certification or a ranking", "") for w in ("proof", "certif", "rank", "endorse")))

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
    for what, ctl_row in (("failing", row(CONTROL, passed=False)), ("not run", row(CONTROL, status="not_run"))):
        rows = rb.control_gate(spec, [ctl_row, row(CURRENT)])
        check("gate: with the control %s, the current row is not checked, keeps none of its answers, and says why" % what,
              rows[1]["status"] == "not_run" and "passed" not in rows[1] and "per_vector" not in rows[1]
              and rows[1]["reason"].startswith("not checked: the control row " + CONTROL) and "says nothing about the project" in rows[1]["reason"]
              and rows[0] == ctl_row)
    rows = rb.control_gate(spec, [row(CURRENT)])
    check("gate: a current row whose control is not on the board tonight is not checked", rows[0]["status"] == "not_run")
    check("gate: the reason is plain text the keep job accepts", all(ch not in rb.CONTROL_FAILED for ch in "|[]<>`\\"))
    board = {"board_sha256": "0" * 64, "measured_at": "2026-12-25T00:00:00Z",
             "summary": {"passed": 1, "runs": 1, "outside_passed": 1}, "pairs": [],
             "implementations": {CONTROL: {"author": "pipavlo82", "repo": c["repo"] if c else ""}},
             "runs": [dict(row(CONTROL), watch={"run 02 selector_scores": "never_ran"})]}
    md = rb.to_md(board)
    check("the table shows run 02's selector_scores beside the result", "pass 3/3 (run 02 selector_scores: never_ran)" in md, md[-600:])

    print("")
    if FAILS:
        print("FAIL %d of %d (receiptos corpus)" % (len(FAILS), COUNT[0]))
        return 1
    print("ALL PASS (receiptos corpus: %d checks)" % COUNT[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
