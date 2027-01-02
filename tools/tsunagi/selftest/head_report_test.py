#!/usr/bin/env python3
"""Offline checks of report only (tsunagi-conformance.yml, report-only) and of head_report.py, which
tsunagi-conformance-outside.yml uses at: head.

The step that runs ci_run.py is taken out of the workflow file as it stands and run with bash, with a stand in for
ci_run.py that exits 0, 1 or 2, or stops on an error it did not catch: without report-only the step exits as ci_run.py
did, as before; with it, only exit 1 with passed=false written lets the job through. head_report.py record and table
are run on board files made here: a world where every repository passes and one where two do not (one of them not
run), a control row's own cells, a missing record, two records for one job, and files that are not records. Then the
wiring of the two workflow files. No network.

    python3 -I tools/tsunagi/selftest/head_report_test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TOOL = os.path.join(HERE, "head_report.py")
WF = os.path.join(ROOT, ".github", "workflows")
FAILED = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILED.append(name)
        if detail:
            print("     " + str(detail)[:1500])


NOT_RUN = []


def not_run(name, why):
    """Windows only: checks that cannot run there are said, counted, and never counted as passed (exit 77)."""
    print("NOT RUN (Windows) %s: %s" % (name, why))
    NOT_RUN.append(name)


def tool(*a):
    p = subprocess.run([sys.executable, "-I", TOOL] + list(a), capture_output=True, text=True, timeout=60, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def run_step():
    """The run: block of the step with id: run in tsunagi-conformance.yml, as bash will get it."""
    wf = open(os.path.join(WF, "tsunagi-conformance.yml"), encoding="utf-8").read()
    step = wf[wf.index("        id: run\n"):]
    body = step[step.index("        run: |\n") + len("        run: |\n"):]
    lines = []
    for ln in body.split("\n"):
        if ln and not ln.startswith("          "):
            break
        lines.append(ln[10:])
    return "\n".join(lines).rstrip() + "\n"


FAKE = r"""import os, sys
how = os.environ["FAKE_HOW"]
out = os.environ.get("GITHUB_OUTPUT")
def outputs(passed):
    open(out, "a").write("passed=%s\nreproduced=1\nof=2\nboard_sha256=%s\n" % (passed, "a" * 64))
if how == "pass":
    outputs("true"); sys.exit(0)
if how == "fail":
    outputs("false"); sys.exit(1)
if how == "could-not-run":
    print("the board could not run", file=sys.stderr); sys.exit(2)
if how == "not-a-pass-then-exit-2":
    outputs("false"); sys.exit(2)
if how == "uncaught":
    raise KeyError("an error ci_run.py did not catch")
if how == "uncaught-after-a-forged-true":
    outputs("true"); raise KeyError("x")
