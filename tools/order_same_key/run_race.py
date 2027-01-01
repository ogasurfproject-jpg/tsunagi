"""Sends requests under one key to a store at the same moment, and checks what it answered and recorded (SPEC.md,
"Requests at once"). Standard library only, Python 3.9 or later; it uses no network.

    python3 run_race.py --store "COMMAND" --reuse-codes CODE[,CODE] [--busy-codes CODE[,CODE]] [--rounds N]
                        [--width N] [--amounts number|text] [--unreadable-codes CODE[,CODE]] [--big-amounts]
                        [--until-broken] [--timeout SECONDS] [--json OUT]

The store is called as run_store.py calls it (README.md): COMMAND request STATE_DIR with one request on stdin, and
COMMAND log STATE_DIR for its record. Each group of each round gets a new, empty STATE_DIR. The groups:

    A  one key, the same terms, WIDTH requests at once: one order, and every answer is that order's id
    B  one key, two sets of terms, WIDTH / 2 requests each, at once: one order; every request of the side that got it
       is answered with its id, every request of the other side is refused with a code in --reuse-codes, no refusal
       gives the winning terms away, and the record holds one refusal entry for the losing terms, whose count lies
       between the refusals answered and the requests sent, and whose differs names the terms that differ
    C  WIDTH keys, one request each, at once: WIDTH orders with WIDTH different ids
    D  (only with --big-amounts) one key, an amount of 9007199254740993 and then one of 9007199254740992, one after the
       other: the second is refused as other terms. Many JSON parsers read the two as one number. With --amounts text
       the two are "1000000000000000001" and "1000000000000000000", amounts of a token with 18 decimals.

--amounts number (the default) sends amount.value as a JSON number, and text as a decimal integer in text ("4200"); the
run says which. A group in which the store answers a request with a code in --unreadable-codes (it does not read the way
the amount is written) neither holds nor breaks: it is counted apart as not read.

An answer whose code is in --busy-codes (a store's "still in progress", the IETF draft's 409) is not judged: the request
is sent again a little later, and the last answer is judged. A call that prints no JSON object counts as sent and not
answered, and is sent again, at most twice in a row. Answers and records that are not what SPEC.md writes are judged as
they are, and never stop the run.

A round holds when every group holds. The run prints, for each group, in how many of the rounds it held, and the first
problems seen. Exit 0 when every round held, 1 when one did not, 3 when none broke but some groups were not read.
Holding in every round does not show that the store has no race: only that none was seen in these rounds."""
import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402

BUSY_TRIES = 40
BIG = (9007199254740993, 9007199254740992)
BIG_TEXT = ("1000000000000000001", "1000000000000000000")
AMOUNTS = ["number"]
UNREADABLE = []


