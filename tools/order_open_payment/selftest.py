"""Self-test for order-open-payment-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/order_open_payment/selftest.py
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

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-open-payment-v0.json")
FAILS = 0
CLEAR = "    if not clear(attempt[\"effect\"]):\n"
DIGEST = 'if not digest(attempt["effect"]) == attempt["effect_sha256"] == entry["effect_sha256"]:'
IDS = 'if any(answer.get(k) != attempt[k] for k in ("checkout_id", "effect_sha256")):'
ENTRY = 'if entry["checkout_id"] != attempt["checkout_id"] or entry["key"] != attempt["key"]:'
NAMED = 'if not text(answer.get("source")) or answer.get("level") not in LEVELS or not height(answer.get("height")):'
MOVED = 'if any(moved.get(k) != effect[k] for k in PLACE) or not fits(moved.get("amount"), effect):'
RELATION = 'return paid == wanted if effect["relation"] == "exact" else paid >= wanted'
AMOUNTS = "    paid, wanted = (len(amount), amount), (len(effect[\"amount\"]), effect[\"amount\"])   # digits of any length, compared as numbers\n"
NOTHING = 'return "cannot_happen" if enough and over and whole else "not_absence"'
SAME = 'for k in ("checkout_id", "key", "effect_sha256"))'
# a plausible mistake: what it does, and the line of reader.py it changes
WRONG = (
    ("the payment is judged by the order as it is today", "    found = {worth(a, attempt) for a in answers}\n",
     "    attempt = dict(attempt, effect=dict(attempt['effect'], amount=case['order_now']['total'], destination=case['order_now']['pay_to']))\n"
     "    found = {worth(a, attempt) for a in answers}\n"),
    ("the digest in the note is not compared", DIGEST, 'if digest(attempt["effect"]) != attempt["effect_sha256"]:'),
    ("the digest in the attempt is believed and not computed", DIGEST, 'if attempt["effect_sha256"] != entry["effect_sha256"]:'),
    ("a remark inside the effect does no harm", "effect.keys() == MEMBERS", "effect.keys() >= MEMBERS"),
    ("no relation means exact", CLEAR, "    attempt = dict(attempt, effect={'relation': 'exact', **attempt['effect']}, effect_sha256=None) if 'relation' not in attempt['effect'] else attempt\n"
     "    if attempt['effect_sha256'] is None:\n        attempt = dict(attempt, effect_sha256=digest(attempt['effect']))\n"
     "        entry = dict(entry, effect_sha256=attempt['effect_sha256'])\n"
     "        answers = [dict(a, effect_sha256=attempt['effect_sha256']) for a in answers]\n" + CLEAR),
    ("any relation but exact is a minimum", 'and effect["relation"] in ("exact", "minimum") ', ""),
    ("the amount is always exact", RELATION, "return paid == wanted"),
    ("the amount is always a minimum", RELATION, "return paid >= wanted"),
    ("some transfer to the store is enough", RELATION, "return True"),
    ("amounts are compared as text", AMOUNTS, "    paid, wanted = amount, effect['amount']\n"),
    ("amounts are compared as floating point numbers", AMOUNTS, "    paid, wanted = float(amount), float(effect['amount'])\n"),
    ("an amount of zero is an amount", 'AMOUNT = re.compile("[1-9][0-9]*")', 'AMOUNT = re.compile("[0-9]+")'),
    ("two transactions are added up", "    found = {worth(a, attempt) for a in answers}\n",
     "    parts = [a for a in answers if a['said'] == 'transfer']\n"
     "    if len(parts) > 1:\n        answers = answers + [dict(parts[0], transfer=dict(parts[0]['transfer'], amount=str(sum(int(a['transfer']['amount']) for a in parts))))]\n"
     "    found = {worth(a, attempt) for a in answers}\n"),
    ("the payer does not matter", MOVED, MOVED.replace("for k in PLACE", "for k in PLACE if k != 'payer'")),
    ("the address does not matter", MOVED, MOVED.replace("for k in PLACE", "for k in PLACE if k != 'destination'")),
    ("the token does not matter", MOVED, MOVED.replace("for k in PLACE", "for k in PLACE if k != 'asset'")),
    ("the network does not matter", MOVED, MOVED.replace("for k in PLACE", "for k in PLACE if k != 'network'")),
    ("the rail does not matter", MOVED, MOVED.replace("for k in PLACE", "for k in PLACE if k != 'rail'")),
    ("the first transfer decides", "    found = {worth(a, attempt) for a in answers}\n",
     "    first = next((i for i, a in enumerate(answers) if a['said'] == 'transfer'), None)\n"
     "    found = {worth(a, attempt) for i, a in enumerate(answers) if a['said'] != 'transfer' or i == first}\n"),
    ("evidence of any checkout counts", IDS, 'if answer.get("effect_sha256") != attempt["effect_sha256"]:'),
    ("evidence for any digest counts", IDS, 'if answer.get("checkout_id") != attempt["checkout_id"]:'),
    ("the note may name another checkout", ENTRY, 'if entry["key"] != attempt["key"]:'),
    ("the note may name another key", ENTRY, 'if entry["checkout_id"] != attempt["checkout_id"]:'),
    ("a refusal means that nothing was paid", "    state, because = judge(case)\n",
     "    state, because = judge(case)\n    if case['refusal'] is not None and state == 'unknown':\n        state, because = 'not_settled', 'nothing_can_come'\n"),
    ("a refusal for the same checkout is of this attempt", SAME, 'for k in ("checkout_id",))'),
    ("a refusal is joined without its digest", SAME, 'for k in ("checkout_id", "key"))'),
    ("nothing is absence", NOTHING, 'return "cannot_happen"'),
    ("nothing is absence once the time is over", NOTHING, 'return "cannot_happen" if over else "not_absence"'),
    ("nothing is absence at any level", NOTHING, 'return "cannot_happen" if over and whole else "not_absence"'),
    ("nothing is absence at the last height itself", 'answer["height"] > end', 'answer["height"] >= end'),
    ("nothing is absence on a rail without an end", "over = height(end) and answer", "over = not height(end) or answer"),
    ("one block after the attempt is early enough", 'start <= attempt["made_at_height"]', 'start <= attempt["made_at_height"] + 1'),
    ("the search has to start before the attempt", 'start <= attempt["made_at_height"]', 'start < attempt["made_at_height"]'),
    ("a transfer counts at any level", 'return "happened" if enough else "not_final"', 'return "happened"'),
    ("only a final answer counts", "enough = LEVELS.index(answer[\"level\"]) >= LEVELS.index(effect[\"finality\"])", 'enough = answer["level"] == "finalized"'),
    ("the level has to be the very one", "enough = LEVELS.index(answer[\"level\"]) >= LEVELS.index(effect[\"finality\"])", 'enough = answer["level"] == effect["finality"]'),
    ("it does not matter who answered", NAMED, 'if answer.get("level") not in LEVELS or not height(answer.get("height")):'),
    ("a missing height does no harm to a transfer", NAMED,
     'if not text(answer.get("source")) or answer.get("level") not in LEVELS or (answer["said"] == "nothing" and not height(answer.get("height"))):'),
    ("the payment wins over a server that says no", '    if {"happened", "cannot_happen"} <= found:\n', "    if False:\n"),
    ("the last answer counts", "    found = {worth(a, attempt) for a in answers}\n", "    found = {worth(a, attempt) for a in answers[-1:]}\n"),
    ("the first answer counts", "    found = {worth(a, attempt) for a in answers}\n", "    found = {worth(a, attempt) for a in answers[:1]}\n"),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(old, new):
    """reader.py's read with one place changed."""
    with open(os.path.join(HERE, "reader.py"), encoding="utf-8") as f:
        src = f.read()
    if src.count(old) != 1:
        raise ValueError("reader.py does not hold this once: " + old)
    space = {"__name__": "wrong"}
    exec(compile(src.replace(old, new), "wrong reader", "exec"), space)   # our own file, one place changed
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
    """A case with its answers mixed with another's, one to three values replaced or dropped, and often a digest made anew."""
    c, other = copy.deepcopy(rnd.choice(cases)), copy.deepcopy(rnd.choice(cases))
    pool = c["answers"] + other["answers"]
    c["answers"] = [copy.deepcopy(a) for a in rnd.sample(pool, rnd.randint(0, len(pool)))]
    if rnd.random() < 0.3:
        c["refusal"] = other["refusal"]
    junk = (None, 7, "", "x", "25000000", "25000001", "24999999", "025000000", "25000000\n", "\u0662", "1e7", "exact", "minimum", "processed",
            "confirmed", "finalized", "co-1", "co-2", "k-1", "k-2", "wallet-buyer", "caf\u00e9 \U0001f355", "\ud83c", "tab\t\"quote\"\\", other["attempt"]["effect_sha256"])
    heights = (None, 0, 4999, 5000, 5000.0, 5000.5, 5001, 5150, 5151, 5200, -1, True, "5200", 2 ** 53 - 1, 2 ** 53)
    spots = [(c["attempt"]["effect"], k) for k in c["attempt"]["effect"]] + [(c["entry"], k) for k in c["entry"]]
    spots += [(c["attempt"], k) for k in ("checkout_id", "key", "effect_sha256", "made_at_height", "last_valid_height")]
    for a in c["answers"]:
        spots += [(a, k) for k in a if k not in ("said", "transfer")] + [(a["transfer"], k) for k in a.get("transfer", {})]
    for _ in range(rnd.randint(0, 3)):
        where, k = rnd.choice(spots)
        if rnd.random() < 0.1 and (where is c["attempt"]["effect"] or "said" in where or "asset" in where):
            where.pop(k, None)
        elif "height" in k or k == "searched_from":
            where[k] = rnd.choice(heights)
        else:
            where[k] = rnd.choice(junk)
    if rnd.random() < 0.7:   # otherwise nearly every damaged effect would end at its digest
        old = c["attempt"]["effect_sha256"]
        try:
            new = build_corpus.sha(c["attempt"]["effect"])
        except UnicodeEncodeError:
            new = old
        for x in [c["attempt"], c["entry"]] + c["answers"] + ([c["refusal"]] if c["refusal"] else []):
            if x.get("effect_sha256") == old:
                x["effect_sha256"] = new
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 60 cases", len(C["cases"]) == len(want) == 60)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    said = {(w["state"], w["because"]) for w in want.values()}
    t("the cases use every reason the spec names (%d)" % len(said), len(said) == 11)
    moved = [dict(c["case"], order_now={"checkout_id": "x", "total": "1", "pay_to": "y"}) for c in C["cases"]]
    t("the order as it is today changes no answer", all(answer(reader.read, m) == c["want"] for m, c in zip(moved, C["cases"])))
    for what, old, new in WRONG:
        read = wrong(old, new)
        caught = [c["name"][:5] for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
    rnd = random.Random(20261231)
    batch = [{"name": "d%d" % i, "case": damaged([c["case"] for c in C["cases"]], rnd)} for i in range(12000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in batch}
    js = javascript(batch)
    apart = [n for n in py if py[n] != js.get(n)]
    kinds = {json.dumps(v, sort_keys=True) for v in py.values()}
    t("both readers give the same answers on 12000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)),
      not apart and len(kinds) == 33)
    for n in apart[:4]:
        print("     ", n, py[n], js.get(n), json.dumps(next(b["case"] for b in batch if b["name"] == n))[:1500])
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
