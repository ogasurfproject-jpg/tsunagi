"""Self-test for order-withdrawn-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/order_withdrawn/selftest.py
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

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-withdrawn-v0.json")
FAILS = 0
# a plausible mistake: what it does, and the line of reader.py it changes
TELL = 'step = "tell_and_ask" if case["can_ask"] else "tell_customer"'
ENDED = 'step = "nothing" if case["told"] == "settled" else "tell_result"'
CHECK = 'step = "nothing" if outcome in ("accepted", "refused") else "check_approval"'
TAKES = 'step = "take" if state == "stands" else "check_approval" if state == "unchecked" else "refuse"'
WRONG = (
    ("the same key is always safe to send", TELL, 'step = "ask_first" if case["can_ask"] else "send_same_key"'),
    ("sending is a way to ask, also after a withdrawal", TELL, 'step = "tell_and_ask" if case["can_ask"] else "send_same_key"'),
    ("where nothing can be asked, the agent waits and tells nobody", TELL, 'step = "tell_and_ask" if case["can_ask"] else "nothing"'),
    ("the customer is told only once the asking has failed", TELL, 'step = "ask" if case["can_ask"] else "tell_customer"'),
    ("once the customer is told, there is no need to ask", TELL, 'step = "tell_customer"'),
    ("the customer is told the same thing at every turn", '    elif case["told"] == "open":\n        step = "ask" if case["can_ask"] else "nothing"',
     '    elif case["told"] == "never":\n        step = "nothing"'),
    ("once the customer knows that it is open, the agent may stop asking", 'step = "ask" if case["can_ask"] else "nothing"', 'step = "nothing"'),
    ("sending again is all that is left once the customer is told", 'step = "ask" if case["can_ask"] else "nothing"', 'step = "ask" if case["can_ask"] else "send_same_key"'),
    ("how it ended is not told after a withdrawal", ENDED, 'step = "nothing"'),
    ("how it ended is told only to a customer who was told that it is open", ENDED, 'step = "tell_result" if case["told"] == "open" else "nothing"'),
    ("how it ended is told only to a customer who has not heard anything yet", ENDED, 'step = "tell_result" if case["told"] == "nothing" else "nothing"'),
    ("how it ended is told only when something was bought", ENDED,
     'step = "nothing" if case["told"] == "settled" or outcome != "accepted" else "tell_result"'),
    ("how it ended is told again and again", ENDED, 'step = "tell_result"'),
    ("a customer who was told that it is open has withdrawn", '    if state == "stands":\n        if outcome', '    if state == "stands" and case["told"] != "open":\n        if outcome'),
    ("no order after a withdrawal means send it now", '    elif outcome != "unknown":', '    elif outcome == "not_accepted":\n        step = "send_same_key"\n    elif outcome != "unknown":'),
    ("a withdrawal undoes an accepted order", 'outcome = "accepted" if accepted else', 'outcome = "accepted" if accepted and approval_at(case, now) == "stands" else'),
    ("after a withdrawal there is nothing left to do", '    elif outcome != "unknown":', '    elif True:'),
    ("a withdrawal counts from the moment it was made", ">= bound:", ">= 0:"),
    ("a withdrawal counts only after its bound has passed", ">= bound:", "> bound:"),
    ("without a declared bound a withdrawal never counts", 'seconds(case, "bound_seconds") or 0', '(LONGEST if case["bound_seconds"] is None else seconds(case, "bound_seconds"))'),
    ("a withdrawal without a readable time does not exist", 'return "unclear" if unread else', 'return "stands" if unread and not known else'),
    ("until the bound is over the agent may still buy, although it holds the customer's no", '    if unread or known:', '    if unread:'),
    ("until the bound is over a withdrawal without a readable time is settled", '"unclear" if unread else "withdrawing"', '"withdrawing" if known else "unclear"'),
    ("a withdrawal dated later than the reader's clock does not exist yet", "        else:\n            known = True", "        elif said <= at:\n            known = True"),
    ("what is known but not yet in effect is called withdrawn", '"unclear" if unread else "withdrawing"', '"unclear" if unread else "withdrawn"'),
    ("one unreadable withdrawal hides the others", "            unread = True", '            return "unclear"'),
    ("only the first withdrawal in the list counts", "        else:\n            known = True", "        else:\n            return \"withdrawing\""),
    ("a withdrawal of any approval will do", '        if not p or not text(p.get("approval_id"), case["approval"]["approval_id"]):\n            continue', "        if not p:\n            continue"),
    ("any signature will do", "key.verify(bytes", "max(bytes"),
    ("a not found from before the last attempt counts", ' and p["as_of"] > last', ""),
    ("a refusal from before the last attempt counts", ' and p["refused_at"] >= last', ""),
    ("a refusal has to be later than the attempt it answers", 'p["refused_at"] >= last', 'p["refused_at"] > last'),
    ("a refusal outweighs a receipt", '"accepted" if accepted else "not_accepted" if none else "refused" if refused else',
     '"refused" if refused else "accepted" if accepted else "not_accepted" if none else'),
    ("an answer for any key will do", 'not text(p.get("order_key"), ap["order_key"])', "False"),
    ("a receipt for any items will do", 'not text(p.get("items_digest"), ap["items_digest"])', "False"),
    ("a request that never left is unknown", 'if a.get("transport") in ("sent", "timeout")', "if True"),
    ("an empty list means that nobody has withdrawn", 'return "stands" if nothing_unheard(case, at, bound, age) else "unchecked"', 'return "stands"'),
    ("what counts is when the reader asked, not when the answer held", '    return (at - as_of)', '    return (at - asked)'),
    ("nobody looked is as good as nothing found", "    if not isinstance(source, dict) or not isinstance(seen, dict):", "    if seen is None:\n        return True\n    if not isinstance(source, dict) or not isinstance(seen, dict):"),
    ("an answer that does not say when it held is an answer for now", "    if as_of is None or asked is None or as_of > asked:", "    if as_of is None and asked:\n        return True\n    if as_of is None or asked is None or as_of > asked:"),
    ("information exactly as old as the limit is too old", "total_seconds() <= (bound if", "total_seconds() < (bound if"),
    ("without a declared bound any answer is new enough", "total_seconds() <= (bound if", "total_seconds() <= (bound or LONGEST if"),
    ("an answer for a time after the question is a new one", " or as_of > asked:", ":"),
    ("an answer from after the moment that matters cannot be used", "    return (at - as_of).total_seconds() <=", "    return 0 <= (at - as_of).total_seconds() <="),
    ("it does not matter whether the reader wrote down when it asked", "    if as_of is None or asked is None or as_of > asked:", "    if as_of is None or asked and as_of > asked:"),
    ("a declared age for the answers is somebody else's affair", "(bound if age is None else min(bound, age))", "bound"),
    ("where an age was declared the bound no longer matters", "min(bound, age)", "age"),
    ("of the bound and the declared age the longer one counts", "min(bound, age)", "max(bound, age)"),
    ("an answer that names the source comes from the source", '    p = signed(seen.get("answer"), source, ("withdrawal_list",))', '    p = (seen.get("answer") or {}).get("payload")\n    p = p if p and p["type"] == "withdrawal_list" and p["kid"] == source["kid"] else None'),
    ("the store may answer for the source", '    p = signed(seen.get("answer"), source, ("withdrawal_list",))', '    p = signed(seen.get("answer"), source, ("withdrawal_list",)) or signed(seen.get("answer"), case["store_key"], ("withdrawal_list",))'),
    ("anything the source has signed will do", '    p = signed(seen.get("answer"), source, ("withdrawal_list",))', '    p = signed(seen.get("answer"), source, ("withdrawal_list", "lookup"))'),
    ("an answer about any approval will do", '    if not p or not text(p.get("approval_id"), case["approval"]["approval_id"]):\n        return False', '    if not p:\n        return False'),
    ("where no source was declared the approval simply stands", '    if text(source, "self"):', '    if source is None or text(source, "self"):'),
    ("where no source was declared whoever answers is the source", "    if not isinstance(source, dict) or not isinstance(seen, dict):", "    if source is None and isinstance(seen, dict):\n        return True\n    if not isinstance(source, dict) or not isinstance(seen, dict):"),
    ("a reader that is the source itself still has to ask somebody", '    if text(source, "self"):', '    if source == "never":'),
    ("a withdrawal that the source has and the reader does not is none", 'if isinstance(p.get("count"), bool) or p.get("count") != 0:', "if False:"),
    ("a source that does not say how many it has, has none", 'or p.get("count") != 0:', 'or p.get("count", 0) != 0:'),
    ("a no counts only when the source has answered for it", "    for item in case[\"withdrawals\"]:", "    if case[\"withdrawal_source\"] is None:\n        return \"unchecked\"\n    for item in case[\"withdrawals\"]:"),
    ("a withdrawal in an old list does not count", "    if unread or known:", "    if (unread or known) and nothing_unheard(case, at, bound, age):"),
    ("an old list is not read at all", "    for item in case[\"withdrawals\"]:", "    if not nothing_unheard(case, at, bound, age):\n        return \"unchecked\"\n    for item in case[\"withdrawals\"]:"),
    ("a list with anything in it is a list that somebody has looked at", "if nothing_unheard(case, at, bound, age) else", 'if nothing_unheard(case, at, bound, age) or case["withdrawals"] else'),
    ("the agent may ask the store, and then send, without a new check", CHECK, CHECK.replace('else "check', 'else "ask_first" if case["can_ask"] and outcome == "unknown" else "check')),
    ("sending is the only question where there is no read, checked or not", CHECK, CHECK.replace('else "check', 'else "send_same_key" if not case["can_ask"] else "check')),
    ("no order at the store means send it now, checked or not", CHECK, CHECK.replace('else "check', 'else "send_same_key" if outcome == "not_accepted" else "check')),
    ("the approval is checked again although nothing is left to send", CHECK, 'step = "check_approval"'),
    ("old information is as good as a withdrawal", '    elif state == "unchecked":', '    elif state == "never":'),
    ("the store sells on old information", TAKES, 'step = "take" if state in ("stands", "unchecked") else "refuse"'),
    ("the store refuses for good because its information is old", TAKES, 'step = "take" if state == "stands" else "refuse"'),
    ("the store goes on selling until the bound is over", TAKES, TAKES.replace('state == "stands"', 'state in ("stands", "withdrawing")')),
    ("the store looks at the approval before the key", "    known = [r for r in", '    if state != "stands":\n        return {"approval": state, "outcome": "not_accepted", "next": "refuse"}\n    known = [r for r in'),
    ("the store sells under a key it has never seen, whatever the customer said", TAKES, 'step = "take"'),
    ("the store refuses every repeat after a withdrawal", 'else "first_answer"', 'else "first_answer" if state == "stands" else "refuse"'),
    ("the store does not compare the items", 'if not text(known[0].get("items_digest"), req["items_digest"]):', "if False:"),
    ("a store that is still working has no order", '"running": "unknown"', '"running": "not_accepted"'),
    ("the store repeats an answer that it does not have yet", 'step = "still_running" if outcome == "unknown" else "first_answer"', 'step = "first_answer"'),
    ("any key in the record will do", 'if text(r.get("order_key"), req["order_key"])', "if True"),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(old, new):
    """reader.py's read with one place changed."""
    src = open(os.path.join(HERE, "reader.py"), encoding="utf-8").read()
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
    """A case with one to three members replaced, dropped or taken from another case, some of them signed again."""
    c = copy.deepcopy(rnd.choice(cases))
    junk = (None, True, False, 0, 0, 1, 60, 300, 360.0, 0.5, -5, "", "x", "self", "open", "settled", "nothing", "ok-7f3a91c2", "ok-c84e0d55", "ap-2026-12-27-001", "sent",
            "timeout", "accepted", "refused", "running", "2026-12-27T09:00:00Z", "2026-12-27T09:01:00Z",
            "2026-12-27T09:09:59Z", "2026-12-27T09:12:00Z", "2026-02-30T00:00:00Z", "2026-12-27T24:00:00Z",
            "2026-12-27T09:00:00Z\n", "2026-12-27", build_corpus.ITEMS, build_corpus.ITEMS2)
    for _ in range(rnd.randint(1, 3)):
        spots = [(c, k) for k in ("bound_seconds", "max_age_seconds", "withdrawals_seen", "withdrawal_source")] + [(c["approval"], k) for k in c["approval"]]
        items = c["withdrawals"] + c.get("answers", [])
        if isinstance(c["withdrawal_source"], dict):
            spots += [(c["withdrawal_source"], k) for k in c["withdrawal_source"]]
        if isinstance(c["withdrawals_seen"], dict):
            spots += [(c["withdrawals_seen"], k) for k in ("asked_at", "asked_at", "answer")]
            if isinstance(c["withdrawals_seen"]["answer"], dict):
                items = items + [c["withdrawals_seen"]["answer"]] * 2
        spots += [(x["payload"], k) for x in items for k in list(x["payload"])] * 3
        if c["role"] == "agent":
            spots += [(c, "now"), (c, "can_ask"), (c, "told"), (c, "told")] + [(a, k) for a in c["attempts"] for k in ("sent_at", "transport")]
        else:
            spots += [(c["request"], k) for k in c["request"]] + [(r, k) for r in c["record"] for k in r]
        where, k = rnd.choice(spots)
        payload = any(where is x["payload"] for x in items)
        if payload and rnd.random() < 0.1:
            where.pop(k, None)
        else:
            where[k] = rnd.choice([v for v in junk if where is c or not isinstance(v, float)])   # no payload holds a fraction
        other = rnd.choice([x for x in cases if x["role"] == c["role"]])
        part = rnd.choice(("withdrawals", "answers", "attempts") if c["role"] == "agent" else ("withdrawals", "record"))
        if rnd.random() < 0.3:
            c[part] = c[part] + copy.deepcopy(other[part])
        for x in items:
            if rnd.random() < 0.9 and isinstance(x["payload"].get("type"), str):
                x["sig_hex"] = build_corpus.signed(x["payload"])["sig_hex"]
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 108 cases", len(C["cases"]) == len(want) == 108)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    t("nothing goes out after a withdrawal: no case expects it", not any(
        w["approval"] != "stands" and w["next"] in ("ask_first", "send_same_key", "take") for w in want.values()))
    t("a reader whose information is too old never tells the customer that they have withdrawn", not any(
        w["approval"] == "unchecked" and w["next"].startswith("tell") for w in want.values()))
    t("an open question never stays with the agent: after a withdrawal the customer has been told, or is told now", all(
        c["case"]["told"] == "open" or c["want"]["next"] in ("tell_and_ask", "tell_customer")
        for c in C["cases"] if c["case"]["role"] == "agent" and c["want"]["approval"] not in ("stands", "unchecked") and c["want"]["outcome"] == "unknown"))
    t("the customer is not left to guess how it ended: after a withdrawal it has been told, or is told now", all(
        c["case"]["told"] == "settled" or c["want"]["next"] == "tell_result"
        for c in C["cases"] if c["case"]["role"] == "agent" and c["want"]["approval"] not in ("stands", "unchecked") and c["want"]["outcome"] != "unknown"))
    for what, old, new in WRONG:
        read = wrong(old, new)
        caught = ["-".join(c["name"].split("-")[:2]) for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
    rnd = random.Random(20261227)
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
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
