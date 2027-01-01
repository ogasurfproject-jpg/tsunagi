"""Self-test for order-lost-ack-v0: both readers answer every case as the corpus expects, and each of five plausible wrong
readers is caught by at least one case. Run from the repository root:

    python3 tools/order_lost_ack/selftest.py
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-lost-ack-v0.json")
FAILS = 0


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def mutant(kind):
    """A reader with one plausible mistake."""
    def read(case):
        c = copy.deepcopy(case)
        if kind == "no-confirmation-means-no-order":   # the pizzeria mistake
            got = reader.read(c)
            if got["state"] == "unknown":
                return {"state": "not_placed", "orders": 0, "may_send": "same_key_only", "tell_customer": "not_placed"}
            return got
        if kind == "trusts-any-signature":
            real = reader.verifies
            reader.verifies = lambda item, store, want: item.get("payload", {}).get("type") == want
            try:
                return reader.read(c)
            finally:
                reader.verifies = real
        if kind == "ignores-as-of":
            for a in c["attempts"]:
                a["sent_at"] = "0000-00-00T00:00:00Z"   # every answer now looks newer than every attempt
            return reader.read(c)
        if kind == "counts-keys-not-orders":
            got = reader.read(c)
            if got["state"] == "duplicate":
                return {"state": "placed", "orders": 1, "may_send": "no", "tell_customer": "placed"}
            return got
        if kind == "only-the-approval-key":
            k = c["approval"]["order_key"]
            c["attempts"] = [a for a in c["attempts"] if a["order_key"] == k]
            return reader.read(c)
        raise ValueError(kind)
    return read


def main():
    C = json.load(open(CORPUS, encoding="utf-8"))
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 10 cases", len(want) == 10)
    t("python reader: every case", all(reader.read(c["case"]) == c["want"] for c in C["cases"]))
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump([{"name": c["name"], "case": c["case"]} for c in C["cases"]], open(src, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
    t("javascript reader: every case", js == want)
    for kind in ("no-confirmation-means-no-order", "trusts-any-signature", "ignores-as-of", "counts-keys-not-orders",
                 "only-the-approval-key"):
        read = mutant(kind)
        caught = sorted(c["name"] for c in C["cases"] if read(c["case"]) != c["want"])
        t("wrong reader '%s' is caught (%s)" % (kind, ", ".join(caught) or "by no case"), bool(caught))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
