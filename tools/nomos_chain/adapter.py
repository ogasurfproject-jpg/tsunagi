#!/usr/bin/env python3
"""Runs AgentNOMOS's own verifier on each case, and writes down the names of the checks that did not pass. The one small file a row needs.

    python3 tools/nomos_chain/adapter.py <their repository> in.json out.json

Their program is not changed: each triple goes into three files and verifier/verify_bundle.py is called as its README says. An answer
keeps apart what failed and what was not run: {"fail": [...], "not_run": [...]}. A case whose output does not name 21 different checks is
written as an error, never as an answer."""
import json
import os
import re
import subprocess
import sys
import tempfile

LINE = re.compile(r"(PASS|FAIL|NOT_RUN)\s+\[(?:CRYPTO|RECOMP|INSPECT)\] (\S+)")


def main(repo, source, target):
    with open(source, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    out = {}
    with tempfile.TemporaryDirectory() as t:
        paths = {k: os.path.join(t, k + ".json") for k in ("allow", "deny", "jwks")}
        for c in cases:
            for k, path in paths.items():
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(c[k])
            p = subprocess.run([sys.executable, os.path.join(repo, "verifier", "verify_bundle.py"), *[x for k, path in paths.items() for x in ("--" + k, path)]],
                               capture_output=True, text=True, encoding="utf-8", timeout=120)
            said = [m.groups() for m in map(LINE.match, p.stdout.splitlines()) if m]
            names = [n for _, n in said]
            out[c["name"]] = ({"fail": [n for s, n in said if s == "FAIL"], "not_run": [n for s, n in said if s == "NOT_RUN"]} if len(names) == len(set(names)) == 21 else
                              {"error": "%d checks named, exit %d: %s" % (len(set(names)), p.returncode, (p.stderr.strip().splitlines() or ["no message"])[-1][-200:])})
    with open(target, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
