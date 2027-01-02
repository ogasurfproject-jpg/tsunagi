"""Offline checks of lostack_corpus.py, the board's referee for the order corpora: python3 -I tools/tsunagi/lostack_corpus_test.py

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
    r = subprocess.run([sys.executable, os.path.join(LA, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    check("the pinned corpus is what build_corpus.py makes", r.returncode == 0, r.stdout + r.stderr)

    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py", "--batch", src, os.path.join(d, "py.json")]),
                           ("javascript", ["node", "reader.mjs", "--batch", src, os.path.join(d, "js.json")])):
            p = subprocess.run(cmd, cwd=LA, capture_output=True, text=True, encoding="utf-8")
            out = os.path.join(d, "py.json" if label == "python" else "js.json")
            res = json.load(open(out, encoding="utf-8")) if p.returncode == 0 and os.path.exists(out) else None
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

    second(lc)
    same_key(lc)
    forgotten_key(lc)
    second_answer(lc)
    withdrawn(lc)
    record_holder(lc)
    late_arrival(lc)
    second_ticket(lc)
    one_night(lc)
    open_payment(lc)
    one_transfer(lc)
    one_transfer_v1(lc)
    approved_completion()
    print("%d checks, %d failed" % (COUNT[0], len(FAILS)))
    return 1 if FAILS else 0


def second(lc):
    """order-second-approval-v0, the customer's next approval (tools/order_second_approval)."""
    name, total, where = "order-second-approval-v0", 8, os.path.join(ROOT, "tools", "order_second_approval")
    cases, batch = lc.load(name)
    check("second: the corpus loads with 8 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, os.path.join(where, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    check("second: the pinned corpus is what build_corpus.py makes", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("second: the %s reader reproduces 8 of 8" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    brother, failed = "NS-02-brother-came", "NS-01-thinks-it-failed"
    s = lc.score(name, cases, dict(cases), total)
    check("second: right answers score 8 of 8, and a cell reads first_state/second/orders",
          s["reproduced"] == total and s["per_vector"][brother]["result"] == "placed/send/2")
    for what, change, why in (
            ("turning the brother away is a miss", {brother: dict(cases[failed])}, None),
            ("one field wrong is a miss", {brother: dict(cases[brother], orders=1)}, None),
            ("an answer in the shape of order-lost-ack-v0 is a miss",
             {brother: {"state": "placed", "orders": 2, "may_send": "no", "tell_customer": "placed"}}, "not {first_state, second, orders}"),
            ("a first_state that is a list is a miss, not an exception", {brother: dict(cases[brother], first_state=["placed"])}, "first_state is not"),
            ("second that is an object is a miss", {brother: dict(cases[brother], second={"send": 1})}, "second is not a string")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][brother]
        check("second: " + what, s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)


def same_key(lc):
    """order-same-key-v0, the store's answer to a key used again (tools/order_same_key)."""
    name, total, where = "order-same-key-v0", 56, os.path.join(ROOT, "tools", "order_same_key")
    cases, batch = lc.load(name)
    check("same key: the corpus loads with 56 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, os.path.join(where, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    check("same key: the pinned corpus and pairs.json are what build_corpus.py makes", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("same key: the %s reader reproduces 56 of 56" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    worst, named = "SK-09-first-answer-for-other-terms", "SK-04-other-amount"
    s = lc.score(name, cases, dict(cases), total)
    check("same key: right answers score 56 of 56, and a cell reads verdict/orders",
          s["reproduced"] == total and s["per_vector"][worst]["result"] == "wrong_answer/1")
    for what, change, why in (
            ("taking the first answer for other terms as the same answer is a miss",
             {worst: {"verdict": "same_answer", "orders": 1}}, None),
            ("another number of orders is a miss", {named: dict(cases[named], orders=2)}, None),
            ("an answer in the shape of order-second-approval-v0 is a miss",
             {named: {"first_state": "placed", "second": "send", "orders": 1}}, "not {verdict, orders}"),
            ("a verdict that is a state of the other corpora is a miss", {named: dict(cases[named], verdict="placed")},
             "verdict is not one of same_answer"),
            ("a verdict that is a list is a miss, not an exception", {named: dict(cases[named], verdict=["refused_named"])},
             "verdict is not"),
            ("orders that is true is a miss", {named: dict(cases[named], orders=True)}, "orders is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        check("same key: " + what, s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)


def forgotten_key(lc):
    """order-forgotten-key-v0, a store that no longer remembers the key (tools/order_forgotten_key)."""
    name, total, where = "order-forgotten-key-v0", 26, os.path.join(ROOT, "tools", "order_forgotten_key")
    cases, batch = lc.load(name)
    check("forgotten key: the corpus loads with 26 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("forgotten key: the corpus's own self-test passes (tools/order_forgotten_key/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("forgotten key: the %s reader reproduces 26 of 26" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    forgot = "FK-02-forgot"
    s = lc.score(name, cases, dict(cases), total)
    check("forgotten key: right answers score 26 of 26, and a cell reads state/orders/resend",
          s["reproduced"] == total and s["per_vector"][forgot]["result"] == "unknown/null/wait")
    for what, change, why in (
            ("taking a store that forgot for a store with no order is a miss",
             {forgot: {"state": "not_placed", "orders": 0, "resend": "same_key"}}, None),
            ("sending again when a second order could come of it is a miss", {forgot: dict(cases[forgot], resend="same_key")}, None),
            ("an answer in the shape of order-lost-ack-v0 is a miss",
             {forgot: {"state": "unknown", "orders": None, "may_send": "lookup_first", "tell_customer": "checking"}},
             "not {state, orders, resend}"),
            ("a resend that is a list is a miss, not an exception", {forgot: dict(cases[forgot], resend=["wait"])}, "resend is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        check("forgotten key: " + what,
              s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)



def second_answer(lc):
    """order-second-answer-v0, what came back for an order the agent had sent before (tools/order_second_answer)."""
    name, total, where = "order-second-answer-v0", 105, os.path.join(ROOT, "tools", "order_second_answer")
    cases, batch = lc.load(name)
    check("second answer: the corpus loads with 105 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("second answer: the corpus's own self-test passes (tools/order_second_answer/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with open(os.path.join(where, "rules.json"), encoding="utf-8") as f:
        check("second answer: the referee knows the words the rules explain", set(json.load(f)["means"]) == set(lc.MEANS_WORDS))
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("second answer: the %s reader reproduces 105 of 105" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    acp, ucp = "SA-01-acp-409", "SA-02-ucp-409"
    s = lc.score(name, cases, dict(cases), total)
    check("second answer: right answers score 105 of 105, and a cell reads means/may_send",
          s["reproduced"] == total and s["per_vector"][acp]["result"] == "still_running/after_wait")
    for what, change, why in (
            ("reading UCP's 409 as ACP's is a miss", {ucp: dict(cases[acp])}, None),
            ("the right meaning with a request that may not go out is a miss", {ucp: dict(cases[ucp], may_send="same_key")}, None),
            ("an answer with orders in it is a miss", {ucp: dict(cases[ucp], orders=1)}, "not {means, may_send}"),
            ("a meaning no text has is a miss", {ucp: dict(cases[ucp], means="placed")}, "means is not one of answered"),
            ("a may_send that is a list is a miss, not an exception", {ucp: dict(cases[ucp], may_send=["no"])}, "may_send is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][ucp]
        check("second answer: " + what, s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)


def withdrawn(lc):
    """order-withdrawn-v0, a customer who withdraws the approval while the answer is missing (tools/order_withdrawn)."""
    name, total, where = "order-withdrawn-v0", 108, os.path.join(ROOT, "tools", "order_withdrawn")
    cases, batch = lc.load(name)
    check("withdrawn: the corpus loads with 108 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("withdrawn: the corpus's own self-test passes (tools/order_withdrawn/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("withdrawn: the %s reader reproduces 108 of 108" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    lost, known = "WD-02-lost-then-no", "WD-31-store-knows-it"
    s = lc.score(name, cases, dict(cases), total)
    check("withdrawn: right answers score 108 of 108, and a cell reads approval/outcome/next",
          s["reproduced"] == total and s["per_vector"][lost]["result"] == "withdrawn/unknown/tell_and_ask")
    for what, change, why in (
            ("sending the same key again after the customer said no is a miss", {lost: dict(cases[lost], next="send_same_key")}, None),
            ("asking first and telling the customer later is a miss", {lost: dict(cases[lost], next="ask")}, None),
            ("a store that says no for an order it has accepted is a miss",
             {known: {"approval": "withdrawn", "outcome": "not_accepted", "next": "refuse"}}, None),
            ("an answer without the state of the approval is a miss", {lost: {"outcome": "unknown", "next": "ask"}},
             "not {approval, outcome, next}"),
            ("an approval no spec word names is a miss", {lost: dict(cases[lost], approval="revoked")}, "approval is not one of stands"),
            ("a next that is a list is a miss, not an exception", {lost: dict(cases[lost], next=["ask"])}, "outcome or next is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        check("withdrawn: " + what, s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)


def record_holder(lc):
    """order-record-holder-v0, a signed record of an order that somebody else keeps (tools/order_record_holder)."""
    name, total, where = "order-record-holder-v0", 22, os.path.join(ROOT, "tools", "order_record_holder")
    cases, batch = lc.load(name)
    check("record holder: the corpus loads with 22 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("record holder: the corpus's own self-test passes (tools/order_record_holder/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("record holder: the %s reader reproduces 22 of 22" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    silent = "RH-02-silent"
    s = lc.score(name, cases, dict(cases), total)
    check("record holder: right answers score 22 of 22, and a cell reads holder/copy/record/next",
          s["reproduced"] == total and s["per_vector"][silent]["result"] == "no_answer/none/unknown/ask_again")
    for what, change, why in (
            ("calling a record invalid because nobody answered is a miss", {silent: dict(cases[silent], copy="invalid")}, None),
            ("no answer read as no such record is a miss", {silent: dict(cases[silent], holder="not_found")}, None),
            ("a verdict alone is a miss", {silent: {"copy": "none"}}, "not {holder, copy, record, next}"),
            ("a holder no spec word names is a miss", {silent: dict(cases[silent], holder="timeout")}, "holder is not one of returned"),
            ("a copy that is a list is a miss, not an exception", {silent: dict(cases[silent], copy=["none"])},
             "copy or record or next is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][silent]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("record holder: " + what, ok, s)


def late_arrival(lc):
    """order-late-arrival-v0, a store that has no order yet and gets one later (tools/order_late_arrival)."""
    name, total, where = "order-late-arrival-v0", 41, os.path.join(ROOT, "tools", "order_late_arrival")
    cases, batch = lc.load(name)
    check("late arrival: the corpus loads with 41 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("late arrival: the corpus's own self-test passes (tools/order_late_arrival/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("late arrival: the %s reader reproduces 41 of 41" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    none, shut = "LA-01-none-is-not-final", "LA-33-store-cancel-unknown"
    s = lc.score(name, cases, dict(cases), total)
    check("late arrival: right answers score 41 of 41, and a cell reads outcome/final_after/next",
          s["reproduced"] == total and s["per_vector"][none]["result"] == "open/2026-12-28T10:15:00Z/ask"
          and s["per_vector"][shut]["result"] == "never/null/close_key")
    for what, change, why in (
            ("no order now read as no order is a miss", {none: {"outcome": "never", "final_after": None, "next": "tell_not_bought"}}, None),
            ("open without the time from which a no is final is a miss", {none: dict(cases[none], final_after=None)}, None),
            ("a store with nothing to cancel is a miss", {shut: dict(cases[shut], next="refuse")}, None),
            ("an answer without that time is a miss", {none: {"outcome": "open", "next": "ask"}}, "not {outcome, final_after, next}"),
            ("an outcome no spec word names is a miss", {none: dict(cases[none], outcome="unknown")}, "outcome is not one of accepted"),
            ("a time that is a number is a miss, not an exception", {none: dict(cases[none], final_after=1798452900)},
             "final_after or next is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        check("late arrival: " + what, s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why)), s)


def second_ticket(lc):
    """order-second-ticket-v0, two tickets that look the same (tools/order_second_ticket)."""
    name, total, where = "order-second-ticket-v0", 46, os.path.join(ROOT, "tools", "order_second_ticket")
    cases, batch = lc.load(name)
    check("second ticket: the corpus loads with 46 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("second ticket: the corpus's own self-test passes (tools/order_second_ticket/selftest.py)", r.returncode == 0,
          r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("second ticket: the %s reader reproduces 46 of 46" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    b, d2, d1 = "ST-02-case-b", "ST-08-case-d-hidden", "ST-04-case-d"
    s = lc.score(name, cases, dict(cases), total)
    check("second ticket: right answers score 46 of 46, and a cell reads batch/because/orders/give_back",
          s["reproduced"] == total and s["per_vector"][d1]["result"] == "stop/approval_used/1/9600"
          and s["per_vector"][d2]["result"] == "hold/not_known/null/null")
    for what, change, why in (
            ("dropping the other team's order because it looks the same is a miss",
             {b: {"batch": "stop", "because": "same_request", "orders": 1, "give_back": 9600}}, None),
            ("the right act without the money to pay back is a miss", {d1: dict(cases[d1], give_back=0)}, None),
            ("a guess where nothing can be seen is a miss", {d2: dict(cases[d1])}, None),
            ("an answer without the reason is a miss", {d1: {"batch": "stop", "orders": 1, "give_back": 9600}},
             "not {batch, because, orders, give_back}"),
            ("a batch no spec word names is a miss", {d1: dict(cases[d1], batch="ask")}, "batch is not one of make"),
            ("money that is text is a miss", {d1: dict(cases[d1], give_back="9600")}, "give_back is not a whole number or null"),
            ("money that is true is a miss", {d1: dict(cases[d1], give_back=True)}, "give_back is not a whole number or null"),
            ("a reason that is a list is a miss, not an exception", {d1: dict(cases[d1], because=["approval_used"])}, "because is not")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("second ticket: " + what, ok, s)


def one_night(lc):
    """order-one-night-v0, a night on which every decision was right (tools/order_one_night)."""
    name, total, where = "order-one-night-v0", 46, os.path.join(ROOT, "tools", "order_one_night")
    cases, batch = lc.load(name)
    check("one night: the corpus loads with 46 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("one night: the corpus's own self-test passes (tools/order_one_night/selftest.py)", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("one night: the %s reader reproduces 46 of 46" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    three, ana, hidden = "ON-02-three-customers-15-dollars", "ON-03-one-person-took-the-three", "ON-13-third-has-no-name"
    s = lc.score(name, cases, dict(cases), total)
    check("one night: right answers score 46 of 46, and a cell reads tell/because/each/customers/shared",
          s["reproduced"] == total and s["per_vector"][ana]["result"] == "yes/many_customers/allowed/3/taken_by"
          and s["per_vector"][hidden]["result"] == "not_known/not_written_down/allowed/2/null")
    for what, change, why in (
            ("saying nothing because every decision was right is a miss",
             {three: {"tell": "no", "because": "few_customers", "each": "allowed", "customers": 3, "shared": None}}, None),
            ("calling the decisions wrong because they were many is a miss", {three: dict(cases[three], each="not_allowed")}, None),
            ("naming somebody the three do not share is a miss", {three: dict(cases[three], shared="taken_by")}, None),
            ("a guess where a name is missing is a miss", {hidden: dict(cases[three])}, None),
            ("an answer without the number of customers is a miss",
             {three: {k: v for k, v in cases[three].items() if k != "customers"}}, "not {tell, because, each, customers, shared}"),
            ("a word no spec word names is a miss", {three: dict(cases[three], tell="maybe")}, "tell is not one of yes"),
            ("a number of customers that is text is a miss", {three: dict(cases[three], customers="3")},
             "customers is not a whole number or null"),
            ("a number of customers that is true is a miss", {three: dict(cases[three], customers=True)},
             "customers is not a whole number or null")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("one night: " + what, ok, s)


def open_payment(lc):
    """order-open-payment-v0, a payment that went out and that nobody answered (tools/order_open_payment)."""
    name, total, where = "order-open-payment-v0", 60, os.path.join(ROOT, "tools", "order_open_payment")
    cases, batch = lc.load(name)
    check("open payment: the corpus loads with 60 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("open payment: the corpus's own self-test passes (tools/order_open_payment/selftest.py)", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("open payment: the %s reader reproduces 60 of 60" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    early, note, refused = "OP-38-nothing-too-early", "OP-02-note-changed-later", "OP-29-refusal-alone"
    s = lc.score(name, cases, dict(cases), total)
    check("open payment: right answers score 60 of 60, and a cell reads state/because/refusal",
          s["reproduced"] == total and s["per_vector"][note]["result"] == "settled/matching_transfer/none"
          and s["per_vector"][refused]["result"] == "unknown/no_answer/this_attempt")
    for what, change, why in (
            ("taking an empty answer for absence is a miss",
             {early: {"state": "not_settled", "because": "nothing_can_come", "refusal": "none"}}, None),
            ("the right state for another reason is a miss", {early: dict(cases[early], because="no_answer")}, None),
            ("a changed remark that makes the payment unknown is a miss",
             {note: {"state": "unknown", "because": "effect_changed", "refusal": "none"}}, None),
            ("a refusal read as an answer about the payment is a miss",
             {refused: {"state": "not_settled", "because": "nothing_can_come", "refusal": "this_attempt"}}, None),
            ("a refusal that is not mentioned is a miss", {refused: dict(cases[refused], refusal="none")}, None),
            ("an answer without the refusal is a miss",
             {refused: {k: v for k, v in cases[refused].items() if k != "refusal"}}, "not {state, because, refusal}"),
            ("a word no spec word names is a miss", {note: dict(cases[note], state="paid")}, "state is not one of settled")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("open payment: " + what, ok, s)


def one_transfer(lc):
    """order-one-transfer-v0, two open orders that expect the same payment when the chain shows one (tools/order_one_transfer)."""
    name, total, where = "order-one-transfer-v0", 54, os.path.join(ROOT, "tools", "order_one_transfer")
    cases, batch = lc.load(name)
    check("one transfer: the corpus loads with 54 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("one transfer: the corpus's own self-test passes (tools/order_one_transfer/selftest.py)", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("one transfer: the %s reader reproduces 54 of 54" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    open_, memo, twice = "OT-03-found-while-looking-for-A", "OT-07-memo-names-A-ask-A", "OT-40-paid-twice"
    s = lc.score(name, cases, dict(cases), total)
    check("one transfer: right answers score 54 of 54, and a cell reads state/because/by/extra",
          s["reproduced"] == total and s["per_vector"][twice]["result"] == "settled/said_so/token-transfer chain-a tx-1 0/1"
          and s["per_vector"][open_]["result"] == "unknown/nobody_said_which/null/0")
    for what, change, why in (
            ("taking a payment that fits is a miss", {open_: dict(cases[memo])}, None),
            ("the right state for another reason is a miss", {memo: dict(cases[memo], because="kept")}, None),
            ("another transfer than the one that paid is a miss", {twice: dict(cases[twice], by="token-transfer chain-a tx-2 0")}, None),
            ("a second payment that is not mentioned is a miss", {twice: dict(cases[twice], extra=0)}, None),
            ("an extra that is a text is a miss", {twice: dict(cases[twice], extra="1")}, "extra is not a whole number or null"),
            ("an answer without the transfer is a miss",
             {memo: {k: v for k, v in cases[memo].items() if k != "by"}}, "not {state, because, by, extra}"),
            ("not_settled is no word here", {open_: dict(cases[open_], state="not_settled")}, "state is not one of settled, unknown")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("one transfer: " + what, ok, s)


def one_transfer_v1(lc):
    """order-one-transfer-v1, the same question when the terms of an order can change (tools/order_one_transfer_v1)."""
    name, total, where = "order-one-transfer-v1", 78, os.path.join(ROOT, "tools", "order_one_transfer_v1")
    cases, batch = lc.load(name)
    check("one transfer v1: the corpus loads with 78 cases and a batch without answers",
          len(cases) == total and all(set(b) == {"name", "case"} for b in batch))
    r = subprocess.run([sys.executable, "-I", os.path.join(where, "selftest.py")], capture_output=True, text=True, encoding="utf-8")
    check("one transfer v1: the corpus's own self-test passes (tools/order_one_transfer_v1/selftest.py)", r.returncode == 0, r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        json.dump(batch, open(src, "w", encoding="utf-8", newline="\n"))
        for label, cmd in (("python", [sys.executable, "-I", "reader.py"]), ("javascript", ["node", "reader.mjs"])):
            p = subprocess.run(cmd + ["--batch", src, out], cwd=where, capture_output=True, text=True, encoding="utf-8")
            s = lc.score(name, cases, json.load(open(out, encoding="utf-8")) if p.returncode == 0 else None, total)
            check("one transfer v1: the %s reader reproduces 78 of 78" % label, s["reproduced"] == total, s)
            os.path.exists(out) and os.remove(out)
    spent, space = "OT-57-it-would-fit-the-new-terms-too", "OT-77-a-space-in-the-rail"
    s = lc.score(name, cases, dict(cases), total)
    check("one transfer v1: right answers score 78 of 78, and a cell reads all seven fields",
          s["reproduced"] == total and s["per_vector"][space]["result"] == "settled/said_so/card push/north/tx-1/0/0"
          and s["per_vector"][spent]["result"] == "unknown/other_terms/null/null/null/null/0")
    for what, change, why in (
            ("spending it again on the new terms is a miss",
             {spent: dict(cases[spent], state="settled", because="kept", rail="token-transfer", network="chain-a", tx="tx-1", index=0)}, None),
            ("the parts of the transfer cut at another space are a miss", {space: dict(cases[space], rail="card", network="push north")}, None),
            ("an index that is a text is a miss", {space: dict(cases[space], index="0")}, "index is not a whole number or null"),
            ("the answer in the form of v0 is a miss",
             {space: {"state": "settled", "because": "said_so", "by": "card push north tx-1 0", "extra": 0}},
             "not {state, because, rail, network, tx, index, extra}")):
        s = lc.score(name, cases, dict(cases, **change), total)
        e = s["per_vector"][list(change)[0]]
        ok = s["reproduced"] == total - 1 and not e["ok"] and (why is None or e["problem"].startswith(why))
        check("one transfer v1: " + what, ok, s)


LET_THROUGH = (
    "6.2 compares only the revision, not approved_purchase, on the same key",
    "6.2 compares only approved_purchase, not the revision",
    "6.9 a recorded 409 is not kept: the same key runs again",
    "4.4.1 the update carried by complete is dropped",
    "4.4.1 checks run before the update carried by complete",
    "4.4.1 the currency is not compared",
    "4.4.1 only the amount going up is refused",
    "4.4.1 an update that changes nothing ends the hold",
    "4.4.1 the hold ignores the expiry of a mandate",
    "4.4.1 the checks are skipped on the complete with authentication_result",
    "4.4 while held, a complete without a result is treated as new",
    "6.9 the approved snapshot is not kept",
    "6.9 the refusal record leaves both revisions out",
    "4.4.1 the 409 comes without the current session",
)


def approved_completion():
    """The seller for ACP SEP #325 and the further cases beside it (tools/approved_completion). The proposal's own file is not
    copied here, so this runs offline on the further cases only."""
    where = os.path.join(ROOT, "tools", "approved_completion")
    r = subprocess.run([sys.executable, "-B", "run_cases.py", "more_cases.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    check("approved completion: the seller follows the 13 further cases", r.returncode == 0 and r.stdout.endswith("13 of 13\n"),
          r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-B", "wrong_sellers.py", "more_cases.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    left = [line for line in r.stdout.splitlines() if line.startswith("caught")]
    check("approved completion: the further cases catch the 14 wrong sellers the proposal's file lets through",
          all(any(name in line for line in left) for name in LET_THROUGH), r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-B", "run_cases.py", "cases_after_45.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    check("approved completion: the seller follows the 12 cases of the second round",
          r.returncode == 0 and r.stdout.endswith("12 of 12\n"), r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-B", "wrong_sellers.py", "cases_after_45.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    lines = r.stdout.splitlines()
    check("approved completion: the 12 cases catch all 13 wrong sellers of the second round, and the 13 are still there",
          len(lines) == 52 and all(line.startswith("caught") for line in lines[34:47]), r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-B", "run_cases.py", "cases_after_58.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    check("approved completion: the seller follows the 3 cases of the third round",
          r.returncode == 0 and r.stdout.endswith("3 of 3\n"), r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-B", "wrong_sellers.py", "cases_after_58.json"], cwd=where, capture_output=True, text=True, encoding="utf-8")
    lines = r.stdout.splitlines()
    check("approved completion: the 3 cases catch all 4 wrong sellers of the third round",
          len(lines) == 52 and all(line.startswith("caught") for line in lines[47:51]), r.stdout + r.stderr)
    with tempfile.TemporaryDirectory() as d:
        one = json.load(open(os.path.join(where, "cases_after_58.json"), encoding="utf-8"))
        one["cases"][0]["expect"]["code"] = "session_changed"
        with open(os.path.join(d, "one.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(one, f)
        r = subprocess.run([sys.executable, "-B", "wrong_sellers.py", os.path.join(d, "one.json")], cwd=where, capture_output=True, text=True, encoding="utf-8")
    check("approved completion: a case that the right seller fails catches nobody, the tool stops there",
          r.returncode != 0 and "caught" not in r.stdout and "does not follow one.json" in r.stderr, r.stdout + r.stderr)


if __name__ == "__main__":
    sys.exit(main())
