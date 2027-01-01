"""Self-test for order-forgotten-key-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/order_forgotten_key/selftest.py
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_corpus  # noqa: E402
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-forgotten-key-v0.json")
FAILS = 0
# a plausible mistake: what it does, and the line of reader.py it changes
WRONG = (
    ("not found means no order, whatever the store remembers", 'p["kept_from"] <= left[k][0] and ', ""),
    ("a store that does not say how far it remembers remembers everything", 'moment(p.get("kept_from"))',
     '(moment(p.get("kept_from")) or p.update(kept_from="0") is None)'),
    ("the memory has to reach back to the last attempt only", 'p["kept_from"] <= left[k][0]', 'p["kept_from"] <= left[k][1]'),
    ("the memory has to start before the attempt", 'p["kept_from"] <= left[k][0]', 'p["kept_from"] < left[k][0]'),
    ("a not found from before the last attempt counts", ' and left[k][1] < p["as_of"]', ""),
    ("a not found for one key speaks for all of them", "for k in about & set(left)", "for k in left"),
    ("the checkout is never asked for", 'p.get("by") == "checkout_id" and text(p["value"], ap["checkout_id"])', "False"),
    ("any checkout will do", ' and text(p["value"], ap["checkout_id"])', ""),
    ("a receipt for any checkout will do", 'and text(p.get("checkout_id"), ap["checkout_id"])', ""),
    ("an order found before the last attempt does not count", 'if p.get("found") is True and ids',
     'if p.get("found") is True and ids and p["as_of"] > max(v[1] for v in left.values())'),
    ("one key is one order", '"placed" if len(orders) == 1 else "duplicate"', '"placed" if len(set(keys)) == 1 else "duplicate"'),
    ("any signature will do", "key.verify(bytes", "max(bytes"),
    ("a key is remembered for ever", "return (now - first).total_seconds() < n", "return True"),
    ("a key is remembered through its last second", ".total_seconds() < n", ".total_seconds() <= n"),
    ("a key is remembered from the last attempt", "for first, _ in left.values()", "for _, first in left.values()"),
    ("a store that has not said how long remembers for a day", 'n, now = case.get("key_kept_seconds")',
     'n, now = case.get("key_kept_seconds") or 86400'),
    ("the same key is safe when two keys went out", "len(left) == 1 and ", ""),
    ("no answer means no order", 'return {"state": "unknown", "orders": None', 'return {"state": "not_placed", "orders": 0'),
    ("a request that never left is unknown", 'if a.get("transport") in ("sent", "timeout")', "if True"),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(old, new):
    """reader.py's read with one line changed."""
    src = open(os.path.join(HERE, "reader.py"), encoding="utf-8").read()
    if src.count(old) != 1:
        raise ValueError("reader.py does not hold this line once: " + old)
    space = {"__name__": "wrong"}
    exec(compile(src.replace(old, new), "wrong reader", "exec"), space)   # our own file, one line changed
    return space["read"]


def answer(read, case):
    try:
        return read(copy.deepcopy(case))
    except Exception:
        return "error"


def javascript(batch):
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            json.dump(batch, f)
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            return {}
        with open(dst, encoding="utf-8") as f:
            return {k: ("error" if "error" in v else v) for k, v in json.load(f).items()}


def damaged(cases, rnd):
    """A case with one to three members replaced, dropped or taken from another case, some of them signed again."""
    c = copy.deepcopy(rnd.choice(cases))
    junk = (None, True, False, 0, 1, 86400, 90000.0, -5, "", "x", "ok-7f3a91c2", "ok-c84e0d55", "co-52b1", "o-1001",
            [], ["o-1001"], ["o-1001", "o-1003"], [1], "order_key", "checkout_id", "2026-12-26T09:00:00Z",
            "2026-12-26T09:00:01Z", "2026-12-27T08:59:59Z", "2026-02-30T00:00:00Z", "2026-12-26T24:00:00Z",
            "2026-12-26T09:00:00Z\n", "2026-12-26")
    for _ in range(rnd.randint(1, 3)):
        spots = [(c, k) for k in ("now", "key_kept_seconds")]
        spots += [(c["approval"], k) for k in ("checkout_id", "items_digest")]
        spots += [(a, k) for a in c["attempts"] for k in ("order_key", "sent_at", "transport")]
        signed = [x for part in ("receipts", "lookups") for x in c[part]]
        spots += [(x["payload"], k) for x in signed for k in list(x["payload"])] * 2
        where, k = rnd.choice(spots)
        if where is not c and where is not c["approval"] and rnd.random() < 0.1:
            where.pop(k, None)
        else:
            where[k] = rnd.choice([v for v in junk if where is c or not isinstance(v, float)])   # no payload holds 90000.0
        if rnd.random() < 0.3:
            other = rnd.choice(cases)
            part = rnd.choice(("receipts", "lookups", "attempts"))
            c[part] = c[part] + copy.deepcopy(other[part])
        for x in signed:
            if rnd.random() < 0.9 and isinstance(x["payload"].get("type"), str):
                x["sig_hex"] = build_corpus.signed(x["payload"])["sig_hex"]
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 26 cases", len(C["cases"]) == len(want) == 26)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    for what, old, new in WRONG:
        read = wrong(old, new)
        caught = [c["name"][:5] for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
    rnd = random.Random(20261226)
    batch = [{"name": "d%d" % i, "case": damaged([c["case"] for c in C["cases"]], rnd)} for i in range(4000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in batch}
    js = javascript(batch)
    apart = [n for n in py if py[n] != js.get(n)]
    kinds = {json.dumps(v, sort_keys=True) for v in py.values()}
    t("both readers give the same answers on 4000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)),
      not apart and len(kinds) >= 6)
    for n in apart[:3]:
        print("     ", n, py[n], js.get(n))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
