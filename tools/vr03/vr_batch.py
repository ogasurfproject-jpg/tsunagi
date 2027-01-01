"""This project's reader of draft-wright-verdict-record-03 (vr_check_03.py beside this file, unchanged) on the TSUNAGI
board's batch: python3 -I -B vr_batch.py @in @out.

@in is a JSON array [{"name", "vector"}], each vector holding the checker's inputs only (record_b64, record_sha256,
evidence_items, upper_time_bound, policy, policy_sha256, hold, evidence_fetch) and no expected answer. @out is one JSON
object keyed by case name; each value is {"state", "steps", "named"} as vr_check_03.py gives them, or {"error": "<why>"}.
Standard library only."""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANSWER = ("expected", "expected_under_02", "depends_on_interpretation", "decided_by")


def reader():
    spec = importlib.util.spec_from_file_location("vr_check_03", os.path.join(HERE, "vr_check_03.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: vr_batch.py @in @out")
    batch = json.load(open(argv[1], encoding="utf-8"))
    r = reader()
    out = {}
    for c in batch:
        v = c["vector"]
        if any(k in v for k in ANSWER):
            sys.exit("an expected answer is in the batch")
        try:
            a = r.run_vector(v)
            out[c["name"]] = {"state": a.get("state"), "steps": a.get("steps"), "named": a.get("named")}
        except Exception as e:  # one case's crash is its answer, not the run's end
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, sort_keys=True, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
