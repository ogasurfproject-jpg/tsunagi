"""Self-test for order-second-answer-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, every rule is needed by at least one case, each of the plausible wrong readers below is caught, and no
answer that a reader does not know ever lets the agent send. No network. Run from the repository root:

    python3 tools/order_second_answer/selftest.py
"""
import contextlib
import copy
import io
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_corpus  # noqa: E402
import build_rules  # noqa: E402
import check_sources  # noqa: E402
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-second-answer-v0.json")
FAILS = 0


def everywhere(status, means, nxt):
    """One meaning for one status, whatever the protocol: what an agent does that has learned one of them."""
    def read(where, ans, known=None):
        a = reader.read(where, ans, known=known)
        if isinstance(ans, dict) and ans.get("status") == status:
            a = {"means": means, "next": nxt, "may_send": reader.RULES["may_send"][nxt]}
        return a
    return read


def when_unknown(nxt):
    def read(where, ans, known=None):
        a = reader.read(where, ans, known=known)
        return a if a["rule"] else {"means": "unclear", "may_send": reader.RULES["may_send"][nxt]}
    return read


def lost(nxt):
    return lambda where, ans, known=None: ({"means": "no_answer", "may_send": reader.RULES["may_send"][nxt]} if ans is None
                                           else reader.read(where, ans, known=known))


def sure(which):
    """What the agent says it knows is replaced: a reader that does not ask, or that asks for less."""
    return lambda where, ans, known=None: reader.read(where, ans, known=which(known or []))


def eager(where, ans, known=None):
    a = reader.read(where, ans, known=known)
    return dict(a, may_send="same_key") if known and len(known) == len(reader.RULES["needs"]) else a


