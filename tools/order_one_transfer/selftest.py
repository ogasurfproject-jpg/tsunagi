"""Self-test for order-one-transfer-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/order_one_transfer/selftest.py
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

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-one-transfer-v0.json")
FAILS = 0
KEPT = '    kept = {(which(k), k["checkout_id"]) for k in case["kept"] if which(k) and text(k.get("checkout_id"))}\n'
FREE = 'worth.add("another_order" if claims else "nobody_said_which")'
CONTEST = "if me in claims and len(claims) > 1:"
NAME = "    return tuple(n.encode(\"utf-8\") for n in names) + (int(index),)\n"
INDEX = 'names, index = [t.get(k) for k in ("rail", "network", "tx")], t.get("index")'
SEEN = "seen.setdefault(which(t), []).append(t)"
LOOK = '        elif looks and not fits(looks[0], effect):\n'
PAYS = "elif looks or (one, me) in kept:"
BY = "by = min(pays, key=lambda one: ((one, me) not in kept, one))"
AMOUNTS = 'paid, wanted = (len(moved["amount"]), moved["amount"]), (len(effect["amount"]), effect["amount"])   # digits of any length, as numbers'
RELATION = 'return paid == wanted if effect["relation"] == "exact" else paid >= wanted'
EXTRA = "len(pays) - 1\n"
# a plausible mistake: what it does, and the line of reader.py it changes
WRONG = (
    ("a payment that fits is this order's", FREE, 'worth.add("another_order") if claims else pays.append(one)'),
    ("a payment that fits is this order's when no other open order fits", FREE,
     'worth.add("another_order") if claims else pays.append(one) if sum(o["effect"] == effect for o in case["orders"]) == 1 else worth.add("nobody_said_which")'),
    ("whoever looked for it owns it", FREE,
     'worth.add("another_order") if claims else pays.append(one) if any(s["checkout_id"] == me and which(s["transfer"]) == one for s in case["seen"]) else worth.add("nobody_said_which")'),
    ("what was found for another order does not exist", '    for s in case["seen"]:\n', '    for s in (s for s in case["seen"] if s["checkout_id"] == me):\n'),
    ("the first of two claims counts", CONTEST, 'if me in claims and len(claims) > 1 and [b["checkout_id"] for b in case["kept"] + case["belongs"] if which(b) == one][0] != me:'),
    ("the last of two claims counts", CONTEST, 'if me in claims and len(claims) > 1 and [b["checkout_id"] for b in case["kept"] + case["belongs"] if which(b) == one][-1] != me:'),
    ("what was kept wins over a later claim", CONTEST, "if me in claims and len(claims) > 1 and (one, me) not in kept:"),
    ("two claims are no problem", CONTEST, "if False:"),
    ("a quarrel of others is this order's quarrel", CONTEST, "if len(claims) > 1:"),
    ("what was kept is not read", KEPT, "    kept = set()\n"),
    ("what was kept has to be seen again", PAYS, "elif looks:"),
    ("what was said does not have to be seen", PAYS, "elif True:"),
    ("a claim does not have to say who makes it", ' and text(b.get("said_by"))', ""),
    ("the transaction is the transfer", NAME, "    return tuple(n.encode(\"utf-8\") for n in names) + (0,)\n"),
    ("no index means the first one", INDEX, INDEX.replace('t.get("index")', 't.get("index", 0)')),
    ("an index may be a text", INDEX, INDEX + "\n    index = int(index) if isinstance(index, str) and index.isdigit() else index"),
    ("the network is not part of the name", INDEX, INDEX + "\n    names[1] = names[1] and 'chain-a'"),
    ("the rail is not part of the name", INDEX, INDEX + "\n    names[0] = names[0] and 'token-transfer'"),
    ("an empty transaction id is an id", "if not all(text(n) for n in names)", "if not all(isinstance(n, str) for n in names)"),
    ("the last of two different sights counts", SEEN, "seen[which(t)] = [t]"),
    ("every sight is a payment", EXTRA, 'sum(len(seen.get(p, [1])) for p in pays) - 1\n'),
    ("a second payment is not mentioned", EXTRA, "0\n"),
    ("a transfer that nobody claimed is extra", FREE, 'worth.add("another_order" if claims else "nobody_said_which"); free = locals().get("free", 0) + (not claims)',
     EXTRA, 'len(pays) - 1 + locals().get("free", 0)\n'),
    ("what was kept does not come first", BY, "by = min(pays)"),
    ("transfers are sorted as text", BY, "by = min(pays, key=lambda one: ((one, me) not in kept, one[:3], str(one[3])))"),
    ("a claim is worth more than the amount", LOOK, "        elif looks and not fits(looks[0], effect) and me not in claims:\n"),
    ("a kept note is worth more than the amount", LOOK, "        elif looks and not fits(looks[0], effect) and (one, me) not in kept:\n"),
    ("the amount is always a minimum", RELATION, "return paid >= wanted"),
    ("the amount is always exact", RELATION, "return paid == wanted"),
    ("amounts are compared as text", AMOUNTS, 'paid, wanted = moved["amount"], effect["amount"]'),
    ("amounts are compared as floating point numbers", AMOUNTS, 'paid, wanted = float(moved["amount"]), float(effect["amount"])'),
    ("the token does not matter", "any(moved.get(k) != effect[k] for k in PLACE)", 'any(moved.get(k) != effect[k] for k in PLACE if k != "asset")'),
    ("the digest is not computed", 'if digest(effect) != found[0]["effect_sha256"]:', "if False:"),
    ("the digest of every order is checked", 'if digest(effect) != found[0]["effect_sha256"]:', 'if any(digest(o["effect"]) != o["effect_sha256"] for o in case["orders"]):'),
    ("no relation means a minimum", "    if not clear(effect):\n", "    effect = {'relation': 'minimum', **effect}\n    found[0] = dict(found[0], effect_sha256=digest(effect))\n    if not clear(effect):\n"),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(*changes):
    """reader.py's read with one place changed, or two that belong together."""
    with open(os.path.join(HERE, "reader.py"), encoding="utf-8") as f:
        src = f.read()
    for old, new in zip(changes[::2], changes[1::2]):
        if src.count(old) != 1:
            raise ValueError("reader.py does not hold this once: " + old)
        src = src.replace(old, new)
    space = {"__name__": "wrong"}
    exec(compile(src, "wrong reader", "exec"), space)   # our own file, one place changed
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
    """A case with its lists mixed with another's, and one to four values replaced or dropped."""
    c, other = copy.deepcopy(rnd.choice(cases)), copy.deepcopy(rnd.choice(cases))
    for k in ("seen", "belongs", "kept"):
        pool = c[k] + other[k]
        c[k] = [copy.deepcopy(x) for x in rnd.sample(pool, rnd.randint(0, len(pool)))]
    if rnd.random() < 0.3:
        c["order"] = rnd.choice(("order-A", "order-B"))
    junk = (None, 7, "", "x", "12", "11", "9", "010", "12\n", "\u0662", "1e1", "exact", "minimum", "finalized", "order-A", "order-B", "order-C", "tx-1", "tx-2",
            "tx-\uff5e", "tx-\U0001f355", "\ud83c", "chain-b", "a b", "tab\t\"quote\"\\")
    index = (None, 0, 1, 2, 9, 10, 10.0, 10.5, -1, True, "0", 2 ** 53 - 1, 2 ** 53)
    mine = [o for o in c["orders"] if o["checkout_id"] == c["order"]]
    spots = [(mine[0]["effect"], k) for k in mine[0]["effect"]] if mine else []
    spots += [(x, k) for x in c["belongs"] + c["kept"] for k in x] * 3
    spots += [(x["transfer"], k) for x in c["seen"] for k in x["transfer"]] * 2 + [(x, "checkout_id") for x in c["seen"]]
    for _ in range(rnd.randint(0, 4) if spots else 0):
        where, k = rnd.choice(spots)
        if rnd.random() < 0.1:
            where.pop(k, None)
        else:
            where[k] = rnd.choice(index if k == "index" else junk)
    if mine and rnd.random() < 0.8:   # otherwise every damaged effect would end at its digest
        try:
            mine[0]["effect_sha256"] = build_corpus.sha(mine[0]["effect"])
        except UnicodeEncodeError:
            pass
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 54 cases", len(C["cases"]) == len(want) == 54)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    said = {(w["state"], w["because"]) for w in want.values()}
    t("the cases use every reason the spec names (%d)" % len(said), len(said) == 12)
    turned = [dict(c["case"], **{k: c["case"][k][::-1] for k in ("orders", "seen", "belongs", "kept")}) for c in C["cases"]]
    t("the order in which the lists come changes no answer", all(answer(reader.read, m) == c["want"] for m, c in zip(turned, C["cases"])))
    asked = [dict(c["case"], seen=[dict(s, checkout_id="order-Z", effect_sha256="0" * 64) for s in c["case"]["seen"]]) for c in C["cases"]]
    t("for which order somebody looked changes no answer", all(answer(reader.read, m) == c["want"] for m, c in zip(asked, C["cases"])))
    both = 0
    for c in C["cases"]:   # one transfer never pays two orders, whatever the case asks
        got = [answer(reader.read, dict(c["case"], order=o["checkout_id"])) for o in c["case"]["orders"]]
        by = [g["by"] for g in got if g["state"] == "settled"]
        both += len(by) != len(set(by))
    t("no transfer pays two orders of the same case", both == 0)
    for what, *changes in WRONG:
        read = wrong(*changes)
        caught = [c["name"][:5] for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
    rnd = random.Random(20261231)
    batch = [{"name": "d%d" % i, "case": damaged([c["case"] for c in C["cases"]], rnd)} for i in range(12000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in batch}
    js = javascript(batch)
    apart = [n for n in py if py[n] != js.get(n)]
    kinds = {"error" if v == "error" else v["state"] + " " + v["because"] for v in py.values()}
    t("both readers give the same answers on 12000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)), not apart and len(kinds) >= 12)
    for n in apart[:4]:
        print("     ", n, py[n], js.get(n), json.dumps(next(b["case"] for b in batch if b["name"] == n))[:1500])
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
