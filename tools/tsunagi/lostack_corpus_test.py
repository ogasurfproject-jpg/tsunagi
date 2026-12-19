"""Offline checks of lostack_corpus.py, the board's referee for order-lost-ack-v0: python3 -I tools/tsunagi/lostack_corpus_test.py

No network. The corpus is rebuilt by its builder and must match the pinned copy byte for byte; both readers of this project
are run on every case; and the referee is given right answers, then answers broken one way at a time.
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LA = os.path.join(ROOT, "tools", "order_lost_ack")
NAME = "order-lost-ack-v0"
FAILS = []
COUNT = [0]


def check(what, cond, detail=""):
    COUNT[0] += 1
    print(("ok  " if cond else "NG  ") + what + ("" if cond else "  " + str(detail)[-800:]))
    if not cond:
        FAILS.append(what)


def by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    lc = by_path("lostack_corpus_under_test", os.path.join(HERE, "lostack_corpus.py"))
    cases, batch = lc.load(NAME)
    check("the corpus loads with 10 cases and a batch without answers",
          len(cases) == 10 and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, os.path.join(LA, "build_corpus.py"), "--check"], capture_output=True, text=True)
    check("the pinned corpus is what build_corpus.py makes", r.returncode == 0, r.stdout + r.stderr)

    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.json")
        json.dump(batch, open(src, "w"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py", "--batch", src, os.path.join(d, "py.json")]),
                           ("javascript", ["node", "reader.mjs", "--batch", src, os.path.join(d, "js.json")])):
            p = subprocess.run(cmd, cwd=LA, capture_output=True, text=True)
            out = os.path.join(d, "py.json" if label == "python" else "js.json")
            res = json.load(open(out)) if p.returncode == 0 and os.path.exists(out) else None
            s = lc.score(NAME, cases, res, 10)
            check("the %s reader reproduces 10 of 10" % label, s["reproduced"] == 10, s)

    right = dict(cases)
    check("right answers score 10 of 10", lc.score(NAME, cases, right, 10)["reproduced"] == 10)
    first = sorted(cases)[0]
    lost = "LA-02-lost-confirmation"

    def broken(change):
        res = copy.deepcopy(right)
        change(res)
        return lc.score(NAME, cases, res, 10)

    s = broken(lambda r: r[lost].update({"state": "not_placed", "orders": 0, "may_send": "same_key_only",
                                         "tell_customer": "not_placed"}))
    check("'no confirmation means no order' loses the lost-confirmation case", s["reproduced"] == 9 and not s["per_vector"][lost]["ok"])
    s = broken(lambda r: r[lost].update({"tell_customer": "not_placed"}))
    check("one field wrong is a miss", s["reproduced"] == 9)
    s = broken(lambda r: r.pop(first))
    check("a missing case is a miss", s["reproduced"] == 9 and s["per_vector"][first]["problem"] == "missing")
    s = broken(lambda r: r.update({first: {"error": "boom"}}))
    check("an error is a miss", s["reproduced"] == 9 and s["per_vector"][first]["problem"].startswith("error"))
    s = broken(lambda r: r[first].update({"why": "extra field"}))
    check("an answer with another shape is a miss", s["reproduced"] == 9)
    s = broken(lambda r: r[first].update({"orders": True}))
    check("orders true is not a number", s["reproduced"] == 9)
    s = broken(lambda r: r[first].update({"state": ["placed"]}))
    check("a state that is a list is a miss, not an exception (found by fuzz_untrusted_test.py)",
          s["reproduced"] == 9 and s["per_vector"][first]["problem"].startswith("state"))
    s = broken(lambda r: r[first].update({"may_send": {"no": True}}))
    check("may_send that is an object is a miss", s["reproduced"] == 9 and "string or null" in s["per_vector"][first]["problem"])
    s = broken(lambda r: r.update({"LA-99-extra": right[first]}))
    check("an extra case is reported", s.get("extra_cases") == ["LA-99-extra"])
    check("no output file is reported", lc.score(NAME, cases, None, 10)["problem"].startswith("the implementation wrote no"))
    check("an output that is not an object is reported", "not a JSON object" in lc.score(NAME, cases, [], 10)["problem"])

    print("%d checks, %d failed" % (COUNT[0], len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