WRONG = (
    ("a 409 always means that the first request is still running", everywhere(409, "still_running", "wait_then_send_same")),
    ("a 409 always means that the key was used for something else", everywhere(409, "key_used_elsewhere", "stop")),
    ("a 409 always means that the attempt failed", everywhere(409, "attempt_failed", "start_over")),
    ("a 402 is always a bill to pay", everywhere(402, "not_taken", "start_over")),
    ("a 403 means that nothing was paid", everywhere(403, "not_taken", "start_over")),
    ("a 5xx is always safe to repeat", lambda w, a, known=None: {"means": "not_taken", "may_send": "same_key"}
        if isinstance(a, dict) and isinstance(a.get("status"), int) and a["status"] >= 500 else reader.read(w, a, known=known)),
    ("no answer means no order, so start over", lost("start_over")),
    ("no answer means send again, everywhere", lost("send_same")),
    ("no answer means ask, everywhere", lost("ask_first")),
    ("what no rule covers may be sent again", when_unknown("send_same")),
    ("what no rule covers is a failure, so start over", when_unknown("start_over")),
    ("the same key is always remembered and the payment always valid", sure(lambda k: list(reader.RULES["needs"]))),
    ("the same key is always remembered", sure(lambda k: k + ["remembered"])),
    ("the payment inside is always valid", sure(lambda k: k + ["still_valid"])),
    ("the store always takes the key", sure(lambda k: k + ["takes_key"])),
    ("asking is not needed", sure(lambda k: k + ["asked"])),
    ("knowing one of them is enough", sure(lambda k: list(reader.RULES["needs"]) if k else k)),
    ("what the agent knows is not read", sure(lambda k: [])),
    ("an agent that knows all of it may always send again", eager),
    ("a 2xx is always the end", lambda w, a, known=None: {"means": "answered", "may_send": "no"}
        if isinstance(a, dict) and isinstance(a.get("status"), int) and a["status"] // 100 == 2 and reader.read(w, a)["means"] in ("still_running", "unclear")
        else reader.read(w, a, known=known)),
)
# one line of reader.py changed
LINES = (
    ("the code is not looked at", 'if "code" in when and code_of(where, body) not in when["code"]:', "if False:"),
    ("the status is not looked at", 'if "status" in when:', "if False:"),
    ("the header's value is not looked at", ' or got[0].strip(" \\t").lower() != value', ""),
    ("header names have a case", "if k.lower() == name", "if k == name"),
    ("over MCP the code is read beside the error", 'body = error.get("data") if isinstance(error, dict) else None', "pass"),
    ("the checkout's status is not looked at", 'if "state" in when and state_of(where, body) not in when["state"]:', "if False:"),
    ("over MCP the checkout is not looked for in structuredContent", 'body = body["structuredContent"]', "pass"),
    ("a receipt is not looked for", 'if "without" in when and', "if False and"),
    ("the problem type is not looked at", 'if "problem" in when:', "if False:"),
    ("a pending payment needs no transaction", 'if "filled" in when and', "if False and"),
    ("the body is not looked at", 'if "body" in when and', "if False and"),
    ("a receipt's word is not looked at", 'if "body_any" in when and', "if False and"),
    ("a result is not looked for", 'if "has" in when and', "if False and"),
    ("a rule counts in every place", 'if where in r["where"] and fits', "if fits"),
    ("the last rule that fits wins", 'for r in rules["rules"]:', 'for r in reversed(rules["rules"]):'),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong_line(old, new):
    src = open(os.path.join(HERE, "reader.py"), encoding="utf-8").read()
    if src.count(old) != 1:
        raise ValueError("reader.py does not hold this line once: " + old)
    space = {"__name__": "wrong", "__file__": os.path.join(HERE, "reader.py")}
    exec(compile(src.replace(old, new), "wrong reader", "exec"), space)   # our own file, one line changed
    return space["read"]


def answer(read, case):
    try:
        a = read(case["where"], copy.deepcopy(case["answer"]), known=copy.deepcopy(case.get("known")))
        return {"means": a["means"], "may_send": a["may_send"]}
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


JUNK = (None, True, False, 0, 1, 200, 201, 409, 409.0, 409.5, 400, 401, 402, 403, 404, 410, 422, 500, 503, 599, 99, -409, "409", "", " ", "x", [], {}, [409],
        "idempotency_in_flight", "idempotency_conflict", "idempotency_key_required", "settlement_pending", "duplicate_settlement", "success", "Success",
        "error", "Error", "true", " TRUE\t", "completed", "complete_in_progress", "in_progress", 202, 202.0, {"status": "complete_in_progress"},
        {"structuredContent": {"status": "complete_in_progress"}}, {"code": "idempotency_in_flight"}, {"data": {"code": "idempotency_conflict"}},
        "https://paymentauth.org/problems/invalid-challenge", "invalid-challenge", "https://paymentauth.org/problems/bad-request")
NAMES = ("code", "error", "data", "result", "status", "success", "errorReason", "transaction", "network", "type", "idempotent-replayed",
         "structuredContent", "payment-receipt", "Payment-Receipt", "Idempotent-Replayed", "IDEMPOTENT-REPLAYED", "__proto__", "constructor", "toString")


def damaged(cases, rnd):
    """A case moved to another place, or with one to three members replaced, dropped or added, at any depth."""
    c = copy.deepcopy(rnd.choice(cases))
    if rnd.random() < 0.5:
        c["where"] = rnd.choice(list(reader.RULES["where"]) + (["", "acp", None, 3, "toString"] if rnd.random() < 0.1 else []))
    if rnd.random() < 0.4:
        c["known"] = rnd.choice(([], ["remembered"], ["still_valid"], ["still_valid", "remembered"], ["asked", "remembered"],
                                 ["takes_key", "remembered", "still_valid"], ["remembered", "x", None], "remembered",
                                 {"remembered": True}, None, 1, [["remembered"], "still_valid"]))
    for _ in range(rnd.randint(0, 3)):
        spots = [(c, "answer")] if rnd.random() < 0.08 else []

        def walk(o):
            if isinstance(o, dict):
                for k in list(o):
                    spots.append((o, k))
                    walk(o[k])
                spots.append((o, rnd.choice(NAMES)))
        walk(c["answer"])
        if not spots:
            continue
        o, k = rnd.choice(spots)
        if rnd.random() < 0.15 and o is not c:
            o.pop(k, None)
        else:
            o[k] = copy.deepcopy(rnd.choice(JUNK))
    return c


def drift(change):
    """check_sources.py on made-up files, in which every cited block of rules.json stands at its lines."""
    rules = reader.RULES
    files = {}
    for s in rules["sources"].values():
        lines = files.setdefault((s["repo"], s["path"]), ["line %d" % (i + 1) for i in range(5000)])
        a, b = s["lines"]
        lines[a - 1] = s["first"] if a != b else s["first"] + " " + s["last"]
        if a != b:
            lines[b - 1] = s["last"]

    def get(repo, rev, path):
        lines = list(files[repo, path])
        return change(path, lines) if rev == "HEAD" else lines
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = check_sources.main(["--head"], get)
    return code, out.getvalue()


def boom(path, lines):
    raise OSError("no network")


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    cases, R = C["cases"], reader.RULES
    want = {c["name"]: c["want"] for c in cases}
    batch = [{"name": c["name"], "case": c["case"]} for c in cases]
    n = len(build_corpus.CASES)
    t("the corpus holds %d cases" % n, len(cases) == len(want) == n)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    t("a wait that ends when the store forgets the key says so in the rule",
      {r["id"] for r in R["rules"] if r.get("wait_within")} == set(build_rules.WAIT_WITHIN)
      and all(R["may_send"][r["next"]] == "after_wait" and set(r["where"]) <= set(R["keeps"]) for r in R["rules"] if r.get("wait_within")))
    made = [(r[0], list(r[1]), json.loads(json.dumps(r[2])), r[3], r[4], r[6]) for r in build_rules.RULES]
    then = {k: {"needs": v[0], "next": v[1], "next_from": "text" if v[2] else "reading"} for k, v in build_rules.IF_KNOWN.items()}
    t("rules.json holds the rules of build_rules.py", made == [(r["id"], r["where"], r["when"], r["means"], r["next"], r["sources"]) for r in R["rules"]]
      and then == {r["id"]: r["if_known"] for r in R["rules"] if "if_known" in r} and R["needs"] == build_rules.NEEDS)
    t("rules.json says for every place with a key how long the store keeps it, or that no text says so",
      {w: (k["at_least_hours"], k.get("while"), k["sources"]) for w, k in R["keeps"].items()} == build_rules.KEEPS
      and {w for r in R["rules"] if R["may_send"][r["next"]] in ("same_key", "after_wait") or "if_known" in r for w in r["where"]} <= set(R["keeps"]))
    t("a rule that waits for something the answer does not show lets nothing go out before that, whoever reads only `next`",
      all(R["may_send"][r["next"]] == "no" for r in R["rules"] if "if_known" in r))
    t("nothing came back: every place has a rule for it, and none lets anything go out by itself",
      all((lambda a: a["means"] == "no_answer" and a["may_send"] == "no" and a["rule"])(reader.read(w, None)) for w in R["where"]))
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in cases))
    t("javascript reader: every case", javascript(batch) == want)

    idle = []
    for r in R["rules"]:
        rest = dict(R, rules=[x for x in R["rules"] if x is not r])
        reached = [c for c in cases if reader.read(c["case"]["where"], c["case"]["answer"])["rule"] == r["id"]]
        caught = [c for c in reached if answer(lambda w, a, known=None: reader.read(w, a, rest, known), c["case"]) != c["want"]]
        if not reached or not caught and r["means"] != "unclear":
            idle.append(r["id"])
    t("each of the %d rules is reached by a case, and leaving it out changes that answer unless the rule itself says unclear%s"
      % (len(R["rules"]), ": " + ", ".join(idle) if idle else ""), not idle)
    for what, read in WRONG + tuple((w, wrong_line(old, new)) for w, old, new in LINES):
        caught = ["-".join(c["name"].split("-")[:2]) for c in cases if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught[:6]) + (" and %d more" % (len(caught) - 6) if len(caught) > 6 else "")
                                                  or "by no case"), bool(caught))

    rnd = random.Random(20261226)
    many = [{"name": "d%d" % i, "case": damaged([c["case"] for c in cases], rnd)} for i in range(12000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in many}
    js = javascript(many)
    apart = [k for k in py if py[k] != js.get(k)]
    kinds = {json.dumps(v, sort_keys=True) for v in py.values()}
    t("both readers give the same answers on 12000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)), not apart and len(kinds) >= 14)
    for k in apart[:3]:
        print("     ", k, py[k], js.get(k), json.dumps(next(b["case"] for b in many if b["name"] == k))[:300])

    t("what no rule covers never lets the agent send", all(R["may_send"][a["next"]] == "no" for a in [R["otherwise"], *R["otherwise_at"].values()]))
    t("only a refusal that says the earlier attempt is over allows a new one",
      {r["means"] for r in R["rules"] if R["may_send"][r["next"]] == "new"} == {"rejected", "attempt_failed"})
    t("every word in the rules is explained, and every word that is explained is used",
      {r["means"] for r in R["rules"]} | {R["otherwise"]["means"]} == set(R["means"]) and set(R["may_send"]) == set(R["next"])
      and {r["next"] for r in R["rules"]} | {R["otherwise"]["next"]} == set(R["next"]))

    same, moved = drift(lambda p, x: x), drift(lambda p, x: ["new"] * 7 + x)
    code, out = drift(lambda p, x: [s.replace("idempotency_in_flight", "in_flight") for s in x])
    t("check_sources: nothing changed", same[0] == 0 and "CHANGED" not in same[1] and "moved" not in same[1])
    t("check_sources: seven new lines on top are a move and no more", moved[0] == 0 and moved[1].count("moved ") == len(R["sources"]))
    t("check_sources: a renamed code is a change, and it names the rules to read again", code == 1 and "CHANGED acp-errors" in out and "acp-running" in out)
    t("check_sources: a file that is gone is said to be gone", drift(lambda p, x: None if "signatures" in p else x)[1].count("GONE") == 2)
    with contextlib.redirect_stderr(io.StringIO()):
        t("check_sources: a file that cannot be read is not called unchanged", drift(boom)[0] == 3 and check_sources.MARK["same"] not in drift(boom)[1])
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
