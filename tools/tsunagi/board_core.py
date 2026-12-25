#!/usr/bin/env python3
"""TSUNAGI board core: the part of a nightly board.json that another run of the same commits must give again, byte for byte.

board.json holds fields that change every time the board is made, even from the same commits: when it was measured, how
many seconds each run took, the sha256 of the raw text each run printed or wrote (a program may print a clock), the
ledger row (it reads the live ledger at that moment), OCTA's row (its own job reads the live front doors; a re-derivation
does not run it), the differential (fresh keys and signatures every run), and board_sha256 itself. The board core is
board.json with exactly the fields in EXCLUDED taken out, written as canonical JSON (sorted keys, no spaces, UTF-8). Its
sha256 is board_core_sha256. Two runs of the board at the same repository_commit and the same implementation commits give
the same board core, unless an implementation answers differently, and then compare() names the cells that differ.

EXCLUDED is fixed. board_core_test.py fails when it changes, and REDERIVE.md lists the same fields: a field can leave the
core only by a change to both, with a new SCHEMA, reviewed in a pull request, never quietly. The definition before stays
in SCHEMAS, so the core an older board names can still be checked (--named). REDERIVE.md section 1 says what changed and
why.

Usage:
  python3 board_core.py --board ops/tsunagi/board.json            prints board_core_sha256
  python3 board_core.py --board B --named                         checks the board_core_sha256 that B itself names, and
                                                                  prints it and the schema it recomputes under
  python3 board_core.py --board A --compare B                     prints the cells where the cores of A and B differ (JSON)
  python3 board_core.py --board B --write-core FILE               also writes the core's bytes (sha256 of FILE is the core)
  --schema S                                                      the core as S defined it (default: the current one)
Standard library only. No implementation's code runs here.
"""
import argparse, copy, hashlib, json, sys

SCHEMA = "hs-tsunagi-board-core-v2"

# (where, field, why). "board" is the top level of board.json, "runs[]" is every element of runs.
EXCLUDED_V1 = (
    ("board", "board_sha256", "the sha256 of the whole board, measured_at included"),
    ("board", "board_core_sha256", "this digest itself"),
    ("board", "measured_at", "the clock of the run that made the board"),
    ("board", "ledger_vlc", "reads the live ledger when the board is made; another run reads another head"),
    ("board", "octa_vlc", "OCTA's row, made in its own job from the live front doors; a re-derivation does not run it"),
    ("board", "differential", "fresh keys and signatures every run; there is no frozen answer to give again"),
    ("runs[]", "seconds", "how long a run took on that runner"),
)
# The sha256 of the raw text a run printed or the raw file it wrote. A program may put a clock or a random directory
# name in them, and then no other run can give them again; what the board reads out of them (each answer, each grade) is
# in the core. They stay in board.json, under board_sha256, and a re-derivation lists the ones that differ (rederive.py).
OUTPUT_HASHES = ("stdout_sha256", "report_sha256")
EXCLUDED = EXCLUDED_V1 + (
    ("runs[]", "stdout_sha256", "the raw text a run printed; it may hold a clock, and the answers read from it stay in"),
    ("runs[]", "report_sha256", "the raw report file a run wrote; it may hold a clock, and the answers read from it stay in"),
)
# Every definition a board on main has named, by schema. The nightly job writes and the keep job accepts SCHEMA only.
SCHEMAS = {"hs-tsunagi-board-core-v1": EXCLUDED_V1, SCHEMA: EXCLUDED}


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def core(board, schema=SCHEMA):
    """The board core: a copy of board with the EXCLUDED fields taken out. The board itself is not changed."""
    if not isinstance(board, dict):
        raise ValueError("a board is a JSON object")
    c = copy.deepcopy(board)
    for where, field, _ in SCHEMAS[schema]:
        if where == "board":
            c.pop(field, None)
        elif where == "runs[]":
            for r in c.get("runs") or []:
                if isinstance(r, dict):
                    r.pop(field, None)
        else:
            raise ValueError("unknown place %r" % where)
    return {"schema": schema, "board": c}


def core_bytes(board, schema=SCHEMA):
    return canonical(core(board, schema)).encode("utf-8")


def core_sha256(board, schema=SCHEMA):
    return hashlib.sha256(core_bytes(board, schema)).hexdigest()


def named_schema(board):
    """The schema under which the board_core_sha256 the board itself names recomputes, or None (no such field, or it
    recomputes under none of SCHEMAS)."""
    named = board.get("board_core_sha256") if isinstance(board, dict) else None
    for schema in sorted(SCHEMAS, reverse=True):
        if isinstance(named, str) and core_sha256(board, schema) == named:
            return schema
    return None


