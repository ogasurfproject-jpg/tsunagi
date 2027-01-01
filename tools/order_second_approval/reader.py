"""A reader for order-second-approval-v0 (SPEC.md beside this file). The first approval is read by order-lost-ack-v0's
reader (tools/order_lost_ack/reader.py). Python 3.11+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import importlib.util
import json
import os
import sys

_s = importlib.util.spec_from_file_location(
    "order_lost_ack_reader", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "order_lost_ack", "reader.py"))
LA = importlib.util.module_from_spec(_s)
_s.loader.exec_module(LA)


def read(case):
    first, second = case["first"], case["second"]
    r = LA.read(dict(first, store_key=case["store_key"]))
    state, held = r["state"], r["orders"]
    if state == "unknown":
        return {"first_state": state, "second": "lookup_first", "orders": None}
    if second["told_before"] != r["tell_customer"]:
        return {"first_state": state, "second": "ask_customer", "orders": held}
    if second["order_key"] in {a["order_key"] for a in first["attempts"]}:
        return {"first_state": state, "second": "new_key_first", "orders": held}
    return {"first_state": state, "second": "send", "orders": held + 1}


def main(argv):
    if argv[:1] == ["--batch"] and len(argv) == 3:
        out = {}
        for b in json.load(open(argv[1], encoding="utf-8")):
            try:
                out[b["name"]] = read(b["case"])
            except Exception as e:   # one malformed case does not take the others with it
                out[b["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
        with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1, sort_keys=True)
        return 0
    if len(argv) == 1:
        print(json.dumps(read(json.load(open(argv[0], encoding="utf-8"))), sort_keys=True))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
