#!/usr/bin/env python3
"""For a report only run of the reusable workflow (tsunagi-conformance.yml, report-only: true), and for the run of
.github/workflows/tsunagi-conformance-outside.yml at each repository's default branch (at: head), which uses it.

    head_report.py record --board <board.json> --repository <owner/name> [--ref R] [--row ID] --passed true|false --out <file>
    head_report.py table --dir <records> --rows <the rows job's JSON> --out <head-report.json>

record writes what one job ran, cell by cell, from the board.json that ci_run.py wrote: the cells of the rows under test
(a control row's own cells are not counted, as in ci_run.py) and whether every one passed. It exits 2 when there is
nothing to read or when that does not agree with the step's own output passed, so a run that could not be made is never
written down as a run whose cells did not pass.

table reads one record for each job the rows job planned and prints, as Markdown, one table of the repositories that are
not a pass and the cells of theirs that are not; head-report.json keeps every record and that list. A job whose record
is missing is in the table as "no record": it did not finish, and its own job says why.

At a repository's default branch a cell that is not a pass is what its author would see today, not a fault of this
workflow; the board itself runs the commits pinned or kept in ops/tsunagi/board.json. Standard library only; it reads
local files and sends nothing.
"""
import argparse
import glob
import json
import os
import sys

SCHEMA_RECORD = "tsunagi-head-record-v1"
SCHEMA_REPORT = "tsunagi-head-report-v1"


def cells_of(board):
    """The cells of the rows under test. ci_run.py runs those without their pin, on the checkout, and a control row they
    name with its pin, on a clone; so a row that board.json says was pinned is a control, whose cells are not counted."""
    runs = board.get("runs") or []
    controls = {k for k, i in (board.get("implementations") or {}).items() if isinstance(i, dict) and i.get("pinned")}
    out = []
    for r in runs:
        if not isinstance(r, dict) or r.get("implementation") in controls:
            continue
        out.append({"row": r.get("implementation"), "corpus": r.get("corpus"), "passed": bool(r.get("passed")),
                    "status": r.get("status") or ("pass" if r.get("passed") else "fail"),
                    "reproduced": r.get("reproduced") or 0, "of": r.get("expected_total"),
                    "reason": (str(r.get("reason") or r.get("problem") or ""))[:300]})
    return out


def record(o):
    try:
        board = json.load(open(o.board, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("no board.json to read (%s): this run could not be made" % e, file=sys.stderr)
        return 2
    cells = cells_of(board)
    if not cells:
        print("board.json has no cell of the rows under test: this run could not be made", file=sys.stderr)
        return 2
    passed = all(c["passed"] for c in cells)
    if o.passed not in ("true", "false") or (o.passed == "true") != passed:
        print("the step said passed=%s, and board.json says %s: not written down" % (o.passed, passed), file=sys.stderr)
        return 2
    heads = board.get("implementations") or {}
    commit = next((h.get("commit") for k, h in heads.items() if isinstance(h, dict) and k == cells[0]["row"]), None)
    rec = {"schema": SCHEMA_RECORD, "repository": o.repository, "ref": o.ref, "row": o.row, "commit": commit,
           "passed": passed, "cells": cells, "board_sha256": board.get("board_sha256")}
    with open(o.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    return 0


def _md(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def table(o):
    try:
        planned = json.loads(o.rows)
        assert isinstance(planned, list) and all(isinstance(j, dict) and j.get("repository") for j in planned)
    except (ValueError, AssertionError):
        print("--rows is not the rows job's list", file=sys.stderr)
        return 2
    recs = {}
    for p in sorted(glob.glob(os.path.join(o.dir, "**", "*.json"), recursive=True)):
        try:
            r = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError):
            print("unreadable record %s" % p, file=sys.stderr)
            return 2
        if not isinstance(r, dict) or r.get("schema") != SCHEMA_RECORD:
            print("not a record: %s" % p, file=sys.stderr)
            return 2
        key = (r.get("repository"), r.get("row") or "")
        if key in recs:
            print("two records for %s" % (key,), file=sys.stderr)
            return 2
        recs[key] = r
    want = [(j["repository"], j.get("row") or "") for j in planned]
    extra = sorted(set(recs) - set(want))
    if extra:
        print("records for jobs the rows job did not plan: %s" % extra, file=sys.stderr)
        return 2
    not_pass, lines = [], ["### Repositories that are not a pass at their default branch", ""]
    for key in want:
        r = recs.get(key)
        if r is None:
            not_pass.append({"repository": key[0], "row": key[1], "status": "no record"})
            continue
        if r["passed"]:
            continue
        bad = [c for c in r["cells"] if not c["passed"]]
        not_pass.append({"repository": key[0], "row": key[1], "status": "not a pass", "commit": r.get("commit"),
                         "cells": bad})
    if not_pass:
        lines += ["| repository | commit | cell | result | cases | why |", "|---|---|---|---|---|---|"]
        for n in not_pass:
            if n["status"] == "no record":
                lines.append("| %s | | | **no record** (the job did not finish; its own job says why) | | |" % _md(n["repository"]))
                continue
            for c in n["cells"]:
                lines.append("| %s | `%s` | %s, %s | **%s** | %s of %s | %s |" % (
                    _md(n["repository"]), _md((n.get("commit") or "")[:12]), _md(c["row"]), _md(c["corpus"]),
                    "not run" if c["status"] == "not_run" else "not a pass", c["reproduced"], _md(c["of"]), _md(c["reason"])))
    else:
        lines.append("Every repository passed at its default branch.")
    lines += ["", "%d of %d repositories passed at their default branch. The board runs the commits it pins or keeps, so a "
              "line here says what an author would see today, not what tonight's board will say." % (
                  len(want) - len(not_pass), len(want))]
    report = {"schema": SCHEMA_REPORT, "planned": len(want), "recorded": len(recs), "not_pass": not_pass,
              "records": [recs[k] for k in want if k in recs]}
    with open(o.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=1, sort_keys=True)
    print("\n".join(lines))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("record")
    a.add_argument("--board", required=True)
    a.add_argument("--repository", required=True)
    a.add_argument("--ref", default="")
    a.add_argument("--row", default="")
    a.add_argument("--passed", required=True)
    a.add_argument("--out", required=True)
    b = sub.add_parser("table")
    b.add_argument("--dir", required=True)
    b.add_argument("--rows", required=True)
    b.add_argument("--out", required=True)
    o = ap.parse_args(argv)
    return record(o) if o.cmd == "record" else table(o)


if __name__ == "__main__":
    sys.exit(main())
