#!/usr/bin/env python3
"""Seven holes that our reviewers found in the second version of card_keys.py and in answers_in.py on 30 December 2026, before
either was used, and two attempts that found none. Each test says what should hold. Offline; keys are made on the spot, and
no SDK code runs.

    python3 card_keys_attack2_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import base64
import hashlib
import io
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
import make_cards as mk         # noqa: E402
import readings                 # noqa: E402
import answers_in as ai         # noqa: E402
import measure                  # noqa: E402

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
HOST = "https://agent.example"
CARD = HOST + "/.well-known/agent-card.json"
JWKS = HOST + "/.well-known/jwks.json"
RESULTS = []
ck.now = lambda: ck.when("2027-12-31T00:00:00Z")      # the looks of these tests are of 2027, as in the existing tests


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


def accept(path, log):
    return base.quiet("accept", path, "--sha256", hashlib.sha256(open(path, "rb").read()).hexdigest(), "--log", log)


def entry(head, signature):
    return {"protected": b64(json.dumps(head).encode()), "signature": signature}


def card_with(entries, name="Card", loose=None):
    c = mk.minimal()
    c["name"] = name
    c["signatures"] = entries
    if loose is not None:
        c["signatures"][0]["header"] = loose
    return json.dumps(c).encode()


A, B, O = base.make_key("k1"), base.make_key("k2"), base.make_key("k3")
GENUINE = base.signed(A, "k1")


def good_card_on_file(log, day):
    """the genuine card of CARD, looked at on that day, says yes the day after"""
    p = os.path.join(tmp("ak2-card-"), "card.json")
    with open(p, "wb") as f:
        f.write(GENUINE)
    code, said, _ = base.quiet("check", p, CARD, "--at", day + "T23:00:00Z", "--log", log)
    return code == 0, said.strip().split("  ")[0]


# ---- 4: card_keys.py, the second time --------------------------------------------------------------------------------
def test_a_key_address_with_half_a_surrogate_does_not_stop_the_week():
    """A listed card names, in its protected header, a jku with a lone surrogate (\\udc80, valid JSON). census.py fetch asks
    for it and gets nothing (the address cannot be encoded), so keys.json holds it with null. card_keys.py look then takes
    name_of() of that address, str.encode('utf-8') raises UnicodeEncodeError, and the look of the whole week ends with exit
    2 (in the workflow: no digest, no keys kept for anyone that week). It should not."""
    bad_addr = HOST + "/keys/\udc80"
    bad = card_with([entry({"alg": "ES256", "kid": "k9", "jku": bad_addr}, b64(b"\0" * 64))], name="Bad")
    log = os.path.join(tmp("ak2-sur-"), "log")
    code, said, err = base.week(log, "2027-01-04", {CARD: GENUINE, HOST + "/bad/agent-card.json": bad},
                                {JWKS: {"keys": [A[1]]}, bad_addr: None})
    on_file = os.path.exists(os.path.join(log, "2027-01-04.json"))
    good = good_card_on_file(log, "2027-01-04") if on_file else (False, "no look on file")
    return code == 0 and on_file and good[0], "look exit %s %s%s; the good card: %s" % (code, said.strip()[:80], err.strip()[:120], good[1])


def big_rsa_pem(bits):
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import rsa
    n = (1 << (bits - 1)) | (int.from_bytes(hashlib.sha512(b"n2").digest() * (bits // 512), "big") % (1 << (bits - 1))) | 1
    k = rsa.RSAPublicNumbers(65537, n).public_key()
    return k.public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo).decode()


def test_a_long_rsa_key_served_as_pem_does_not_lose_the_week():
    """A listed card's key address serves {kid: PEM} with an RSA public key of 16384 bits. public_part() reads the PEM and
    returns a JWK whose n has 2731 characters. look writes it down; accept, through well_formed(), runs public_part() on the
    JWK, where a member may have 2048 characters at most, gets None, and refuses the whole look ("not a look: a key that is
    not the one of its thumbprint"). One host loses the week for every card. The look that look() writes must be one that
    accept() takes."""
    pem = big_rsa_pem(16384)
    j2 = HOST + "/big/jwks.json"
    bad = card_with([entry({"alg": "RS256", "kid": "big", "jku": j2}, b64(b"\0" * 64))], name="Big")
    out = os.path.join(tmp("ak2-big-"), "out")
    code, said, err = base.week(out, "2027-01-04", {CARD: GENUINE, HOST + "/big/agent-card.json": bad},
                                {JWKS: {"keys": [A[1]]}, j2: {"big": pem}})
    need(code == 0, "look did not end well: %s %s" % (said, err))
    path = os.path.join(out, "2027-01-04.json")
    longest = max(len(v) for r in json.load(open(path, encoding="utf-8"))["cards"] for k in r["keys"] for v in k["jwk"].values())
    log = os.path.join(tmp("ak2-biglog-"), "log")
    acode, asaid, aerr = accept(path, log)
    good = good_card_on_file(log, "2027-01-04") if acode == 0 else (False, "nothing on file")
    return acode == 0 and good[0], "longest member in the look %d chars; accept exit %s %s; the good card: %s" % (longest, acode, (asaid + aerr).strip()[:110], good[1])


def test_many_listed_cards_on_one_large_key_set_do_not_lose_the_week():
    """41 listed cards (one host can list them) each name the same key address, which serves 200 RSA JWKs whose n has 2048
    characters (each within public_part's limits, and 200 is MAX_KEYS). look writes every key under every card: 41 x 200
    keys of about 2.1 KB, more than MAX_LOOK (16 MiB). accept refuses "bigger than a look can be", and the week is lost for
    every card. look() should not write a look that accept() refuses (cut, or leave such a card out, and say so)."""
    from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: F401
    keys = []
    for i in range(200):
        n = (1 << 12287) | (int.from_bytes(hashlib.sha512(b"m%d" % i).digest() * 24, "big") % (1 << 12287)) | 1
        keys.append({"kty": "RSA", "e": "AQAB", "n": b64(n.to_bytes(1536, "big")), "kid": "m%d" % i})
    need(all(len(k["n"]) == 2048 for k in keys), "n is not 2048 characters")
    j3 = "https://many.example/jwks.json"
    cards = {CARD: GENUINE}
    for i in range(41):
        cards["https://many.example/a%02d/agent-card.json" % i] = card_with([entry({"alg": "RS256", "kid": "x", "jku": j3}, 5)], name="M%d" % i)
    out = os.path.join(tmp("ak2-many-"), "out")
    code, said, err = base.week(out, "2027-01-04", cards, {JWKS: {"keys": [A[1]]}, j3: {"keys": keys}})
    need(code == 0, "look did not end well: %s %s" % (said, err))
    path = os.path.join(out, "2027-01-04.json")
    size = os.path.getsize(path)
    log = os.path.join(tmp("ak2-manylog-"), "log")
    acode, asaid, aerr = accept(path, log)
    good = good_card_on_file(log, "2027-01-04") if acode == 0 else (False, "nothing on file")
    return acode == 0 and good[0], "look %.1f MiB; accept exit %s %s; the good card: %s" % (size / 2 ** 20, acode, (asaid + aerr).strip()[:80], good[1])


def test_a_key_served_later_at_a_silent_address_does_not_unsay_an_earlier_look():
    """The card names two key addresses: j1 in its protected header, j2 in its unprotected header. 4 Jan: j1 serves key A
    (the card is signed with it), j2 answers with no key. 18 Jan: j1 answers with key B only (A is gone at the address that
    served it), j2 does not answer. 1 Mar: j1 serves B, and j2, which never served A before, now serves A's public part
    (anyone who holds j2 then can: it is public). Asked for 26 Feb, the look of 18 Jan said A was gone at its own address and
    no look since found it there. If j2 had stayed with no key, or if A came back at j1, the answer is served_before (no).
    Today the places of a key are taken from every look, later ones too, so j2 joins A's places after the fact, the look of
    18 Jan is set aside as silent, and the answer is served_then (exit 0): a later look unsays an earlier one."""
    j1, j2 = HOST + "/keys-one", HOST + "/keys-two"
    c = mk.minimal()
    c["name"] = "Card"
    p = b64(json.dumps({"alg": "ES256", "kid": "k1", "typ": "JOSE", "jku": j1}).encode())
    c["signatures"] = [{"protected": p, "header": {"jku": j2},
                        "signature": b64(A[0]((p + "." + b64(mk.canonical(readings.SDKS["go"](c)))).encode()))}]
    card = json.dumps(c).encode()
    pa = {k: v for k, v in A[1].items() if k != "d"}

    def history(j2_on_mar):
        log = os.path.join(tmp("ak2-late-"), "log")
        kp = os.path.join(tmp("ak2-late-card-"), "card.json")
        with open(kp, "wb") as f:
            f.write(card)
        for d, s in (("2027-01-04", {j1: {"keys": [A[1]]}, j2: {"keys": []}}),
                     ("2027-01-18", {j1: {"keys": [B[1]]}, j2: None}),
                     ("2027-03-01", {j1: {"keys": [B[1]]}, j2: j2_on_mar})):
            code, said, err = base.week(log, d, {CARD: card}, s)
            need(code == 0, "look %s: %s %s" % (d, said, err))
            if d == "2027-01-04":
                need(base.quiet("check", kp, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log)[0] == 0, "the day after the first look should be yes")
        return base.quiet("check", kp, CARD, "--at", "2027-02-26T00:00:00Z", "--log", log)

    plain = history({"keys": []})
    need(plain[0] != 0, "without j2 serving A later the answer should already be no: %s" % plain[1].strip())
    late = history({"keys": [pa]})
    return late[0] != 0, "j2 stays empty: exit %s %s / j2 serves A on 1 Mar: exit %s %s" % (
        plain[0], plain[1].strip().split("  ")[0], late[0], late[1].strip().split("  ")[0])


def test_odd_values_in_signature_entries_and_key_sets_do_not_stop_the_week():
    """(expected closed) Entries whose protected is a number, a list or not base64, whose signature is a list, whose header
    jwk is a string or holds a huge kty, a jku that is a number, and key addresses that answer with a list, a string, a
    number, a JWK of an unknown kty, a JWK whose members are numbers, and a PEM that is no key: look must still end with
    exit 0 and the genuine card on file, and accept must take the look."""
    j = lambda i: "%s/odd%d/jwks.json" % (HOST, i)
    weird = [
        {"protected": 5, "signature": "AA"},
        {"protected": ["x"], "signature": "AA"},
        {"protected": "!!!not base64!!!", "signature": "AA"},
        entry({"alg": "ES256", "jku": j(1)}, ["AA"]),
        entry({"alg": "ES256", "jwk": "a string"}, "AA"),
        entry({"alg": "ES256", "jwk": {"kty": "EC" * 5000}}, "AA"),
        entry({"alg": "ES256", "jku": 12345}, "AA"),
        entry({"alg": "ES256", "jku": j(2)}, "AA"),
        entry({"alg": "ES256", "jku": j(3)}, "AA"),
        entry({"alg": "ES256", "jku": j(4)}, "AA"),
        entry({"alg": "ES256", "jku": j(5)}, "AA"),
        entry({"alg": "ES256", "jku": j(6)}, "AA"),
        entry({"alg": ["ES256"], "kid": "p", "jku": j(7)}, "AA"),
    ]
    bad = card_with(weird, name="Odd")
    sets = {JWKS: {"keys": [A[1]]}, j(1): {"keys": [A[1]]}, j(2): [1, 2], j(3): "a string", j(4): 7,
            j(5): {"keys": [{"kty": "XYZ", "x": "AA"}]}, j(6): {"keys": [{"kty": "EC", "crv": "P-256", "x": 1, "y": 2}]},
            j(7): {"p": "-----BEGIN PUBLIC KEY-----\nnot a key\n-----END PUBLIC KEY-----\n"}}
    out = os.path.join(tmp("ak2-odd-"), "out")
    code, said, err = base.week(out, "2027-01-04", {CARD: GENUINE, HOST + "/odd/agent-card.json": bad}, sets)
    if code != 0:
        return False, "look exit %s %s" % (code, (said + err).strip()[:150])
    log = os.path.join(tmp("ak2-oddlog-"), "log")
    acode, asaid, aerr = accept(os.path.join(out, "2027-01-04.json"), log)
    good = good_card_on_file(log, "2027-01-04") if acode == 0 else (False, "nothing on file")
    return acode == 0 and good[0], "look exit 0 %s; accept exit %s; the good card: %s" % (said.strip()[:70], acode, good[1])


# ---- 3: answers_in.py -------------------------------------------------------------------------------------------------
NAMES = ["N00001-0", "N00002-0", "N00002-1"]


def take(doc_or_bytes, version="python"):
    d = tmp("ak2-ans-")
    ask, out = os.path.join(d, "ask"), os.path.join(d, "out")
    os.makedirs(ask)
    os.makedirs(out)
    fs = os.path.join(d, "foreseen.json")
    census.save(fs, {n: {} for n in NAMES})
    raw = doc_or_bytes if isinstance(doc_or_bytes, bytes) else json.dumps(doc_or_bytes, indent=1).encode()
    with open(os.path.join(ask, "answers_%s.json" % version), "wb") as f:
        f.write(raw)
    so = io.StringIO()
    old, sys.stdout = sys.stdout, so
    try:
        code = ai.main([ask, version, fs, os.path.join(out, "answers_%s.json" % version), "--uid", str(os.getuid())])
    finally:
        sys.stdout = old
    return code, so.getvalue().strip()


def pinned(version):
    return measure.plan(version, "/nowhere")[0], measure.VERSIONS[version][1]


def test_answers_in_refuses_yes_and_no_in_the_form_census_writes_only_when_nothing_was_set_up():
    """census.py ask writes {version, answers} (no repo, commit or time) only when there is no SDK to ask (--impl without
    .git, report None), and then every answer is '-'. answers_in.py takes that form with y and n in it: answers with no
    commit to say what answered them, counted in the week's numbers. A file census.py never writes should be refused."""
    need(take({"version": "python", "answers": {n: "-" for n in NAMES}})[0] == 0, "the form census.py writes should be taken")
    code, said = take({"version": "python", "answers": {"N00001-0": "y", "N00002-0": "y", "N00002-1": "n"}})
    return code != 0, "exit %s: %s" % (code, said)


def test_answers_in_refuses_another_repository_than_the_one_measure_names():
    """The where of an answers file: answers_in.py checks the commit against measure.py, but takes any address of the form
    https://github.com/A/B as the repository. The SDK's code (which can write census.py in its own copy, $REPO) can so put
    up to about 200 characters of its choosing into counts.json (doc["sdks"]), a public artifact, every week: a way out for
    what a card says, after the cards were handed over with no network. The repository should be the one measure.py names."""
    repo, commit = pinned("python")
    need(take({"version": "python", "repo": repo, "commit": commit, "measured_at": "2027-01-04T22:50:00Z", "answers": {n: "y" for n in NAMES}})[0] == 0, "the pinned where should be taken")
    code, said = take({"version": "python", "repo": "https://github.com/someone-else/what.a.card.says.N00001", "commit": commit,
                       "measured_at": "2027-01-04T22:50:00Z", "answers": {n: "y" for n in NAMES}})
    return code != 0, "exit %s: %s" % (code, said)


def test_answers_in_refuses_a_time_that_is_no_time():
    """measured_at is checked by its form alone: 9999-99-99T99:99:99Z is taken and goes into counts.json. census.py writes it
    with time.strftime, so it is always a time of the calendar; anything else should be refused (and it is 14 free digits a
    week for each SDK into a public artifact)."""
    repo, commit = pinned("python")
    code, said = take({"version": "python", "repo": repo, "commit": commit, "measured_at": "9999-99-99T99:99:99Z", "answers": {n: "n" for n in NAMES}})
    return code != 0, "exit %s: %s" % (code, said)


def test_answers_in_takes_odd_json_only_as_values():
    """(expected closed) Escapes for the answers and the names (\\u0079, N\\u00300001-0), a number of 5000 digits, nesting
    100000 deep, a file with no read permission, CR LF and tabs as white space: each is refused, or taken and written
    again as plain values (never copied as bytes)."""
    repo, commit = pinned("python")
    where = '"version": "python", "repo": "%s", "commit": "%s", "measured_at": "2027-01-04T22:50:00Z"' % (repo, commit)
    bad = []
    code, said = take(('{%s, "answers": {"N\\u00300001-0": "\\u0079", "N00002-0": "n", "N00002-1": "?"}}' % where).encode())
    if code != 0:
        bad.append("escapes refused: " + said)
    for name, raw in (("5000 digits", ('{%s, "answers": {}, "x": %s}' % (where, "9" * 5000)).encode()),
                      ("deep", b"[" * 100000 + b"]" * 100000)):
        c, said = take(raw)
        if c == 0:
            bad.append(name + " taken")
    d = tmp("ak2-perm-")
    ask = os.path.join(d, "ask")
    os.makedirs(ask)
    fs = os.path.join(d, "foreseen.json")
    census.save(fs, {n: {} for n in NAMES})
    f = os.path.join(ask, "answers_python.json")
    with open(f, "w", encoding="utf-8", newline="\n") as h:
        h.write('{"version": "python", "answers": {"N00001-0": "-", "N00002-0": "-", "N00002-1": "-"}}')
    os.chmod(f, 0)
    so = io.StringIO()
    old, sys.stdout = sys.stdout, so
    try:
        c = ai.main([ask, "python", fs, os.path.join(d, "out.json"), "--uid", str(os.getuid())])
    finally:
        sys.stdout = old
    if c == 0 and os.getuid() != 0:
        bad.append("a file with no read permission taken")
    code, said = take(('{\r\n\t%s,\r\n "answers": {"N00001-0": "y", "N00002-0": "n", "N00002-1": "?"}}' % where).encode())
    return not bad and code == 0, "odd but harmless forms taken and written again; %s" % (bad or "nothing else taken")


def main():
    for fn in (test_a_key_address_with_half_a_surrogate_does_not_stop_the_week,
               test_a_long_rsa_key_served_as_pem_does_not_lose_the_week,
               test_many_listed_cards_on_one_large_key_set_do_not_lose_the_week,
               test_a_key_served_later_at_a_silent_address_does_not_unsay_an_earlier_look,
               test_odd_values_in_signature_entries_and_key_sets_do_not_stop_the_week,
               test_answers_in_refuses_yes_and_no_in_the_form_census_writes_only_when_nothing_was_set_up,
               test_answers_in_refuses_another_repository_than_the_one_measure_names,
               test_answers_in_refuses_a_time_that_is_no_time,
               test_answers_in_takes_odd_json_only_as_values):
        if os.name == "nt" and fn.__name__.startswith("test_answers_in_"):   # said, counted as NOT RUN, never as ok
            RESULTS.append("NOT RUN")
            print("NOT RUN (Windows) %s  [answers_in.py takes a file only as the SDKs' own Linux user wrote it "
                  "(st_uid, O_NOFOLLOW, dir_fd); Windows has none of these]" % fn.__name__, flush=True)
            continue
        test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP"))
          + (", %d NOT RUN (Windows)" % RESULTS.count("NOT RUN") if "NOT RUN" in RESULTS else ""))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 77 if "NOT RUN" in RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
