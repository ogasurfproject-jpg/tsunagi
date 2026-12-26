#!/usr/bin/env python3
"""For .github/workflows/tsunagi-conformance-outside.yml: the outside repositories that have a row on the board, one job
each, so that the reusable workflow can be called on every one of them the way its own repository would call it.

    outside_rows.py [--at board|head]   prints one line, rows=[{"name", "repository", "ref", "row"}, ...]

--at board (the default) takes the commits of the last nightly board kept in ops/tsunagi/board.json, where every cell
passed or is written down as a difference, so a job that fails says something about the workflow and not about a change
in somebody else's repository. A repository is called without a row, as the file its author would copy does; one
whose rows are all pinned is called row by row, at each pin. --at head takes each repository's default branch now, and
never names a row: what its author would see today. A row the board does not have yet is left out until it has.

Standard library only; it reads this checkout and sends nothing.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "tsunagi"))
import ci_run  # noqa: E402


def jobs(spec, board, at):
    seen, out = [], []
    for impl in spec["implementations"]:
        key = ci_run.repo_key(impl.get("repo"))
        if impl.get("ours") or not key or key in seen:
            continue
        seen.append(key)
        repository = impl["repo"][len("https://github.com/"):].removesuffix(".git")
        ids, _ = ci_run.rows_of(spec, impl["repo"])
        known = {i["id"]: i for i in spec["implementations"]}
        if at == "head":
            out.append({"name": repository, "repository": repository, "ref": "", "row": ""})
        elif known[ids[0]].get("pin"):
            out += [{"name": repository + ", " + i, "repository": repository, "ref": known[i]["pin"], "row": i} for i in ids]
        else:
            commits = [((board.get("implementations") or {}).get(i) or {}).get("commit") for i in ids]
            if all(commits):
                out.append({"name": repository, "repository": repository, "ref": commits[0], "row": ""})
    return out


def main(argv):
    at = "board"
    if argv[1:2] == ["--at"] and len(argv) == 3 and argv[2] in ("board", "head"):
        at = argv[2]
    elif argv[1:]:
        print(__doc__, file=sys.stderr)
        return 2
    board = json.load(open(os.path.join(ROOT, "ops", "tsunagi", "board.json"), encoding="utf-8"))
    print("rows=" + json.dumps(jobs(ci_run.registry(), board, at), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
