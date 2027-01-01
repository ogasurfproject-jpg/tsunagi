#!/usr/bin/env python3
"""Two holes that our reviewers found in the third version of card_keys.py on 30 December 2026, before it was used, and two
attempts that found none. Offline; keys are made on the spot.

    python3 card_keys_attack3_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import base64
import datetime
import hashlib
import itertools
import json
import os
import sys
import tempfile
import time
import traceback

RUN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(RUN, "tools", "tsunagi", "card_keys"))
sys.path.insert(0, os.path.join(RUN, "tools", "tsunagi", "common_form"))
import card_keys as ck          # noqa: E402
import card_keys_test as base   # noqa: E402  (make_key, signed, week and quiet of the existing test)
import census                   # noqa: E402
import common_form as cf        # noqa: E402
import make_cards as mk         # noqa: E402

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
HOST = "https://agent.example"
CARD = HOST + "/.well-known/agent-card.json"
JWKS = HOST + "/.well-known/jwks.json"
RESULTS = []
ck.now = lambda: ck.when("2027-12-31T00:00:00Z")      # the looks of these tests are of 2027, as in the existing tests
JOB_MINUTES = 90                                       # timeout-minutes of the census job in tsunagi-card-census.yml


class Setup(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Setup(what)


def test(fn):
    t0 = time.time()
    try:
        closed, note = fn()
        mark = "ok   " if closed else "NG   "
    except Setup as e:
        mark, note = "SETUP", str(e)
    except Exception:
        mark, note = "NG   ", "exception: " + traceback.format_exc().strip().splitlines()[-1]
    RESULTS.append(mark.strip())
    print("%s %s  [%s] (%.1fs)" % (mark, fn.__name__, note, time.time() - t0))
    sys.stdout.flush()


def tmp(prefix):
    return tempfile.mkdtemp(prefix=prefix)


def card_with(entries, name="Card"):
    c = mk.minimal()
    c["name"] = name
    c["signatures"] = entries
    return json.dumps(c).encode()


A = base.make_key("k1")
GENUINE = base.signed(A, "k1")


# ---- 1: the size rule of look(), and what it leaves unbounded ------------------------------------------------------------
def heavy_keys(k):
    """k RSA public keys of 3072 bits whose exponent is n - 2 (odd, below n): each member is 512 characters, well inside
    public_part's 2048. OpenSSL bounds the exponent only above 3072 bits, so each check is a full 3072 bit power."""
    out = []
    for i in range(k):
        n = (1 << 3071) | (int.from_bytes(hashlib.sha512(b"n4-%d" % i).digest() * 6, "big") % (1 << 3071)) | 1
        out.append({"kty": "RSA", "n": b64(n.to_bytes(384, "big")), "e": b64((n - 2).to_bytes(384, "big")), "kid": "h%d" % i})
    return out


