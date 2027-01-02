#!/usr/bin/env python3
"""Prints which answers differ: compare.py answers.json out.json notes.json "a title". Always exits 0 once the files are read."""
import json
import sys


def main(answers, out, notes, title):
    a, o, n = (json.load(open(p, encoding="utf-8")) for p in (answers, out, notes))
    differ = [k for k in sorted(a) if o.get(k) != a[k]]
    print("\n### %s\n\n%d of %d answers are the same.\n" % (title, len(a) - len(differ), len(a)))
    if differ:
        print("| Case | What it is | Must not pass | Did not pass |\n|---|---|---|---|")
    for k in differ:
        got = o.get(k, {"error": "no answer"})
        print("| %s | %s | %s | %s |" % (k, n[k], ", ".join(a[k]) or "nothing", got["error"] if isinstance(got, dict) else ", ".join(got) or "nothing"))


if __name__ == "__main__":
    main(*sys.argv[1:5])