"""


def step_world():
    script = run_step()
    check("the step still runs ci_run.py with the same arguments",
          'python3 board/tools/tsunagi/ci_run.py --row "$ROW" --corpus "$CORPUS" --command "$COMMAND" --setup "$SETUP"' in script
          and '--readings "$READINGS" --upstream "$UPSTREAM" --mode "$MODE" --records "$RECORDS"' in script, script)
    if os.name == "nt":
        not_run("the step of tsunagi-conformance.yml under bash -e, 10 cases of ci_run.py's exit and report-only",
                "the step is a bash script for the Linux runner; there is no bash of its own on Windows (bash.exe is WSL's)")
        return
    with tempfile.TemporaryDirectory(prefix="head-step-") as t:
        fake = os.path.join(t, "fake_ci_run.py")
        open(fake, "w", encoding="utf-8", newline="\n").write(FAKE)
        s = script.replace("python3 board/tools/tsunagi/ci_run.py", "%s %s" % (sys.executable, fake))
        sp = os.path.join(t, "step.sh")
        open(sp, "w", encoding="utf-8", newline="\n").write(s)
        want = {  # (how, report-only): exit code of the step
            ("pass", "false"): 0, ("fail", "false"): 1, ("could-not-run", "false"): 2, ("uncaught", "false"): 1,
            ("pass", "true"): 0, ("fail", "true"): 0, ("could-not-run", "true"): 2, ("uncaught", "true"): 1,
            ("uncaught-after-a-forged-true", "true"): 1, ("not-a-pass-then-exit-2", "true"): 2,
        }
        for (how, ro), code in sorted(want.items()):
            out, summ = os.path.join(t, "out-%s-%s" % (how, ro)), os.path.join(t, "sum-%s-%s" % (how, ro))
            open(out, "w", encoding="utf-8", newline="\n").close()
            env = dict(os.environ, FAKE_HOW=how, REPORT_ONLY=ro, GITHUB_OUTPUT=out, GITHUB_STEP_SUMMARY=summ)
            p = subprocess.run(["bash", "-e", sp], capture_output=True, text=True, env=env, timeout=60, encoding="utf-8")   # as Actions runs it
            said = os.path.exists(summ) and "Report only" in open(summ, encoding="utf-8").read()
            check("ci_run.py %s, report-only %s: the step exits %d%s" % (how, ro, code, ", and says report only" if code == 0 and how == "fail" else ""),
                  p.returncode == code and said == (how == "fail" and ro == "true"), (p.returncode, p.stderr[-400:]))


def board(cells, pinned=()):
    heads = {}
    for c in cells:
        heads[c[0]] = {"commit": "c" * 40, "id": c[0]}
        if c[0] in pinned:
            heads[c[0]]["pinned"] = "d" * 40
    runs = [{"implementation": i, "corpus": k, "passed": ok, "status": st, "reproduced": n, "expected_total": m,
             "reason": "why" if not ok else None} for i, k, ok, st, n, m in cells]
    return {"implementations": heads, "runs": runs, "board_sha256": "b" * 64}


def records_world():
    with tempfile.TemporaryDirectory(prefix="head-report-") as t:
        def put(name, b):
            p = os.path.join(t, name)
            json.dump(b, open(p, "w", encoding="utf-8", newline="\n"))
            return p
        rec = os.path.join(t, "rec")
        os.makedirs(rec)
        ok_board = put("ok.json", board([("a-reader", "c1", True, "pass", 3, 3), ("a-reader", "c2", True, "pass", 5, 5)]))
        bad_board = put("bad.json", board([("b-reader", "c1", True, "pass", 3, 3), ("b-reader", "c2", False, "fail", 90, 91)]))
        nr_board = put("nr.json", board([("c-current", "k", False, "not_run", 0, 3), ("c-control", "k", True, "pass", 3, 3)],
                                        pinned=("c-control",)))
        ctl_board = put("ctl.json", board([("d-current", "k", True, "pass", 3, 3), ("d-control", "k", False, "fail", 1, 3)],
                                         pinned=("d-control",)))
        code, _, err = tool("record", "--board", ok_board, "--repository", "a/reader", "--passed", "true", "--out", os.path.join(rec, "a.json"))
        check("record writes a repository whose cells all passed", code == 0 and json.load(open(os.path.join(rec, "a.json"), encoding="utf-8"))["passed"] is True, err)
        code, _, err = tool("record", "--board", bad_board, "--repository", "b/reader", "--passed", "false", "--out", os.path.join(rec, "b.json"))
        r = json.load(open(os.path.join(rec, "b.json"), encoding="utf-8")) if code == 0 else {}
        check("record writes a repository with a cell that is not a pass, cell by cell",
              code == 0 and r.get("passed") is False and [c["passed"] for c in r["cells"]] == [True, False], err)
        code, _, err = tool("record", "--board", nr_board, "--repository", "c/kv", "--passed", "false", "--out", os.path.join(rec, "c.json"))
        r = json.load(open(os.path.join(rec, "c.json"), encoding="utf-8")) if code == 0 else {}
        check("a control row's own cells are not counted; the row it gates is, as not run",
              code == 0 and [c["row"] for c in r["cells"]] == ["c-current"] and r["cells"][0]["status"] == "not_run", err)
        code, _, err = tool("record", "--board", ctl_board, "--repository", "d/kv", "--passed", "true", "--out", os.path.join(t, "d.json"))
        check("a control that did not pass does not count against the row under test (ci_run.py's passed)", code == 0, err)
        for name, args in (("a step that said passed=true over a cell that did not pass", (bad_board, "true")),
                           ("a step that said passed=false over cells that all passed", (ok_board, "false")),
                           ("no board.json", (os.path.join(t, "missing.json"), "false")),
                           ("a board.json with no cell", (put("empty.json", {"implementations": {}, "runs": []}), "false")),
                           ("a board.json with no cell, where the step said passed=true", (os.path.join(t, "empty.json"), "true")),
                           ("a board.json that is not JSON", (_junk(t), "false")),
                           ("a passed that is neither true nor false", (ok_board, "maybe")),
                           ("a passed that is neither, over a cell that did not pass", (bad_board, "maybe"))):
            code, _, _ = tool("record", "--board", args[0], "--repository", "x/y", "--passed", args[1], "--out", os.path.join(t, "never.json"))
            check("record refuses %s (exit 2), and writes nothing" % name, code == 2 and not os.path.exists(os.path.join(t, "never.json")))

        # the world with two repositories that are not a pass, and one job that left no record
        rows = json.dumps([{"repository": "a/reader", "row": ""}, {"repository": "b/reader", "row": ""},
                           {"repository": "c/kv", "row": ""}, {"repository": "e/gone", "row": ""}])
        out = os.path.join(t, "head-report.json")
        code, md, err = tool("table", "--dir", rec, "--rows", rows, "--out", out)
        rep = json.load(open(out, encoding="utf-8")) if code == 0 else {}
        check("table: one line for each cell that is not a pass, and none for a repository that passed",
              code == 0 and "| b/reader |" in md and "| c/kv |" in md and "a/reader" not in md
              and "b-reader, c2 | **not a pass** | 90 of 91" in md and "c-current, k | **not run**" in md and "b-reader, c1" not in md, md + err)
        check("table: a job that left no record is in the table as no record", "| e/gone | | | **no record**" in md, md)
        check("table: head-report.json keeps every record and the list",
              rep.get("schema") == "tsunagi-head-report-v1" and rep.get("planned") == 4 and rep.get("recorded") == 3
              and [n["repository"] for n in rep.get("not_pass", [])] == ["b/reader", "c/kv", "e/gone"], rep)
        check("table: says how many passed, and that the board runs other commits", "1 of 4 repositories passed" in md
              and "not what tonight's board will say" in md, md)

        # the world where every repository passes
        rec2 = os.path.join(t, "rec2", "tsunagi-record-a_reader_")
        os.makedirs(rec2)
        shutil.copy(os.path.join(rec, "a.json"), rec2)
        code, md, err = tool("table", "--dir", os.path.join(t, "rec2"), "--rows", json.dumps([{"repository": "a/reader", "row": ""}]), "--out", out)
        check("table: a world where every repository passes says so, in subdirectories as download-artifact makes them",
              code == 0 and "Every repository passed at its default branch." in md and json.load(open(out, encoding="utf-8"))["not_pass"] == [], md + err)

        # what table refuses
        dup = os.path.join(t, "dup")
        os.makedirs(dup)
        shutil.copy(os.path.join(rec, "a.json"), os.path.join(dup, "1.json"))
        shutil.copy(os.path.join(rec, "a.json"), os.path.join(dup, "2.json"))
        notrec = os.path.join(t, "notrec")
        os.makedirs(notrec)
        json.dump({"schema": "other", "repository": "a/reader", "row": "", "passed": True, "cells": []}, open(os.path.join(notrec, "x.json"), "w", encoding="utf-8", newline="\n"))
        empty = os.path.join(t, "empty")
        os.makedirs(empty)
        for name, d, rws in (("two records for one job", dup, json.dumps([{"repository": "a/reader"}])),
                             ("a record for a job that was not planned", rec, json.dumps([{"repository": "a/reader"}])),
                             ("a file that is not a record", notrec, json.dumps([{"repository": "a/reader"}])),
                             ("a rows list that is not one", rec, "{}"),
                             ("a rows list that is not one, with no record at all", empty, "{}"),
                             ("rows that are not JSON", rec, "not json")):
            code, _, _ = tool("table", "--dir", d, "--rows", rws, "--out", os.path.join(t, "never2.json"))
            check("table refuses %s (exit 2)" % name, code == 2 and not os.path.exists(os.path.join(t, "never2.json")))


def _junk(t):
    p = os.path.join(t, "junk.json")
    open(p, "w", encoding="utf-8", newline="\n").write("{not json")
    return p


def wiring():
    c = open(os.path.join(WF, "tsunagi-conformance.yml"), encoding="utf-8").read()
    o = open(os.path.join(WF, "tsunagi-conformance-outside.yml"), encoding="utf-8").read()
    check("the reusable workflow's report-only is a boolean, false unless the caller says so",
          re.search(r"\n      report-only:\n        description: \"[^\"]+\"\n        type: boolean\n        default: false\n", c) is not None)
    check("its record step and artifact run only under report-only",
          c.count("        if: inputs.report-only\n") == 1 and c.count("      - if: inputs.report-only\n") == 1)
    check("the outside row jobs are report only at: head and nowhere else",
          "      report-only: ${{ inputs.at == 'head' }}\n" in o and o.count("\n      report-only:") == 1)
    check("no other job of the outside workflow passes report-only", o.count("report-only: ${{") == 1)
    job = o[o.index("\n  head-report:\n"):o.index("\n  outside-passed:\n")]
    check("head-report runs at: head only, after every row job, also when one failed",
          "if: always() && inputs.at == 'head' && needs.rows.result == 'success'" in job and "needs: [rows, row]" in job)
    check("head-report reads every record and keeps the table as the artifact tsunagi-head-report",
          "pattern: tsunagi-record-*" in job and "name: tsunagi-head-report" in job and "head_report.py table" in job)
    tail = o[o.index("\n  outside-passed:\n"):]
    check("outside-passed leaves the row jobs out at: head only, and still needs the seven",
          'bad = [] if os.environ["AT"] == "head" or (needs.get("row") or {}).get("result") == "success" else ["row"]' in tail
          and "AT: ${{ inputs.at || 'board' }}" in tail
          and all(j in tail for j in ("a2a-python", "a2a-python-s3", "a2a-go", "a2a-dotnet", "vate-saved", "trace-tests", "trace-verify")))
    sparse = c[c.index("path: board"):]
    check("the reusable workflow's board checkout holds head_report.py", "/tools/tsunagi/" in sparse[:sparse.index("- uses:")])


def main():
    step_world()
    records_world()
    wiring()
    print(("%d failed" % len(FAILED) if FAILED else "all passed") + (", %d not run on Windows" % len(NOT_RUN) if NOT_RUN else ""))
    return 1 if FAILED else 77 if NOT_RUN else 0


if __name__ == "__main__":
    sys.exit(main())
