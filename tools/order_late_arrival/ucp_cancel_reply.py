#!/usr/bin/env python3
"""UCP: the reply to Cancel Checkout is lost as well. Every order of events, for each way the Platform may go on.

evoleinik measured it in Universal-Commerce-Protocol/ucp#1323: after a cancel, Get Checkout answers "not found", and so does
a cancel under a fresh key. Only the same cancel under the same key still says `canceled`, and only while the Business keeps
the result, which is at least 24 hours. williammacarini added the payment that is still open: the Business refuses the cancel,
keeps that refusal under the key, and repeats it even when the payment has failed and the checkout could be canceled.

This program takes one checkout whose Complete Checkout went out, whose answer is missing, and whose Buyer no longer wants it.
The network may lose, delay, repeat and reorder every message. A day can pass between any two steps, and then the Business has
forgotten what it kept. It takes every step that can come next until nothing new turns up.

    python3 tools/order_late_arrival/ucp_cancel_reply.py          the table of ucp_cancel_reply.md
    python3 tools/order_late_arrival/ucp_cancel_reply.py --check  the same, and that the page says it
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ("cancel-1", "cancel-2")
END = ("canceled", "completed")
# status: open, paying, canceled or completed. ended: the day on which it ended. kept: the results the Business still keeps, by key.
# out: what was sent. A message stays there once it is sent: it can arrive again, much later, or never. seen: the answers that
# the Platform holds, each with the message it answers.
S = collections.namedtuple("S", "status ended kept out seen told day")

# slow: the payment takes time (complete_in_progress). says_end: Get Checkout goes on saying how it ended for as long as results are kept
BUSINESS = [(slow, says_end) for slow in (False, True) for says_end in (False, True)]
HEAD = ("pays at once", "pays at once, Get Checkout keeps the end", "payment takes time", "payment takes time, Get Checkout keeps the end")

# key: which cancel it sends again. "same": always the first. "fresh": a new one every time. "turn": the same one until it is
# answered, and a new one after a refusal, once Get Checkout says that the payment is over. None: it does not repeat it.
# believes: it takes "not found" for "not bought". then_order: after "not found" it sends the identical Complete Checkout.
Way = collections.namedtuple("Way", "label key believes then_order")
WAYS = [Way("asks only with Get Checkout", None, False, False),
        Way("repeats the cancel under a fresh key", "fresh", False, False),
        Way("repeats it under the same key, and takes \"not found\" for \"not bought\"", "same", True, False),
        Way("repeats it under the same key", "same", False, False),
        Way("the same key until it is answered, a new one after a refusal", "turn", False, False),
        Way("that, and after \"not found\" the identical Complete Checkout", "turn", False, True)]


def answer(business, s, message):
    """(situation, answer) after the message has come in. The Business looks at the state when it acts."""
    slow, says_end = business
    if message == "get":
        if s.status in END:
            return s, s.status if says_end and s.day == s.ended else "not found"
        return s, "ready" if s.status == "open" else "in progress"
    kept, status = dict(s.kept), s.status
    if message in kept:
        return s, kept[message]
    if status == "paying":
        said = "in progress"
    elif status in END:
        said = "not found"
    elif message == "complete":
        status, said = ("paying", "in progress") if slow else ("completed", "completed")
    else:
        status = said = "canceled"
    kept[message] = said
    ended = s.day if status in END and s.status not in END else s.ended
    return s._replace(status=status, ended=ended, kept=tuple(sorted(kept.items()))), said


def learn(seen, message, said):
    """A refusal makes an older "ready" worthless: only one that comes after it says that the payment is over."""
    if message in KEYS and said == "in progress" and (message, said) not in seen:
        seen = seen - {("get", "ready")}
    return seen | {(message, said)}


def may_send(way, s):
    out, got = ["get"], {m: a for m, a in s.seen if m in KEYS}
    if way.key == "same":
        out.append(KEYS[0])
    elif way.key == "fresh":
        out += [k for k in KEYS if k not in s.out][:1]
    elif way.key == "turn":
        for k in KEYS:
            if k not in got:
                out.append(k)
                break
            if got[k] != "in progress" or ("get", "ready") not in s.seen:
                break
    if way.then_order and any(a == "not found" for _, a in s.seen):
        out.append("complete")
    return out


def steps(business, way, s):
    if s.day == 0:
        yield s._replace(day=1, kept=())
    if s.status == "paying":
        yield s._replace(status="completed", ended=s.day)
        yield s._replace(status="open")                     # the payment failed: it can be bought again, and it can be canceled
    for message in s.out:
        t, said = answer(business, s, message)
        yield t                                             # the answer is lost
        yield t._replace(seen=learn(t.seen, message, said))
    if s.told is None:
        said = {a for _, a in s.seen}
        if "canceled" in said or (way.believes and "not found" in said):
            yield s._replace(told="not bought")
        if "completed" in said:
            yield s._replace(told="bought")
        yield s._replace(out=s.out | set(may_send(way, s)))


def situations(business, way):
    """All of them. The lost Complete Checkout and the first cancel are on their way."""
    start = S("open", None, (), frozenset({"complete", KEYS[0]}), frozenset(), None, 0)
    seen, todo = {start}, [start]
    while todo:
        for t in steps(business, way, todo.pop()):
            if t not in seen:
                seen.add(t)
                todo.append(t)
    return seen


def settles(business, way, s, known):
    """From here on every message arrives and is answered, and no day passes. Does the Platform get to know how it ended, whichever
    way an open payment goes?"""
    if s.told or {a for _, a in s.seen} & set(END):
        return True
    if s in known:
        return known[s]
    known[s] = False
    for message in may_send(way, s):
        t, said = answer(business, s, message)
        t = t._replace(seen=learn(t.seen, message, said), out=t.out | {message})
        if t != s and settles(business, way, t, known):
            known[s] = True
            return True
    if s.status == "paying":
        known[s] = all(settles(business, way, t, known) for t in (s._replace(status="completed", ended=s.day), s._replace(status="open")))
    return known[s]


def judge(business, way):
    every, known = situations(business, way), {}
    false = sum((s.told == "not bought" and s.status == "completed") or (s.told == "bought" and s.status != "completed") for s in every)
    stuck = sum(s.day == 0 and not s.told and not settles(business, way, s, known) for s in every)
    # the identical request goes out only when the checkout is over: it must not be able to buy
    buys = way.then_order and any(s.day == 0 and s.status == "open" and "not found" in {a for _, a in s.seen} for s in every)
    return {"situations": len(every), "false": false, "stuck": stuck, "buys": buys}


def table():
    rows = ["| After the first Cancel Checkout the Platform | tells the Buyer something false | %s |" % " | ".join(HEAD), "| --- | --- | --- | --- | --- | --- |"]
    total = 0
    for way in WAYS:
        r = [judge(b, way) for b in BUSINESS]
        assert not any(x["buys"] for x in r)
        total += sum(x["situations"] for x in r)
        rows.append("| %s | %s | %s |" % (way.label, "yes" if any(x["false"] for x in r) else "never", " | ".join("can stay open" if x["stuck"] else "settled" for x in r)))
    return rows, total


def main(argv):
    rows, total = table()
    print("\n".join(rows))
    print("%d situations" % total)
    if argv == ["--check"]:
        page = open(os.path.join(HERE, "ucp_cancel_reply.md"), encoding="utf-8").read()
        same = "\n".join(rows) in page
        print("the page says the same" if same else "THE PAGE SAYS SOMETHING ELSE")
        return 0 if same else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
