#!/usr/bin/env python3
"""Prints which answers differ: compare.py answers.json out.json notes.json "a title". Always exits 0 once the files are read.

An answer is a list of names, or {"fail": [...], "not_run": [...]}. A check that was not run did not pass, and is shown as not run. An
answer that is missing or incomplete is an error."""
import json
import sys


def names(said):
    """What did not pass, or None where there is no whole answer."""
    return said if isinstance(said, list) else said["fail"] + said["not_run"] if isinstance(said, dict) and set(said) == {"fail", "not_run"} else None


def main(answers, out, notes, title):
    a, o, n = (json.load(open(p, encoding="utf-8")) for p in (answers, out, notes))
    differ = [k for k in sorted(a) if k not in o or names(o[k]) is None or sorted(names(o[k])) != sorted(a[k])]
    not_run = sum(len(v["not_run"]) for v in o.values() if isinstance(v, dict) and "not_run" in v)
    print("\n### %s\n\n%d of %d answers are the same. %d checks were not run.\n" % (title, len(a) - len(differ), len(a), not_run))
    if differ:
        print("| Case | What it is | Must not pass | Did not pass |\n|---|---|---|---|")
    for k in differ:
        said = o.get(k, {"error": "no answer"})
        got = "error: %s" % said.get("error", "not a whole answer") if names(said) is None else ", ".join(names(said)) or "nothing"
        print("| %s | %s | %s | %s |" % (k, n[k], ", ".join(a[k]) or "nothing", got))


if __name__ == "__main__":
    main(*sys.argv[1:5])