def test_one_card_cannot_hold_the_look_past_the_job():
    """The look now bounds bytes (MAX_ROWS) and catches what one card raises, but not the time one card takes. holds_with()
    checks every key found for the card against every signature entry, under every SDK's bytes: keys x entries x 4 calls
    of census.fits(), with no bound on entries and without stopping at the first fit. A listed card of up to 1 MiB
    (cf.MAX_BYTES) with signature entries {alg RS256, a 384 byte signature} and no kid, whose host serves 200 RSA keys of
    3072 bits with a large exponent (each with a kid, so census.py's own count picks none of them and spends nothing),
    costs about 7 ms per call. Here the card has 3 entries; the time is measured and carried to a card of 1 MiB. Over the
    job's 90 minutes the job is ended: no look, no digest, no keys for anyone that week, and no counts either. One card
    should cost at most its own row, in time as in bytes."""
    keys = heavy_keys(200)
    sig = b64(b"\x01" + b"\x00" * 383)                       # below every n, so OpenSSL computes the power
    ent = {"protected": b64(json.dumps({"alg": "RS256"}).encode()), "signature": sig}
    e_test = 3
    slow_addr = "https://slow.example/.well-known/agent-card.json"
    slow = card_with([dict(ent) for _ in range(e_test)], name="Slow")
    set_doc = {"keys": keys}
    set_bytes = len(json.dumps(set_doc).encode())
    need(set_bytes <= cf.MAX_BYTES, "the key set is larger than census.py fetches")
    one_entry = len(json.dumps(ent).encode()) + 2
    e_max = (cf.MAX_BYTES - len(card_with([], name="Slow"))) // one_entry
    calls, spent = [0], [0.0]
    real_fits = census.fits

    def counted(*a):
        t0 = time.perf_counter()
        try:
            return real_fits(*a)
        finally:
            calls[0] += 1
            spent[0] += time.perf_counter() - t0
    census.fits = counted
    try:
        out = os.path.join(tmp("n4-slow-"), "out")
        t0 = time.time()
        code, said, err = base.week(out, "2027-01-04", {CARD: GENUINE, slow_addr: slow},
                                    {JWKS: {"keys": [A[1]]}, "https://slow.example/.well-known/jwks.json": set_doc})
        took = time.time() - t0
        need(code == 0, "look did not end well: %s %s" % (said, err))
        look_calls, look_spent = calls[0], spent[0]
        calls[0], spent[0] = 0, 0.0
        census.as_served(census.value(slow), [set_doc], census.forms(census.value(slow)))
        census_calls = calls[0]
    finally:
        census.fits = real_fits
    per_entry = look_spent / e_test
    minutes = per_entry * e_max / 60
    return minutes < JOB_MINUTES, ("card of %d entries: look %.1f s, %d calls of fits (%.1f ms each), census.py's own count %d calls; "
                                   "a card of 1 MiB holds %d entries: about %.0f minutes for that one card (the job has %d); key set %d KB"
                                   % (e_test, took, look_calls, 1000 * look_spent / max(look_calls, 1), census_calls, e_max, minutes, JOB_MINUTES, set_bytes // 1024))


def test_the_look_never_writes_more_than_accept_takes():
    """(expected closed) MAX_ROWS counts each row as json.dumps(row, indent=1) plus 200 bytes per key and 200 more for the
    depth at which the row is written. A row of many key addresses and no key, or of one key served at many addresses,
    has more lines than that allows for (each line is written 2 spaces deeper). Measured here: the bytes a row really adds
    to the look against what MAX_ROWS counted, for six forms of row; the worst ratio times MAX_ROWS, with the rest of the
    look, must stay under MAX_LOOK, or accept would refuse a look that look wrote."""
    ec = {k: v for k, v in A[1].items() if k != "d"}
    forms_ = {}
    many = ["https://many.example/k%05d" % i for i in range(3000)]
    def ent(jku):
        return {"protected": b64(json.dumps({"alg": "ES256", "jku": jku}).encode()), "signature": "AA"}
    forms_["3000 silent key addresses, no key"] = (card_with([ent(a) for a in many]), {a: None for a in many})
    forms_["3000 key addresses, one key at all of them"] = (card_with([ent(a) for a in many]), {a: {"keys": [ec]} for a in many})
    forms_["one address, 200 EC keys"] = (card_with([ent(many[0])]), {many[0]: {"keys": [base.make_key("x%d" % i)[1] for i in range(200)]}})
    forms_["one address, 200 heavy RSA keys"] = (card_with([ent(many[0])]), {many[0]: {"keys": heavy_keys(200)}})
    forms_["50 addresses, the same 40 EC keys at each"] = (card_with([ent(a) for a in many[:50]]), {a: {"keys": [base.make_key("y%d" % i)[1] for i in range(40)] if a == many[0] else None} for a in many[:50]})
    forms_["the genuine card"] = (GENUINE, {JWKS: {"keys": [A[1]]}})
    k40 = forms_["50 addresses, the same 40 EC keys at each"][1][many[0]]
    forms_["50 addresses, the same 40 EC keys at each"] = (forms_["50 addresses, the same 40 EC keys at each"][0], {a: k40 for a in many[:50]})
    head = {"kind": ck.KIND, "at": "2027-01-04T22:45:00Z", "observer": "GitHub Actions, x/y run 1234567890", "addresses_asked": 5000, "cards_not_read": 5000}
    def written(rows):
        p = os.path.join(tmp("n4-size-"), "l.json")
        census.save(p, dict(head, cards=rows))
        return os.path.getsize(p)
    empty, worst, notes = written([]), 0.0, []
    real_fits = census.fits
    census.fits = lambda *a: False                         # the size of a row does not depend on what holds
    try:
        for name, (raw, sets) in forms_.items():
            row = ck.card_row(ck.row_of("https://c.example/" + name, raw, json.loads(raw), sets))
            counted = len(json.dumps(row, indent=1)) + len(row["keys"]) * 200 + 200
            real = written([row]) - empty
            worst = max(worst, real / counted)
            notes.append("%s %.3f" % (name, real / counted))
    finally:
        census.fits = real_fits
    bound = worst * ck.MAX_ROWS + empty + 5000 * 2
    return bound < ck.MAX_LOOK, "real/counted: %s; worst %.3f, so at most %.1f MiB against MAX_LOOK %.0f MiB" % ("; ".join(notes), worst, bound / 2 ** 20, ck.MAX_LOOK / 2 ** 20)


# ---- 2: cards_not_read ---------------------------------------------------------------------------------------------------
def test_a_week_in_which_no_signed_card_was_read_is_not_green():
    """Before this version a card the program failed on ended the look (red at the end of the census job). Now each such
    card is counted in cards_not_read and the look ends with 0, whatever the count: a week in which every signed card fails
    (a change in census.py or readings.py, an exception type nobody foresaw) writes a look with no card in it, the step is
    green, keep-keys accepts it and stamps it, and a second look of that day can no longer replace it ("stays as it is").
    Nothing in the look step or in the workflow says ::warning:: or ::error:: for cards that were not read, and the count
    of cards left out for room (MAX_ROWS) is the same number, so a week crowded out cannot be told from a week of errors.
    A week in which signed cards were not read should not pass as a good week without a word."""
    keep = ck.row_of
    ck.row_of = lambda *a: [][0]                           # every card raises, as a change in a library could make it
    try:
        out = os.path.join(tmp("n4-none-"), "out")
        code, said, err = base.week(out, "2027-01-04", {CARD: GENUINE, HOST + "/two/agent-card.json": GENUINE}, {JWKS: {"keys": [A[1]]}})
    finally:
        ck.row_of = keep
    path = os.path.join(out, "2027-01-04.json")
    if not os.path.exists(path):      # since the fourth version: the job is red, and the next run of the day can look again
        return code != 0, "look exit %s and no file" % code
    d = json.load(open(path, encoding="utf-8"))
    log = os.path.join(tmp("n4-none-log-"), "log")
    acode, asaid, _ = base.quiet("accept", path, "--sha256", hashlib.sha256(open(path, "rb").read()).hexdigest(), "--log", log)
    out2 = os.path.join(tmp("n4-none2-"), "out")
    base.week(out2, "2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    p2 = os.path.join(out2, "2027-01-04.json")
    rcode, rsaid, _ = base.quiet("accept", p2, "--sha256", hashlib.sha256(open(p2, "rb").read()).hexdigest(), "--log", log)
    loud = code != 0 or any(x.lstrip().startswith(("::warning", "::error")) for x in (said + err).split("\n"))
    return loud, "look exit %s, cards %d, cards_not_read %d, warning or error printed: %s; accept exit %s; the good look of the same day after it: exit %s %s" % (
        code, len(d["cards"]), d["cards_not_read"], "yes" if loud else "no", acode, rcode, rsaid.strip()[:60])


# ---- 3: state() with the places up to each look -------------------------------------------------------------------------
def old_state():
    """state() as it was in the second version"""
    def state(seen, t, at, window):
        places = {a for _, keys, _ in seen if t in keys for a in keys[t]["served_at"]}
        known = [(w, t in keys) for w, keys, silent in seen if t in keys or not places & silent]      # an address that served the key and does not answer cannot say that it is gone
        if not any(there for _, there in known):
            return "never_seen"
        before, after = [x for x in known if x[0] <= at], [x for x in known if x[0] > at]
        if not any(there for _, there in before):
            return "served_later"
        if not before[-1][1]:
            return "served_before"
        far = datetime.timedelta(days=window)
        if after and not after[0][1]:
            return "changed_around_then"
        if after:
            return "served_then" if at - before[-1][0] <= far or after[0][0] - at <= far else "nobody_looked"
        return "served_then" if at - before[-1][0] <= far else "served_before"
    return state


def histories(n_looks, addresses=("A", "B")):
    """every history of n_looks weekly looks at a card with these key addresses: each address is silent (0), answers
    without the key (1), or answers with it (2)"""
    t0 = datetime.datetime(2027, 1, 4, 22, 45, tzinfo=datetime.timezone.utc)
    for states in itertools.product(range(3), repeat=n_looks * len(addresses)):
        seen = []
        for i in range(n_looks):
            s = dict(zip(addresses, states[i * len(addresses):(i + 1) * len(addresses)]))
            at = [a for a in addresses if s[a] == 2]
            keys = {"T": {"served_at": at}} if at else {}
            seen.append((t0 + datetime.timedelta(days=7 * i), keys, {a for a in addresses if s[a] == 0}))
        yield seen


def test_places_up_to_each_look_never_turn_a_no_into_a_yes():
    """(expected closed) The places of a key are now those of the looks up to each look, not of every look. Every
    history of 1 to 4 weekly looks over two key addresses (3 states each: 6 + 81 + 729 + 6561 + ... histories), asked at
    every day from 3 days before the first look to 10 days after the last, under the old state() and the new: a yes
    (served_then) of the new where the old said no would be a hole that the change opened. The other way round (new no,
    old yes) is counted and shown: those are the histories of N2 hole 7 and their mirror, the same bytes on file."""
    old = old_state()
    asked = new_yes_old_no = new_no_old_yes = later_unsays = 0
    for n in range(1, 5):
        for seen in histories(n):
            first, last = seen[0][0], seen[-1][0]
            day = first - datetime.timedelta(days=3)
            while day <= last + datetime.timedelta(days=10):
                a, b = ck.state(seen, "T", day, 8) == "served_then", old(seen, "T", day, 8) == "served_then"
                asked += 1
                new_yes_old_no += a and not b
                new_no_old_yes += b and not a
                if n < 4 and day < last:            # a later look appended: what was said of a day before the last look stays
                    for extra in histories(1):
                        w = last + datetime.timedelta(days=7)
                        longer = seen + [(w, extra[0][1], extra[0][2])]
                        places, known = set(), []
                        for w0, keys, silent in seen:
                            if "T" in keys:
                                places |= set(keys["T"]["served_at"])
                            if "T" in keys or not places & silent:
                                known.append(w0)
                        if any(w0 > day for w0 in known) and (ck.state(longer, "T", day, 8) == "served_then") != a:
                            later_unsays += 1
                day += datetime.timedelta(days=1)
    return new_yes_old_no == 0 and later_unsays == 0, "%d questions; new yes where old no: %d; new no where old yes: %d; a later look changing an answer that a known later look had settled: %d" % (
        asked, new_yes_old_no, new_no_old_yes, later_unsays)


def main():
    for fn in (test_one_card_cannot_hold_the_look_past_the_job,
               test_the_look_never_writes_more_than_accept_takes,
               test_a_week_in_which_no_signed_card_was_read_is_not_green,
               test_places_up_to_each_look_never_turn_a_no_into_a_yes):
        test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP")))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 0


if __name__ == "__main__":
    sys.exit(main())
