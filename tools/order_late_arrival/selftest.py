"""Self-test for order-late-arrival-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, each of the plausible wrong readers below is caught by at least one case, and model.py finds no order of events
in which the reader does damage or says less than it could know. Run from the repository root:

    python3 tools/order_late_arrival/selftest.py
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
import model  # noqa: E402
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-late-arrival-v0.json")
FAILS = 0
NONE = 'elif one_of(p.get("state"), ("none",)) and last is not None and is_time(p.get("as_of")) and p["as_of"] > last:'
STEP = 'step = "cancel" if case["can_cancel"] else "ask" if case["can_ask"] else "leave_open"'
# A plausible mistake, the line of reader.py it changes, and what model.py says about it: "damage" when some order of events ends
# in one of model.DAMAGE, "less" when the reader leaves the customer with an open question that could be settled, None when the
# model does not tell it from the right reader (it knows one key, one approval and one store).
WRONG = (
    ("no order now means no order", NONE, 'elif one_of(p.get("state"), ("none",)):', "damage"),
    ("a none from after the last attempt is final", NONE,
     'elif one_of(p.get("state"), ("none",)) and is_time(p.get("as_of")) and p["as_of"] > max(a["sent_at"] for a in case["attempts"]):', "damage"),
    ("the end of the request holds although the store never said so", "if ends and kept and None not in ends", "if ends and None not in ends", "damage"),
    ("a none at the last second is final", 'p["as_of"] > last:', 'p["as_of"] >= last:', "damage"),
    ("a request without an end is over with the others", "last = max(ends) if ends and kept and None not in ends else None",
     "last = max([e for e in ends if e], default=None) if kept else None", None),
    ("the first end counts, not the last", "last = max(ends)", "last = min(ends)", None),
    ("the end of a request that never left counts too", 'if a["transport"] != "not_sent":', "if True:", None),
    ("a store that is still working has no order", 'elif one_of(p.get("state"), ("none",))', 'elif one_of(p.get("state"), ("none", "running"))', "damage"),
    ("a receipt at the transport means that the store has the order", '    accepted, never = False, not ends\n',
     '    accepted, never = any(a["transport"] == "sent" for a in case["attempts"]), not ends\n', None),
    ("canceled is only a wish", '        elif p["type"] == "canceled":\n            never = True', '        elif p["type"] == "canceled":\n            pass', "less"),
    ("canceled outweighs a receipt", 'outcome = "accepted" if accepted else "never" if never else "open"',
     'outcome = "never" if never else "accepted" if accepted else "open"', None),
    ("an answer about any key will do", 'not text(p.get("order_key"), order["order_key"])', "False", None),
    ("a receipt for any items will do", 'accepted = accepted or text(p.get("items_digest"), order["items_digest"])', "accepted = True", None),
    ("any signature will do", "key.verify(bytes", "max(bytes", None),
    ("while the order is wanted, a new key is as good as the old one", 'step = "same_key_only"', 'step = "new_order"', "damage"),
    ("after a withdrawal the same request is a way to ask", STEP, 'step = "cancel" if case["can_cancel"] else "ask" if case["can_ask"] else "same_key_only"', "damage"),
    ("asking is as good as canceling", STEP, 'step = "ask" if case["can_ask"] else "cancel" if case["can_cancel"] else "leave_open"', "less"),
    ("what cannot be settled was not bought", STEP, 'step = "cancel" if case["can_cancel"] else "ask" if case["can_ask"] else "tell_not_bought"', "damage"),
    ("the agent cancels without having been asked to", 'elif case["approval"] == "stands":\n        step = "same_key_only"',
     'elif case["approval"] == "stands" and not case["can_cancel"]:\n        step = "same_key_only"', None),
    ("the customer need not know when a none will be final", '"final_after": last if outcome == "open" else None', '"final_after": None', None),
    ("a cancel for an unknown key has nothing to cancel", 'outcome, step = "never", "close_key"', 'outcome, step = "never", "say_canceled"', "damage"),
    ("the store says canceled while it is still working", 'step = "say_" + state', 'step = "say_canceled" if state == "running" else "say_" + state', "damage"),
    ("the store cancels what it has already accepted", 'step = "say_" + state', 'step = "say_canceled"', "damage"),
    ("the store takes a request whose key it has canceled", '        elif state == "canceled" or not text(held[0].get("items_digest"), m["items_digest"]):\n            step = "refuse"',
     '        elif state == "canceled":\n            step = "take"\n        elif not text(held[0].get("items_digest"), m["items_digest"]):\n            step = "refuse"', "damage"),
    ("the store takes a request after its end", '"refuse" if late else "take"', '"take"', "damage"),
    ("the last second of a request is already too late", 'm["decided_at"] > m["valid_until"]', 'm["decided_at"] >= m["valid_until"]', "less"),
    ("the store keeps to an end it never promised to keep", 'late = kept and m["valid_until"]', 'late = m["valid_until"]', "less"),
    ("the store looks at the clock before the key", "    if held:\n        state =",
     '    if m["kind"] == "order" and kept and m["valid_until"] is not None and m["decided_at"] > m["valid_until"]:\n'
     '        return {"outcome": "open", "final_after": None, "next": "refuse"}\n    if held:\n        state =', None),
    ("the store does not compare the items", 'elif state == "canceled" or not text(held[0].get("items_digest"), m["items_digest"]):', 'elif state == "canceled":', None),
    ("any key in the record will do", 'if text(r.get("order_key"), m["order_key"])', "if True", None),
)
DOOR = "the store compares the end of a request with its clock when the request comes in, not when it takes the order"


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


def found(read, **kw):
    """What model.py finds for a reader over all eight kinds of store: the shortest story of damage, and the word for it."""
    runs = [model.judge(read, *st, **kw) for st in model.STORES]
    told = [r["story"] for r in runs if r["story"]]
    if told:
        return min(told, key=len), "damage"
    right = [model.judge(reader.read, *st) for st in model.STORES]
    return None, "less" if any(r["late"] > g["late"] or bool(r["stuck"]) > bool(g["stuck"]) for r, g in zip(runs, right)) else None


def stories():
    for what, old, new, says in WRONG:
        if says == "damage":
            yield what, found(wrong(old, new))[0]
    yield DOOR, found(reader.read, ends_at_the_door=True)[0]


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
    b = build_corpus
    junk = (None, True, False, 0, 1, "", "x", "stands", "withdrawn", "none", "accepted", "running", "canceled", "sent", "timeout", "not_sent",
            "order", "cancel", b.KEY, b.KEY2, b.ITEMS, b.ITEMS2, b.SENT, b.EARLY, b.UNTIL, b.LATE, b.UNTIL2, b.LATER,
            "2026-02-30T00:00:00Z", "2026-12-28T24:00:00Z", "2026-12-28T10:15:01Z\n", "2026-12-28", "0999-12-28T10:15:01Z")
    for _ in range(rnd.randint(1, 3)):
        items = c.get("answers", [])
        spots = [(c, "until_is_kept")] + [(x["payload"], k) for x in items for k in list(x["payload"])] * 3
        if c["role"] == "agent":
            spots += [(c, k) for k in ("approval", "can_ask", "can_cancel")] + [(c["order"], k) for k in c["order"]]
            spots += [(a, k) for a in c["attempts"] for k in ("transport", "valid_until")] * 2
        else:
            spots += [(c["message"], k) for k in c["message"]] * 2 + [(r, k) for r in c["record"] for k in r]
        where, k = rnd.choice(spots)
        if any(where is x["payload"] for x in items) and rnd.random() < 0.1:
            where.pop(k, None)
        else:
            where[k] = rnd.choice(junk)
        other = rnd.choice([x for x in cases if x["role"] == c["role"]])
        if rnd.random() < 0.4:
            part = rnd.choice(("answers", "attempts")) if c["role"] == "agent" else "record"
            c[part] = c[part] + copy.deepcopy(other[part])
        for x in c.get("answers", []):
            if rnd.random() < 0.9 and isinstance(x["payload"].get("type"), str):
                x["sig_hex"] = b.signed(x["payload"])["sig_hex"]
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 41 cases", len(C["cases"]) == len(want) == 41)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    for what, old, new, says in WRONG:
        read = wrong(old, new)
        caught = [c["name"][:5] for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
        got = found(read)[1]
        t("  and the model says: %s" % {"damage": "damage", "less": "less than it could know", None: "no difference"}[got], got == says)
    story = found(reader.read, ends_at_the_door=True)[0]
    t("a store that looks at the end only at its door does damage in the model (%s steps)" % (story and len(story) - 1), bool(story))
    story = found(wrong(*WRONG[0][1:3]))[0]
    t("the shortest story for 'no order now means no order' has seven steps, as SPEC.md says", bool(story) and len(story) - 1 == 7)
    seen = 0
    for st in model.STORES:
        keeps, read, cancel = st
        r = model.judge(reader.read, *st)
        seen += r["situations"]
        can = cancel or (keeps and read)
        t("model, store that offers %s: no damage, never says too much or too little, %s" % (
            " ".join(model.name(*st).split()).replace("- ", "").strip(" -") or "nothing", "every open question can still end" if can else "and no reader could ever say no"),
          r["story"] is None and r["loose"] == r["late"] == 0 and bool(r["sure_no"]) == can and bool(r["stuck"]) != can)
    t("the model saw %d situations" % seen, seen > 11000)
    rnd = random.Random(20261228)
    batch = [{"name": "d%d" % i, "case": damaged([c["case"] for c in C["cases"]], rnd)} for i in range(4000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in batch}
    js = javascript(batch)
    apart = [n for n in py if py[n] != js.get(n)]
    kinds = {json.dumps(v, sort_keys=True) for v in py.values()}
    t("both readers give the same answers on 4000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)),
      not apart and len(kinds) >= 20)
    for n in apart[:4]:
        print("     ", n, py[n], js.get(n), json.dumps(next(b["case"] for b in batch if b["name"] == n))[:1500])
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    r = subprocess.run([sys.executable, os.path.join(HERE, "compare_nfai_handoff.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the comparison with NFAI Engineering's 14 cases is as compare_nfai_handoff.md says", r.returncode == 0)
    r = subprocess.run([sys.executable, os.path.join(HERE, "ucp_cancel_reply.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the lost reply to a cancel (UCP) is as ucp_cancel_reply.md says", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