def digest(terms):
    """The digest these requests carry: sha256 over the terms as compact JSON, members sorted (integers kept exact)."""
    return "sha256:" + hashlib.sha256(json.dumps(terms, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def terms(value, items="items-race-1"):
    """The terms of these requests; with --amounts text an integer amount is sent as its decimal text."""
    if AMOUNTS[0] == "text" and isinstance(value, int):
        value = str(value)
    return {"items_digest": items, "amount": {"value": value, "currency": "USD"}, "payee": "payee-race", "network": "base"}


def unread(sent):
    return any(isinstance(r.get("answer"), dict) and r["answer"].get("status") != "accepted"
               and any(reader.text(r["answer"].get("code"), c) for c in UNREADABLE) for r in sent)


def request(key, t):
    return {"order_key": key, "terms": t, "terms_digest": digest(t)}


def call(store, what, state, data, timeout):
    """The JSON value the store printed, or None when it printed none (or could not be run)."""
    try:
        p = subprocess.run(store + [what, state], input=data, capture_output=True, timeout=timeout)
        return json.loads(p.stdout.decode("utf-8"))
    except (subprocess.TimeoutExpired, OSError, UnicodeDecodeError, ValueError):
        return None


def busy(answer, busy_codes):
    return isinstance(answer, dict) and answer.get("status") != "accepted" and any(
        reader.text(answer.get("code"), c) for c in busy_codes)


def send(store, state, req, busy_codes, timeout):
    """{req, answer, sent, busy}: the last answer (None when three calls in a row printed none)."""
    data = json.dumps(req).encode("utf-8")
    sent = quiet = waits = 0
    while True:
        got = call(store, "request", state, data, timeout)
        sent += 1
        if not isinstance(got, dict):
            quiet += 1
            if quiet < 3:
                continue
            return {"req": req, "answer": None, "sent": sent, "busy": waits}
        quiet = 0
        if busy(got, busy_codes) and waits < BUSY_TRIES:
            waits += 1
            time.sleep(0.05 * min(waits, 10))
            continue
        return {"req": req, "answer": got, "sent": sent, "busy": waits}


def at_once(store, state, reqs, busy_codes, timeout):
    """Every request in its own thread, all let go at one moment."""
    out = [None] * len(reqs)
    gate = threading.Barrier(len(reqs))

    def one(i):
        try:
            gate.wait(timeout)
        except threading.BrokenBarrierError:
            pass
        out[i] = send(store, state, reqs[i], busy_codes, timeout)
    threads = [threading.Thread(target=one, args=(i,)) for i in range(len(reqs))]
    for x in threads:
        x.start()
    for x in threads:
        x.join()
    return out


def record(store, state, timeout):
    """The store's record as a list of the entries that are objects, or None when it printed no list."""
    log = call(store, "log", state, b"", timeout)
    return [e for e in log if isinstance(e, dict)] if isinstance(log, list) else None


def ids_of(log, key):
    """The distinct order ids the record holds for a key (SPEC.md rule 2)."""
    return {e["order_id"] for e in log if e.get("event") == "accepted" and reader.text(e.get("order_key"), key)
            and isinstance(e.get("order_id"), str)}


def refused_of(log, key):
    return [e for e in log if e.get("event") == "refused" and reader.text(e.get("order_key"), key)]


def answer_of(r):
    return r["answer"] if isinstance(r.get("answer"), dict) else {}


def unanswered(sent):
    return ["%d request%s got no answer three times in a row" % (n, "" if n == 1 else "s")
            for n in [sum(1 for r in sent if r["answer"] is None)] if n]


def judge_same(key, sent, log):
    """Group A."""
    out = unanswered(sent)
    if log is None:
        return out + ["the record is not a list"]
    ids = ids_of(log, key)
    if len(ids) != 1:
        return out + ["the record holds %d orders under the key" % len(ids)]
    oid = next(iter(ids))
    wrong = [r for r in sent if r["answer"] is not None and not (
        answer_of(r).get("status") == "accepted" and reader.text(answer_of(r).get("order_id"), oid))]
    if wrong:
        seen = sorted({json.dumps(answer_of(r).get("order_id")) if answer_of(r).get("status") == "accepted"
                       else "a %s" % json.dumps(answer_of(r).get("status")) for r in wrong})
        out.append("%d of %d answers are not the order's id %s (%s)" % (len(wrong), len(sent), oid, ", ".join(seen)[:160]))
    if refused_of(log, key):
        out.append("the record holds %d refusal entries for requests that were all alike" % len(refused_of(log, key)))
    return out


def judge_two(key, sent, log, codes):
    """Group B: two sides, told apart by their digests."""
    out = unanswered(sent)
    if log is None:
        return out + ["the record is not a list"]
    ids = ids_of(log, key)
    if len(ids) != 1:
        return out + ["the record holds %d orders under the key" % len(ids)]
    oid = next(iter(ids))
    sides = {}
    for r in sent:
        sides.setdefault(r["req"]["terms_digest"], []).append(r)
    won = [d for d, rs in sides.items() if any(answer_of(r).get("status") == "accepted" for r in rs)]
    if len(won) != 1:
        return out + ["%s side got an accepted answer" % ("no" if not won else "each")]
    win, lose = sides[won[0]], [r for d, rs in sides.items() if d != won[0] for r in rs]
    first, second = win[0]["req"], lose[0]["req"]
    kind, differing = reader.compare(first["terms"], second["terms"])
    bad = [r for r in win if r["answer"] is not None and not (
        answer_of(r).get("status") == "accepted" and reader.text(answer_of(r).get("order_id"), oid))]
    if bad:
        out.append("%d answers of the side that got the order are not its id %s" % (len(bad), oid))
    named = lambda a: a.get("status") == "refused" and any(reader.text(a.get("code"), c) for c in codes) and (  # noqa: E731
        "offered_digest" not in a or reader.text(a["offered_digest"], second["terms_digest"]))
    bad = [r for r in lose if r["answer"] is not None and not named(answer_of(r))]
    if bad:
        seen = sorted({"%s %s" % (json.dumps(answer_of(r).get("status")), json.dumps(answer_of(r).get("code")))
                       for r in bad})
        out.append("%d answers of the other side are not a refusal named by a reuse code (%s)" % (len(bad), ", ".join(seen)[:160]))
    leaking = [r for r in lose if r["answer"] is not None and named(answer_of(r))
               and reader.leaks(answer_of(r), first, differing)]
    if leaking:
        out.append("%d refusals give the winning terms away" % len(leaking))
    rows = [e for e in refused_of(log, key) if any(reader.text(e.get("code"), c) for c in codes)
            and reader.text(e.get("offered_digest"), second["terms_digest"])]
    answered = sum(1 for r in lose if r["answer"] is not None and named(answer_of(r)))
    tried = sum(r["sent"] - r["busy"] for r in lose)
    if len(rows) != 1:
        out.append("the record holds %d refusal entries for the other terms, not one" % len(rows))
    else:
        if not reader.counted(rows[0].get("count"), {"sent": tried, "answered": answered}):
            out.append("the refusal entry counts %s; %d were refused and %d sent" % (
                json.dumps(rows[0].get("count")), answered, tried))
        if not reader.names_are(rows[0].get("differs"), differing):
            out.append("the refusal entry's differs is %s, not %s" % (json.dumps(rows[0].get("differs"))[:80], differing))
    if [e for e in refused_of(log, key) if reader.text(e.get("offered_digest"), first["terms_digest"])]:
        out.append("the record holds a refusal of the terms that got the order")
    return out


def judge_many(keys, sent, log):
    """Group C."""
    out = unanswered(sent)
    if log is None:
        return out + ["the record is not a list"]
    got = [answer_of(r).get("order_id") if answer_of(r).get("status") == "accepted" else None for r in sent]
    if not all(isinstance(g, str) for g in got):
        out.append("%d of %d requests were not accepted with an order id" % (sum(not isinstance(g, str) for g in got), len(got)))
    elif len(set(got)) != len(got):
        out.append("%d requests under %d keys got %d order ids" % (len(got), len(keys), len(set(got))))
    for k, g in zip(keys, got):
        ids = ids_of(log, k)
        if len(ids) != 1 or (isinstance(g, str) and g not in ids):
            out.append("the record holds %d orders for a key%s" % (len(ids), "" if len(ids) != 1 else ", not the answered one"))
            break
    if any(refused_of(log, k) for k in keys):
        out.append("the record holds refusals, and every key was used once")
    return out


def judge_big(key, first, second, log, codes):
    """Group D: the two amounts above 2^53 sent one after the other."""
    out = unanswered([first, second])
    if log is None:
        return out + ["the record is not a list"]
    ids = ids_of(log, key)
    if len(ids) != 1:
        return out + ["the record holds %d orders under the key" % len(ids)]
    a = answer_of(second)
    if a.get("status") == "accepted":
        return out + ["%s was answered as the order of %s (%s)" % (
            json.dumps(second["req"]["terms"]["amount"]["value"]), json.dumps(first["req"]["terms"]["amount"]["value"]),
            json.dumps(a.get("order_id")))]
    case = {"first": dict(first["req"], answer=answer_of(first)),
            "second": dict(second["req"], sent=second["sent"] - second["busy"], answered=1 if second["answer"] else 0),
            "reply": second["answer"], "store_log": log, "reuse_codes": codes}
    try:
        v = reader.read(case)["verdict"]
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return out + ["the answers and the record cannot be read (%s)" % type(e).__name__]
    if v != "refused_named":
        out.append("the second amount is read as %s, not refused_named" % v)
    return out


def group(name, sent, judge):
    if unread(sent):
        return {"group": name, "problems": [], "not_read": True}
    return {"group": name, "problems": judge()}


def round_once(store, codes, busy_codes, width, big, n, timeout):
    """[{group, problems}] for one round."""
    res = []
    half = max(1, width // 2)
    with tempfile.TemporaryDirectory(prefix="race-") as state:
        k = "race-%03d-a" % n
        sent = at_once(store, state, [request(k, terms(4200))] * width, busy_codes, timeout)
        res.append(group("A", sent, lambda: judge_same(k, sent, record(store, state, timeout))))
    with tempfile.TemporaryDirectory(prefix="race-") as state:
        k = "race-%03d-b" % n
        reqs = [request(k, terms(4200)), request(k, terms(5100))] * half
        sent = at_once(store, state, reqs, busy_codes, timeout)
        res.append(group("B", sent, lambda: judge_two(k, sent, record(store, state, timeout), codes)))
    with tempfile.TemporaryDirectory(prefix="race-") as state:
        keys = ["race-%03d-c%d" % (n, i) for i in range(width)]
        sent = at_once(store, state, [request(k, terms(4200)) for k in keys], busy_codes, timeout)
        res.append(group("C", sent, lambda: judge_many(keys, sent, record(store, state, timeout))))
    if big:
        with tempfile.TemporaryDirectory(prefix="race-") as state:
            k = "race-%03d-d" % n
            big = BIG_TEXT if AMOUNTS[0] == "text" else BIG
            first = send(store, state, request(k, terms(big[0])), busy_codes, timeout)
            second = send(store, state, request(k, terms(big[1])), busy_codes, timeout)
            res.append(group("D", [first, second], lambda: judge_big(k, first, second, record(store, state, timeout), codes)))
    return res


NAMES = {"A": "one key, the same terms, at once", "B": "one key, two sets of terms, at once",
         "C": "different keys, at once", "D": "two amounts that a double reads as one, under one key"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--reuse-codes", required=True)
    ap.add_argument("--busy-codes", default="")
    ap.add_argument("--rounds", type=int, default=50)
    ap.add_argument("--width", type=int, default=8)
    ap.add_argument("--big-amounts", action="store_true")
    ap.add_argument("--amounts", choices=("number", "text"), default="number")
    ap.add_argument("--unreadable-codes", default="")
    ap.add_argument("--until-broken", action="store_true", help="stop after the first round that does not hold")
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--json", metavar="OUT")
    a = ap.parse_args(argv)
    if a.rounds < 1 or a.width < 2:
        ap.error("--rounds is 1 or more and --width 2 or more")
    store = shlex.split(a.store) if os.name != "nt" else [   # Windows: a path's \ is not an escape there
        x[1:-1] if len(x) > 1 and x[0] == x[-1] == '"' else x for x in shlex.split(a.store, posix=False)]
    codes = [c for c in a.reuse_codes.split(",") if c]
    busy_codes = [c for c in a.busy_codes.split(",") if c]
    AMOUNTS[0] = a.amounts
    UNREADABLE[:] = [c for c in a.unreadable_codes.split(",") if c and c not in codes]
    how = "amounts sent as text, a decimal integer" if a.amounts == "text" else "amounts sent as JSON numbers"
    print(how)
    rounds, t0 = [], time.time()
    for n in range(1, a.rounds + 1):
        res = round_once(store, codes, busy_codes, a.width, a.big_amounts, n, a.timeout)
        rounds.append({"round": n, "groups": res})
        if a.until_broken and any(g["problems"] for g in res):
            break
    broke = skipped = 0
    for g in "ABCD":
        mine = [(r["round"], x["problems"], x.get("not_read")) for r in rounds for x in r["groups"] if x["group"] == g]
        if not mine:
            continue
        bad = [(n, p) for n, p, u in mine if p]
        quiet = sum(1 for _, _, u in mine if u)
        broke += len(bad)
        skipped += quiet
        print("%-4s %s  %s: held in %d of %d rounds%s" % ("ok" if not bad else "NG", g, NAMES[g], len(mine) - len(bad) - quiet,
                                                       len(mine), ", not read in %d" % quiet if quiet else ""))
        for n, p in bad[:3]:
            print("       round %d: %s" % (n, "; ".join(p)))
    print("%d of %d rounds held (%d at a time, %.0f s; %s). Holding does not show that the store has no race, only that "
          "none was seen in these rounds." % (sum(1 for r in rounds if not any(x["problems"] or x.get("not_read") for x in r["groups"])),
                                              len(rounds), a.width, time.time() - t0, how))
    print("groups not read by the store: %d" % skipped)
    if a.json:
        with open(a.json, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"store": a.store, "reuse_codes": codes, "busy_codes": busy_codes, "unreadable_codes": UNREADABLE,
                       "amounts": a.amounts, "width": a.width, "rounds": rounds}, f, indent=1, ensure_ascii=False)
    return 1 if broke else 3 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