def _run_key(r):
    return "%s|%s" % (r.get("implementation"), r.get("corpus"))


def _keyed(runs):
    """{key: run}: a run is named implementation|corpus; a second run with the same name (another mode or reading of the
    same corpus) is implementation|corpus#2, and so on, in the board's order."""
    out, seen = {}, {}
    for r in runs or []:
        if not isinstance(r, dict):
            continue
        k = _run_key(r)
        seen[k] = seen.get(k, 0) + 1
        out[k if seen[k] == 1 else "%s#%d" % (k, seen[k])] = r
    return out


def _leaves(o, path, out):
    if isinstance(o, dict):
        if not o:
            out[path] = {}
        for k in sorted(o):
            _leaves(o[k], path + "." + str(k), out)
    elif isinstance(o, list):
        if not o:
            out[path] = []
        for i, v in enumerate(o):
            _leaves(v, "%s[%d]" % (path, i), out)
    else:
        out[path] = o


def compare(a, b, limit=500):
    """The cells where the cores of boards a and b differ: a list of {"cell", "a", "b"}, at most limit of them.
    A run is named by implementation|corpus, and #2, #3 for a second and third run of the same name (_keyed); any other
    place by its path."""
    ca, cb = core(a)["board"], core(b)["board"]
    out = []
    ra = _keyed(ca.pop("runs", []))
    rb = _keyed(cb.pop("runs", []))
    for k in sorted(set(ra) | set(rb)):
        if k not in ra or k not in rb:
            out.append({"cell": "runs[%s]" % k, "a": "present" if k in ra else "absent", "b": "present" if k in rb else "absent"})
            continue
        la, lb = {}, {}
        _leaves(ra[k], "", la)
        _leaves(rb[k], "", lb)
        for p in sorted(set(la) | set(lb)):
            if la.get(p, "<absent>") != lb.get(p, "<absent>"):
                out.append({"cell": "runs[%s]%s" % (k, p), "a": la.get(p, "<absent>"), "b": lb.get(p, "<absent>")})
    la, lb = {}, {}
    _leaves(ca, "", la)
    _leaves(cb, "", lb)
    for p in sorted(set(la) | set(lb)):
        if la.get(p, "<absent>") != lb.get(p, "<absent>"):
            out.append({"cell": p.lstrip("."), "a": la.get(p, "<absent>"), "b": lb.get(p, "<absent>")})
    return out[:limit]


def outputs_differ(a, b):
    """The output hashes (OUTPUT_HASHES) that differ between two boards, for the runs both have: a list of
    {"cell", "a", "b"} in compare()'s form. They are outside the core; this says so instead of leaving them unsaid."""
    ra, rb = _keyed(a.get("runs")), _keyed(b.get("runs"))
    return [{"cell": "runs[%s].%s" % (k, f), "a": ra[k].get(f, "<absent>"), "b": rb[k].get(f, "<absent>")}
            for k in sorted(set(ra) & set(rb)) for f in OUTPUT_HASHES if ra[k].get(f, "<absent>") != rb[k].get(f, "<absent>")]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--board", required=True)
    ap.add_argument("--compare", metavar="OTHER")
    ap.add_argument("--write-core", metavar="FILE", help="also write the board core's canonical bytes to FILE")
    ap.add_argument("--schema", choices=sorted(SCHEMAS), default=SCHEMA, help="the core as this schema defined it")
    ap.add_argument("--named", action="store_true",
                    help="check the board_core_sha256 the board names; prints it and the schema it recomputes under")
    a = ap.parse_args(argv)
    if a.compare and a.schema != SCHEMA:
        ap.error("--compare compares the current core only")
    board = json.load(open(a.board, encoding="utf-8"))
    if a.named:
        schema = named_schema(board)
        if schema is None:
            print("this board names no board_core_sha256" if not (isinstance(board, dict) and board.get("board_core_sha256"))
                  else "the board_core_sha256 this board names does not recompute under any schema: " + ", ".join(sorted(SCHEMAS)))
            return 1
        print("%s %s" % (board["board_core_sha256"], schema))
        return 0
    if a.write_core:
        with open(a.write_core, "wb") as f:
            f.write(core_bytes(board, a.schema))
    if a.compare:
        other = json.load(open(a.compare, encoding="utf-8"))
        cells = compare(board, other)
        print(json.dumps({"a": core_sha256(board), "b": core_sha256(other), "cells": cells,
                          "outputs_differ": outputs_differ(board, other)}, ensure_ascii=False, indent=1, sort_keys=True))
        return 0 if not cells else 1
    print(core_sha256(board, a.schema))
    return 0


if __name__ == "__main__":
    sys.exit(main())
