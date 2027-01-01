"""This project's reader of draft-wright-verdict-record-05 (vr_read_05.py beside this file, unchanged since its answers were
published) on the TSUNAGI board's batch: python3 -I -B vr_batch.py @in @out.

@in is a JSON array [{"name", "vector"}], each vector holding the checker's inputs only (record_b64, record_sha256,
evidence_items, upper_time_bound, policy, policy_sha256, hold) and no expected answer. @out is one JSON object keyed by case
name; each value is {"state", "steps", "named"} as vr_read_05.py gives them, or {"error": "<why>"}. Standard library only. No
held implementation is given to the reader: none of the cases on the board binds one."""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS = {"record_b64", "record_sha256", "evidence_items", "upper_time_bound", "policy", "policy_sha256", "hold"}


def reader():
    spec = importlib.util.spec_from_file_location("vr_read_05", os.path.join(HERE, "vr_read_05.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: vr_batch.py @in @out")
    with open(argv[1], encoding="utf-8") as f:
        batch = json.load(f)
    r = reader()
    out = {}
    for c in batch:
        if c["vector"].keys() - INPUTS:
            sys.exit("the batch holds more than the checker's inputs")
        try:
            a = r.read_vector(c["vector"])
            out[c["name"]] = {"state": a["state"], "steps": a["steps"], "named": a["named"]}
        except Exception as e:  # one case's crash is its answer, not the run's end
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, sort_keys=True, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
