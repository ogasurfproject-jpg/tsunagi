#!/usr/bin/env python3
"""TSUNAGI board core: the part of a nightly board.json that another run of the same commits must give again, byte for byte.

board.json holds fields that change every time the board is made, even from the same commits: when it was measured, how
many seconds each run took, the ledger row (it reads the live ledger at that moment), OCTA's row (its own job reads the
live front doors; a re-derivation does not run it), the differential (fresh keys and signatures every run), and
board_sha256 itself. The board core is board.json with exactly the fields in EXCLUDED taken
out, written as canonical JSON (sorted keys, no spaces, UTF-8). Its sha256 is board_core_sha256. Two runs of the board
at the same repository_commit and the same implementation commits give the same board core, unless an implementation
answers differently, and then compare() names the cells that differ.

EXCLUDED is fixed. board_core_test.py fails when it changes, and REDERIVE.md lists the same fields: a field can leave the
core only by a change to both, reviewed in a pull request, never quietly.

Usage:
  python3 board_core.py --board ops/tsunagi/board.json            prints board_core_sha256
  python3 board_core.py --board A --compare B                     prints the cells where the cores of A and B differ (JSON)
  python3 board_core.py --board B --write-core FILE               also writes the core's bytes (sha256 of FILE is the core)
Standard library only. No implementation's code runs here.
"""
import argparse, copy, hashlib, json, sys

SCHEMA = "hs-tsunagi-board-core-v1"

# (where, field, why). "board" is the top level of board.json, "runs[]" is every element of runs.
EXCLUDED = (
    ("board", "board_sha256", "the sha256 of the whole board, measured_at included"),
    ("board", "board_core_sha256", "this digest itself"),
    ("board", "measured_at", "the clock of the run that made the board"),
    ("board", "ledger_vlc", "reads the live ledger when the board is made; another run reads another head"),
    ("board", "octa_vlc", "OCTA's row, made in its own job from the live front doors; a re-derivation does not run it"),
    ("board", "differential", "fresh keys and signatures every run; there is no frozen answer to give again"),
    ("runs[]", "seconds", "how long a run took on that runner"),
)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def core(board):
    """The board core: a copy of board with the EXCLUDED fields taken out. The board itself is not changed."""
    if not isinstance(board, dict):
        raise ValueError("a board is a JSON object")
    c = copy.deepcopy(board)
    for where, field, _ in EXCLUDED:
        if where == "board":
            c.pop(field, None)
        elif where == "runs[]":
            for r in c.get("runs") or []:
                if isinstance(r, dict):
                    r.pop(field, None)
        else:
            raise ValueError("unknown place %r" % where)
    return {"schema": SCHEMA, "board": c}


def core_bytes(board):
    return canonical(core(board)).encode("utf-8")


def core_sha256(board):
    return hashlib.sha256(core_bytes(board)).hexdigest()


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--board", required=True)
    ap.add_argument("--compare", metavar="OTHER")
    ap.add_argument("--write-core", metavar="FILE", help="also write the board core's canonical bytes to FILE")
    a = ap.parse_args(argv)
    board = json.load(open(a.board, encoding="utf-8"))
    if a.write_core:
        with open(a.write_core, "wb") as f:
            f.write(core_bytes(board))
    if a.compare:
        other = json.load(open(a.compare, encoding="utf-8"))
        cells = compare(board, other)
        print(json.dumps({"a": core_sha256(board), "b": core_sha256(other), "cells": cells}, ensure_ascii=False, indent=1, sort_keys=True))
        return 0 if not cells else 1
    print(core_sha256(board))
    return 0


if __name__ == "__main__":
    sys.exit(main())
