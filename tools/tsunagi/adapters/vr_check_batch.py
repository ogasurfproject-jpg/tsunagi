#!/usr/bin/env python3
"""TSUNAGI adapter for the reference checker of draft-wright-verdict-record (vrcheck.py, Sencor AI, S.L.,
diggertydog/verdict-record-test-vectors), on the board's verdict record corpus (parse "batch_vr_referee",
tools/tsunagi/vr_corpus.py).

  python3 -I vr_check_batch.py <in> <out>      run with the repository's top directory as the working directory

For each case it calls the checker's own run_vector unchanged, on the case's inputs and its name, and writes the state,
the steps and the step or section the report names ({"<case>": {"state", "steps", "named"}}), read from the report as
the repository's run_all.py reads it: no verdict names nothing; a report with no steps names its refused_by_section;
otherwise the named_step's result at that step, or PASS when it names no step. A case the checker raises on is
{"error": ...}. It decides nothing: the board's referee compares.
"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())
import vrcheck  # noqa: E402


def named(got):
    if got.get("state") == "no verdict":
        return None
    steps = got.get("steps")
    if steps is None:
        return "Section " + got["refused_by_section"] if got.get("refused_by_section") else None
    n = got.get("named_step")
    if n is None:
        return "PASS"
    return "%s at step %s" % (steps[n], n)


def main(src, dst):
    with open(src, encoding="utf-8") as f:
        batch = json.load(f)
    out = {}
    for c in batch:
        try:
            got = vrcheck.run_vector(dict(c["vector"], name=c["name"]))
            steps = got.get("steps")
            out[c["name"]] = {"state": got.get("state"),
                              "steps": None if steps is None else {k: steps[k] for k in steps},
                              "named": named(got)}
        except Exception as e:  # one case's crash is its answer, not the run's end
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
