#!/usr/bin/env python3
"""Fourteen holes that our reviewers found in the first version of card_keys.py and its workflow on 30 December 2026, before
it was used. Each test says what should hold, and all of them failed on that version. Offline; keys are made on the spot.

    python3 card_keys_attack_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import traceback

RUN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(RUN, "tools", "tsunagi", "card_keys"))
import card_keys as ck          # noqa: E402
import card_keys_test as base   # noqa: E402  (make_key, signed, week and quiet of the existing test)
import census                   # noqa: E402
import make_cards as mk         # noqa: E402
import readings                 # noqa: E402

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
HOST = "https://agent.example"
CARD = HOST + "/.well-known/agent-card.json"
JWKS = HOST + "/.well-known/jwks.json"
RESULTS = []
ck.now = lambda: ck.when("2027-12-31T00:00:00Z")      # the looks of these tests are of 2027


class Setup(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Setup(what)


def test(fn):
    try:
        closed, note = fn()
        mark = "ok   " if closed else "NG   "
    except Setup as e:
        mark, note = "SETUP", str(e)
    except Exception:
        mark, note = "NG   ", "exception: " + traceback.format_exc().strip().splitlines()[-1]
    RESULTS.append(mark.strip())
    print("%s %s  [%s]" % (mark, fn.__name__, note))


def pub(key, kid=None):
    j = {k: v for k, v in key[1].items() if k != "d"}
    if kid:
        j["kid"] = kid
    return j


def tmp(prefix):
    return tempfile.mkdtemp(prefix=prefix)


def kept_card(body):
    p = os.path.join(tmp("ak-card-"), "card.json")
    with open(p, "wb") as f:
        f.write(body)
    return p


def check(card_path, address, at, log):
    return base.quiet("check", card_path, address, "--at", at, "--log", log)


def accept(path, log):
    return base.quiet("accept", path, "--sha256", hashlib.sha256(open(path, "rb").read()).hexdigest(), "--log", log)


def a_look(day, cards, sets):
    """the bytes of one look that card_keys.py look writes, and its parsed form"""
    log = os.path.join(tmp("ak-look-"), "log")
    code, said, err = base.week(log, day, cards, sets)
    need(code == 0, "look did not end well: %s %s" % (said, err))
    body = open(os.path.join(log, day + ".json"), "rb").read()
    return body, json.loads(body)


def write(doc_or_bytes, name="look.json"):
    p = os.path.join(tmp("ak-src-"), name)
    if isinstance(doc_or_bytes, bytes):
        with open(p, "wb") as f:
            f.write(doc_or_bytes)
    else:
        census.save(p, doc_or_bytes)
    return p


def signed_two(first, first_head, second, second_head, name="Card"):
    """a card with two signature entries, each naming its own key address"""
    c = mk.minimal()
    c["name"] = name
    payload = b64(mk.canonical(readings.SDKS["go"](c)))
    entries = []
    for key, head in ((first, first_head), (second, second_head)):
        p = b64(json.dumps(dict({"alg": "ES256", "typ": "JOSE"}, **head)).encode())
        entries.append({"protected": p, "signature": b64(key[0]((p + "." + payload).encode()))})
    c["signatures"] = entries
    return json.dumps(c).encode()


A, B, O = base.make_key("k1"), base.make_key("k2"), base.make_key("k3")
GENUINE = base.signed(A, "k1")


# ---- 3: check says yes where it should not ---------------------------------------------------------------------------
def test_gap_between_two_looks_is_not_served_then():
    """The key was seen on 4 January and on 5 April; the card was in no look in between (off the lists, or not answering,
    or unsigned for those weeks). Asked for 15 February, 42 days after the last look that saw it, the answer must not be yes:
    nothing was seen for 13 weeks. Today: served_then, exit 0 (the eight-day window is applied only after the last look)."""
    log = os.path.join(tmp("ak-gap-"), "log")
    base.week(log, "2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    for d in ("2027-01-11", "2027-01-18", "2027-02-01", "2027-03-01"):        # weeks in which other cards were looked at, not this one
        base.week(log, d, {HOST + "/other": base.signed(O, "k3")}, {JWKS: {"keys": [O[1]]}})
    base.week(log, "2027-04-05", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    p = kept_card(GENUINE)
    need(check(p, CARD, "2027-01-05T00:00:00Z", log)[0] == 0, "the day after a look should be yes")
    code, said, _ = check(p, CARD, "2027-02-15T00:00:00Z", log)
    return code != 0, "exit %s: %s" % (code, said.strip().split("  ")[0])


def test_key_gone_at_its_own_address_counts_when_another_address_is_silent():
    """The card names two key addresses. On 11 January the address that served key k1 answers without it, and the other
    address does not answer. That look says k1 was gone; asked for 12 January the answer must not be yes. Today the whole
    look is set aside (answered is judged per card, not per key address) and the 8-day window from 4 January says yes."""
    log = os.path.join(tmp("ak-whole-"), "log")
    j1, j2 = HOST + "/keys-one", HOST + "/keys-two"
    card = signed_two(A, {"kid": "k1", "jku": j1}, O, {"kid": "k3", "jku": j2})
    base.week(log, "2027-01-04", {CARD: card}, {j1: {"keys": [A[1]]}, j2: {"keys": [O[1]]}})
    base.week(log, "2027-01-11", {CARD: card}, {j1: {"keys": [B[1]]}, j2: None})
    p = kept_card(card)
    need(check(p, CARD, "2027-01-05T00:00:00Z", log)[0] == 0, "the day after the first look should be yes")
    code, said, _ = check(p, CARD, "2027-01-12T00:00:00Z", log)
    mine = [x for x in said.splitlines() if ck.thumbprint(ck.public_part(A[1])) in x]      # the card's other key is served at the silent address, so that one may still be yes
    return len(mine) == 1 and mine[0].startswith("no    served_before"), "exit %s: %s" % (code, " / ".join(x.split("  ")[0] for x in said.strip().splitlines()))


def test_a_key_beside_that_never_held_and_was_never_named_is_not_yes():
    """The key address serves k1 (the card's) and k2 beside it (another tenant of the same key set, or another use). The
    card at the address is signed with k1 and names kid k1; the look itself writes that only k1 holds. A card signed with
    k2, kid k2, checked as the card of this address, must not be yes. Today: served_then, exit 0 (check takes every key
    the address served, ignores the kid and the holds the look wrote)."""
    log = os.path.join(tmp("ak-beside-"), "log")
    base.week(log, "2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [pub(A, "k1"), pub(B, "k2")]}})
    row = json.load(open(os.path.join(log, "2027-01-04.json"), encoding="utf-8"))["cards"][0]
    need({k["thumbprint"]: bool(k["holds"]) for k in row["keys"]} == {ck.thumbprint(ck.public_part(A[1])): True, ck.thumbprint(ck.public_part(B[1])): False}, "the look should say k1 holds and k2 does not")
    other = kept_card(base.signed(B, "k2"))
    code, said, _ = check(other, CARD, "2027-01-05T00:00:00Z", log)
    return code != 0, "exit %s: %s" % (code, said.strip().split("  ")[0])


# ---- 4: accept --------------------------------------------------------------------------------------------------------
def _good_log():
    """a kept log that accept made, with one good look of 4 January, and a kept card that check says yes to"""
    first, _ = a_look("2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    kept = os.path.join(tmp("ak-kept-"), "log")
    need(accept(write(first), kept)[0] == 0, "the good look should be kept")
    p = kept_card(GENUINE)
    need(check(p, CARD, "2027-01-05T00:00:00Z", kept)[0] == 0, "the good card should be yes before")
    return kept, p


def _after_poison(kept, p, body):
    code_a = accept(write(body), kept)[0]
    code_c, said, err = check(p, CARD, "2027-01-05T00:00:00Z", kept)
    return code_c == 0, "accept exit %s, files %s; then check of a good card exit %s %s" % (code_a, sorted(os.listdir(kept)), code_c, (said + err).strip()[:90])


def test_accept_refuses_a_day_that_does_not_exist():
    """A look of 30 February passes the form (the time is a pattern, not a date), is kept, and from then on every check on
    the log answers 2 (could not read the question), for every card. accept must refuse it, or check must still answer."""
    kept, p = _good_log()
    _, doc = a_look("2027-01-11", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    doc["at"] = "2027-02-30T22:45:00Z"
    return _after_poison(kept, p, json.dumps(doc, indent=1).encode())


def test_accept_refuses_a_look_not_in_utf8():
    """json.loads of bytes reads UTF-16 too; accept keeps the UTF-16 bytes, the reader opens them as UTF-8, and every check
    on the log answers 2."""
    kept, p = _good_log()
    _, doc = a_look("2027-01-11", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    return _after_poison(kept, p, json.dumps(doc, indent=1).encode("utf-16"))


def test_accept_refuses_digits_that_are_not_ascii():
    """\\d in the time pattern takes full-width digits. accept keeps the look under a second file name for a day that is on
    file already (the one-look-a-day rule is passed), and every check on the log answers 2."""
    kept, p = _good_log()
    _, doc = a_look("2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    doc["at"] = "２０２７-０１-０４T23:00:00Z"
    return _after_poison(kept, p, json.dumps(doc, indent=1, ensure_ascii=False).encode())


def test_accept_refuses_a_look_older_than_the_last_one_kept():
    """With the look of 11 January on file, a look of 4 January is kept as well (a day filled in afterwards). accept must
    keep looks in the order of their days."""
    later, _ = a_look("2027-01-11", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    earlier, _ = a_look("2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    kept = os.path.join(tmp("ak-kept-"), "log")
    need(accept(write(later), kept)[0] == 0, "the look of 11 January should be kept")
    code = accept(write(earlier), kept)[0]
    return code != 0 and sorted(os.listdir(kept)) == ["2027-01-11.json"], "accept exit %s, files %s" % (code, sorted(os.listdir(kept)))


def test_a_look_from_the_far_future_does_not_make_yes():
    """A look dated 2099 that holds the key is kept, and from then on check says served_then for any time between the last
    real look and 2099 (the eight-day window never applies, because a later look exists). Asked for 1 June 2027, five
    months after the only real look, the answer must not be yes."""
    kept, p = _good_log()
    future, _ = a_look("2099-01-05", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    code_a = accept(write(future), kept)[0]
    code, said, _ = check(p, CARD, "2027-06-01T00:00:00Z", kept)
    return code != 0, "accept exit %s, files %s; check of 2027-06-01 exit %s %s" % (code_a, sorted(os.listdir(kept)), code, said.strip().split("  ")[0])


def test_accept_refuses_a_member_named_twice():
    """accept checks the parsed form, where the last of two members with one name wins, and then writes the bytes. A first
    "cards" holding an address and a private member, followed by the real "cards", passes, and the address and the private
    member are on file. accept must refuse bytes with a member named twice (or write what it checked)."""
    _, doc = a_look("2027-01-04", {CARD: GENUINE}, {JWKS: {"keys": [A[1]]}})
    hidden = [{"url": CARD, "name": "Secret name", "jwk": dict(A[1], d="UFJJVkFURV9ISURERU5fRDAwMQ")}]
    head = ", ".join("%s: %s" % (json.dumps(k), json.dumps(doc[k])) for k in ("kind", "at", "observer", "addresses_asked"))
    body = ("{%s, \"cards\": %s, \"cards\": %s}\n" % (head, json.dumps(hidden), json.dumps(doc["cards"]))).encode()
    kept = os.path.join(tmp("ak-kept-"), "log")
    code = accept(write(body), kept)[0]
    stored = open(os.path.join(kept, "2027-01-04.json"), encoding="utf-8").read() if os.path.exists(os.path.join(kept, "2027-01-04.json")) else ""
    found = [x for x in ("UFJJVkFURV9ISURERU5fRDAwMQ", "agent.example", "Secret name") if x in stored]
    return code != 0 and not stored, "accept exit %s; on file: %s" % (code, found or "nothing")


def test_accept_refuses_a_look_far_bigger_than_a_look_can_be():
    """One card, one key address, 9000 keys of 2048 characters each: about 21 MiB, kept as it is. The only bound is the
    32 MiB read. Chosen line for this test (no line is written anywhere): 16 MiB, or 200 keys per key address of a card
    plus one per card, whichever comes first."""
    rows = []
    for i in range(9000):
        n = b64(hashlib.sha256(b"%d" % i).digest() * 48)                  # 1536 bytes, 2048 characters; made up, not a key
        jwk = {"e": "AQAB", "kty": "RSA", "n": n}
        rows.append({"thumbprint": ck.thumbprint(jwk), "jwk": jwk, "holds": []})
    doc = {"kind": ck.KIND, "at": "2027-01-04T22:45:00Z", "observer": "GitHub Actions, local", "addresses_asked": 1,
           "cards": [{"card": ck.name_of(CARD), "card_sha256": "0" * 64, "key_addresses": [{"address_sha256": ck.name_of(JWKS), "answered": True}], "keys": rows}]}
    p = write(json.dumps(doc).encode())
    size = os.path.getsize(p)
    kept = os.path.join(tmp("ak-kept-"), "log")
    code = accept(p, kept)[0]
    return code != 0, "%.1f MiB, accept exit %s, files %s" % (size / 2 ** 20, code, sorted(os.listdir(kept)) if os.path.isdir(kept) else [])


# ---- 5: one card stops the week's look (the step before any SDK runs) ------------------------------------------------
def _week_with(bad_cards, bad_sets):
    log = os.path.join(tmp("ak-week-"), "log")
    cards = dict({CARD: GENUINE}, **bad_cards)
    sets = dict({JWKS: {"keys": [A[1]]}}, **bad_sets)
    try:
        code, said, err = base.week(log, "2027-01-04", cards, sets)
    except Exception as e:
        code, said, err = "exception", "", "%s: %s" % (type(e).__name__, e)
    rows = json.load(open(os.path.join(log, "2027-01-04.json"), encoding="utf-8"))["cards"] if os.path.exists(os.path.join(log, "2027-01-04.json")) else []
    ok = any(r["card"] == ck.name_of(CARD) for r in rows)
    return ok, "look %s %s; the good card %s" % (code, (said + err).strip()[:80], "on file" if ok else "not on file, nor any other")


def test_one_signature_without_protected_does_not_stop_the_week():
    """Any card in the registry with a signature entry that has no "protected", at a host whose jwks.json serves a key, makes
    holds_with raise KeyError: look exits 2 and writes nothing for anybody that week."""
    evil = mk.minimal()
    evil["signatures"] = [{"signature": "AAAA"}]
    return _week_with({"https://evil.example/.well-known/agent-card.json": json.dumps(evil).encode()},
                      {"https://evil.example/.well-known/jwks.json": {"keys": [O[1]]}})


def test_a_pem_on_a_curve_nobody_reads_does_not_stop_the_week():
    """A key address that answers {kid: PEM} with an EC key on secp112r1: load_pem_public_key raises UnsupportedAlgorithm,
    which public_part and main do not catch. look ends in a traceback and writes nothing for anybody that week."""
    oid_ec, oid_c = bytes.fromhex("06072a8648ce3d0201"), bytes.fromhex("06052b81040006")
    alg = b"\x30" + bytes([len(oid_ec + oid_c)]) + oid_ec + oid_c
    pt = b"\x04" + b"\x01" * 28
    bits = b"\x03" + bytes([len(pt) + 1]) + b"\x00" + pt
    der = b"\x30" + bytes([len(alg + bits)]) + alg + bits
    pem = "-----BEGIN PUBLIC KEY-----\n" + base64.b64encode(der).decode() + "\n-----END PUBLIC KEY-----\n"
    evil = base.signed(O, "k9", {"jku": "https://evil.example/keys"})
    return _week_with({"https://evil.example/.well-known/agent-card.json": evil}, {"https://evil.example/keys": {"k9": pem}})


# ---- 5: the workflow (read, not run) ---------------------------------------------------------------------------------
YML = os.path.join(RUN, ".github", "workflows", "tsunagi-card-census.yml")


def _jobs():
    text = open(YML, encoding="utf-8").read()
    parts = re.split(r"\n  (?=[A-Za-z0-9_-]+:\n)", text.split("\njobs:\n", 1)[1])
    return {p.split(":", 1)[0].strip(): p for p in parts if p.strip()}


def test_keep_keys_keeps_only_a_look_made_by_mains_code():
    """keep-keys checks out main and writes to main, but the look and its digest come from whatever ref the run was started
    on (workflow_dispatch can start it on any branch, as the trial branch of 30 December did). Its condition must require
    the run to be on main. It does not name the ref."""
    jobs = _jobs()
    need("keep-keys" in jobs, "no keep-keys job")
    cond = re.search(r"\n    if: (.*)", jobs["keep-keys"])
    need(cond is not None, "keep-keys has no if")
    return "refs/heads/main" in cond.group(1), "if: " + cond.group(1)


def test_no_sdk_code_runs_as_the_user_who_holds_the_digest():
    """The digest that keep-keys trusts is an output of the job that later runs the four SDKs' code (census.py ask), on the
    same machine, as a user with sudo. Taking the digest before the SDKs run protects the file only while the runner itself
    is not touched. Since the cards may not leave the machine (they hold names, and an artifact of a public repository is
    public), the SDKs run there as a user of their own instead: every step that starts one goes through sdk_stage.sh, the
    look is written down before, and keep-keys runs only when it is the same after and nothing of that user is left."""
    jobs = _jobs()
    census, keep = jobs["census"], jobs["keep-keys"]
    lines = [x for x in census.split("\n") if not x.strip().startswith("#")]
    direct = [x.strip() for x in lines if re.search(r"census\.py (ask|prepare)|measure\.py|run_board\.py", x)]
    order = [census.find(x) for x in ("card_keys.py look", "before.sha256", "sdk_stage.sh init", "sdk_stage.sh prepare", "sdk_stage.sh cards", "sdk_stage.sh ask", "sdk_stage.sh end", "-c before.sha256", "clean=yes")]
    ok = not direct and -1 not in order and order == sorted(order) and "sdk_clean: ${{ steps.after.outputs.clean }}" in census and "needs.census.outputs.sdk_clean == 'yes'" in keep
    return ok, "an SDK started as the runner: %s; the steps in their order: %s" % (direct, order == sorted(order) and -1 not in order)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP")))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 0


if __name__ == "__main__":
    sys.exit(main())
