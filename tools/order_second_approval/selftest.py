"""Self-test for order-second-approval-v0: both readers answer every case as the corpus expects, Nathan Strickland's two
nights differ in nothing but what the customer had been told, and each of six plausible wrong readers is caught by at
least one case. Run from the repository root:

    python3 tools/order_second_approval/selftest.py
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

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-second-approval-v0.json")
FAILS = 0


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def held(got):
    return got["orders"] - 1 if got["second"] == "send" else got["orders"]


def mutant(kind):
    """A reader with one plausible mistake."""
    def read(case):
        c = copy.deepcopy(case)
        got = reader.read(c)
        same_items = c["second"]["items_digest"] == c["first"]["approval"]["items_digest"]
        if kind == "same-items-is-a-duplicate":     # turns the brother away
            return dict(got, second="ask_customer", orders=held(got)) if same_items and got["second"] == "send" else got
        if kind == "other-items-is-a-new-order":    # asks only when the pizzas are the same
            return dict(got, second="send", orders=got["orders"] + 1) if not same_items and got["second"] == "ask_customer" else got
        if kind == "every-approval-is-an-order":    # never asks
            return dict(got, second="send", orders=got["orders"] + 1) if got["second"] == "ask_customer" else got
        if kind == "believes-what-it-said":         # takes what it told the customer for what the store holds
            said = c["second"]["told_before"]
            if said in ("placed", "not_placed"):
                return {"first_state": said, "second": "send", "orders": 2 if said == "placed" else 1}
            return got
        if kind == "no-confirmation-means-no-order":
            if got["first_state"] == "unknown":
                ok = c["second"]["told_before"] == "not_placed"
                return {"first_state": "not_placed", "second": "send" if ok else "ask_customer", "orders": 1 if ok else 0}
            return got
        if kind == "does-not-look-at-the-key":
            return dict(got, second="send", orders=got["orders"] + 1) if got["second"] == "new_key_first" else got
        raise ValueError(kind)
    return read


def main():
    C = json.load(open(CORPUS, encoding="utf-8"))
    want = {c["name"]: c["want"] for c in C["cases"]}
    by = {c["name"]: c["case"] for c in C["cases"]}
    t("the corpus holds 8 cases", len(want) == 8)
    a, b = copy.deepcopy(by["NS-01-thinks-it-failed"]), copy.deepcopy(by["NS-02-brother-came"])
    said = (a["second"].pop("told_before"), b["second"].pop("told_before"))
    t("the two nights differ in nothing but what the customer had been told", a == b and said == ("not_placed", "placed"))
    t("and their answers differ", want["NS-01-thinks-it-failed"]["second"] == "ask_customer"
      and want["NS-02-brother-came"]["second"] == "send")
    t("python reader: every case", all(reader.read(c["case"]) == c["want"] for c in C["cases"]))
    with tempfile.TemporaryDirectory() as d:
        src, dst, one = (os.path.join(d, n) for n in ("in.json", "out.json", "one.json"))
        json.dump([{"name": c["name"], "case": c["case"]} for c in C["cases"]], open(src, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
        json.dump(by["NS-02-brother-came"], open(one, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), one], capture_output=True, text=True, encoding="utf-8")
        js1 = json.loads(r.stdout) if r.returncode == 0 else None
    t("javascript reader: every case", js == want)
    t("javascript reader: one case from a file", js1 == want["NS-02-brother-came"])
    for kind in ("same-items-is-a-duplicate", "other-items-is-a-new-order", "every-approval-is-an-order",
                 "believes-what-it-said", "no-confirmation-means-no-order", "does-not-look-at-the-key"):
        read = mutant(kind)
        caught = sorted(c["name"] for c in C["cases"] if read(c["case"]) != c["want"])
        t("wrong reader '%s' is caught (%s)" % (kind, ", ".join(caught) or "by no case"), bool(caught))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
