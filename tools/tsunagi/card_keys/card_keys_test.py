#!/usr/bin/env python3
"""card_keys.py on cards signed with keys made on the spot. Offline. Needs the Python package cryptography."""
import base64
import contextlib
import datetime
import hashlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import card_keys as ck      # noqa: E402
import census               # noqa: E402  (card_keys put common_form on the path)
import make_cards as mk     # noqa: E402
import readings             # noqa: E402

FAILED = []
ck.now = lambda: ck.when("2027-12-31T00:00:00Z")      # the looks of this test are of 2027
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
HOST = "https://agent.example"
CARD = HOST + "/.well-known/agent-card.json"


def t(name, ok):
    print(("ok   " if ok else "NG   ") + name)
    if not ok:
        FAILED.append(name)


def make_key(kid):
    """(sign, JWK as a host serves it, with one private member served by mistake, PEM)"""
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    k = ec.generate_private_key(ec.SECP256R1())
    n = k.public_key().public_numbers()

    def sign(m):
        a, b = decode_dss_signature(k.sign(m, ec.ECDSA(hashes.SHA256())))
        return a.to_bytes(32, "big") + b.to_bytes(32, "big")
    jwk = {"kty": "EC", "crv": "P-256", "x": b64(n.x.to_bytes(32, "big")), "y": b64(n.y.to_bytes(32, "big")), "kid": kid, "use": "sig", "d": "PRIVATE-BY-MISTAKE"}
    return sign, jwk, k.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo).decode()


def signed(key, kid, head=None, name="Card"):
    c = mk.minimal()
    c["name"] = name
    p = b64(json.dumps(dict({"alg": "ES256", "kid": kid, "typ": "JOSE"}, **(head or {}))).encode())
    c["signatures"] = [{"protected": p, "signature": b64(key[0]((p + "." + b64(mk.canonical(readings.SDKS["go"](c)))).encode()))}]
    return json.dumps(c).encode()


def quiet(*a):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ck.main(list(a))
    return code, out.getvalue(), err.getvalue()


def week(log, day, cards, sets):
    """One look, made from a folder as census.py fetch leaves it. cards: {address: bytes}; sets: {address: document or None}"""
    folder = os.path.join(tempfile.mkdtemp(prefix="card-keys-"), "c")
    os.makedirs(os.path.join(folder, "raw"))
    rows = []
    for i, (u, body) in enumerate(sorted(cards.items())):
        if body is not None:
            with open(os.path.join(folder, "raw", "%05d" % i), "wb") as f:
                f.write(body)
        rows.append({"n": i, "url": u, "why": "", "sha256": hashlib.sha256(body).hexdigest() if body is not None else None, "in": ["registry"]})
    census.save(os.path.join(folder, "index.json"), {"at": day + "T22:45:00Z", "from": "x", "parts": {}, "cards": rows})
    census.save(os.path.join(folder, "keys.json"), sets)
    return quiet("look", folder, "--out", log)


def main():
    log = os.path.join(tempfile.mkdtemp(prefix="card-keys-log-"), "log")
    a, b, other = make_key("k1"), make_key("k2"), make_key("k3")
    jwks, where = HOST + "/.well-known/jwks.json", os.path.join(tempfile.mkdtemp(prefix="card-keys-kept-"), "card.json")
    old, new = signed(a, "k1"), signed(b, "k2")
    unsigned = mk.minimal()
    unsigned["name"] = "Secret name"
    ta, tb = (ck.thumbprint(ck.public_part(k[1])) for k in (a, b))
    code, said, _ = week(log, "2027-01-04", {CARD: old, HOST + "/plain": json.dumps(unsigned).encode(), HOST + "/away": None, HOST + "/text": b"hello"}, {jwks: {"keys": [a[1], other[1], {"kty": "oct", "k": "c2VjcmV0"}, 7]}})
    t("a look ends well and counts signed cards alone", code == 0 and "1 signed cards, 1 with a key that holds, 2 different keys" in said)
    first = open(os.path.join(log, "2027-01-04.json"), encoding="utf-8").read()
    t("no address, no name, no kid, no private member and no secret key is written down", not any(x in first for x in ("agent.example", "Secret name", "PRIVATE", "c2VjcmV0", '"d"', '"Card"', '"kid"', '"k1"')))      # a key's letters may spell k1
    doc = json.loads(first)
    row = doc["cards"][0]
    t("the row is found by the SHA-256 of the address, and the bytes of the card by theirs", row["card"] == hashlib.sha256(CARD.encode()).hexdigest() and row["card_sha256"] == hashlib.sha256(old).hexdigest())
    t("the key that made the signature is told from the one beside it", {k["thumbprint"]: bool(k["holds"]) for k in row["keys"]} == {ta: True, ck.thumbprint(ck.public_part(other[1])): False})
    t("RFC 7638: the example's thumbprint", ck.thumbprint({"e": "AQAB", "kty": "RSA", "n": "0vx7agoebGcQSuuPiLJXZptN9nndrQmbXEps2aiAFbWhM78LhWx4cbbfAAtVT86zwu1RK7aPFFxuhDR1L6tSoc_BJECPebWKRXjBZCiFV4n3oknjhMstn64tZ_2W-5JsGY4Hc5n9yBXArwl93lqt7_RN5w6Cf0h4QyQ5v-65YGjQR0_FDW2QvzqY368QQMicAtaSqzs8KJZgnYb9c7d0zgdAZHzu6qMQvRL5hajrn1n91CbOpbISD08qNLyrdkt-bFTWhAI4vMQFh6WeZu0fM4lFd2NcRwr3XPksINHaQ-G_xBniIqbw0Ls1jF44-csFCur-kEgU8awapJzKnqDKgw"}) == "NzbLsXh8uDCcd-6MNwXF4W_7noWXFZAfHkxZsRGC9Xs")

    # the host changes its key between the looks of 11 and 18 January; on the 25th the key address does not answer; on 1 February the old key is back beside the new one
    week(log, "2027-01-11", {CARD: old}, {jwks: {"keys": [a[1]]}})
    week(log, "2027-01-18", {CARD: new}, {jwks: {"keys": [b[1]]}})
    week(log, "2027-01-25", {CARD: new}, {jwks: None})
    week(log, "2027-02-01", {CARD: new}, {jwks: {"keys": [b[1], a[1]]}})
    seen = ck.looks(log, CARD)
    at = lambda s: ck.when("2027-%sT12:00:00Z" % s)
    ask = lambda k, s: ck.state(seen, k, at(s), 8)
    t("five looks", len(seen) == 5)
    t("the old key: served then, changed around then, gone, and not covered while it was gone", [ask(ta, d) for d in ("01-03", "01-05", "01-12", "01-19", "01-30")] == ["served_later", "served_then", "changed_around_then", "served_before", "served_before"])
    t("the new key: not before its first look; a look without an answer does not end it", [ask(tb, d) for d in ("01-12", "01-19", "01-26", "01-30")] == ["served_later", "served_then", "served_then", "served_then"])
    t("after the last look: eight days", [ask(tb, d) for d in ("02-09", "02-10")] == ["served_then", "served_before"] and ck.state(seen, tb, at("02-09"), 7) == "served_before")
    t("a key no look found", ck.state(seen, "x", at("01-19"), 8) == "never_seen")

    keep = lambda body: open(where, "wb").write(body)
    keep(old)
    code, said, _ = quiet("check", where, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log)
    t("a kept card, checked after the host has changed its key", code == 0 and "ok    served_then  the signature holds with key " + ta in said and "go" in said)
    t("the same card for a time when the key was gone", quiet("check", where, CARD, "--at", "2027-01-20T00:00:00Z", "--log", log)[0] == 1)
    keep(old.replace(b"Card", b"Cord", 1))
    code, said, _ = quiet("check", where, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log)
    t("a changed card: no key on file makes this signature", code == 1 and "none of the keys on file" in said)
    keep(old)
    t("another address, or the same with a letter changed: not on file", all(quiet("check", where, u, "--at", "2027-01-05T00:00:00Z", "--log", log)[0] == 1 for u in (HOST + "/x", CARD.upper())))
    t("a time without a zone, a window below 0, an unsigned card: not understood", all(quiet(*q)[0] == 2 for q in (
        ("check", where, CARD, "--at", "2027-01-05T00:00:00", "--log", log), ("check", where, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log, "--window-days", "-1"), ("keys", CARD, "--at", "2027-01-05", "--log", log))))
    keep(json.dumps(unsigned).encode())
    t("an unsigned card is not a question", quiet("check", where, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log)[0] == 2)
    code, said, _ = quiet("keys", CARD, "--log", log)
    t("the keys on file, with their days and their public parts", code == 0 and ta in said and "2027-01-04, 2027-01-11, 2027-02-01" in said and a[1]["x"] in said and "5 looks" in said)
    t("the keys of one time", quiet("keys", CARD, "--at", "2027-01-19T00:00:00Z", "--log", log)[1].count("served_then") == 1)

    # other ways in which a host names its key
    log2 = os.path.join(tempfile.mkdtemp(prefix="card-keys-log-"), "log")
    week(log2, "2027-01-04", {HOST + "/pem": signed(a, "k1", {"jku": HOST + "/pem-keys"}), HOST + "/own": signed(b, "k2", {"jwk": {k: v for k, v in b[1].items() if k != "d"}}), HOST + "/one": signed(other, "k3", {"jku": HOST + "/one-key"})},
         {HOST + "/pem-keys": {"k1": a[2], "note": "hello"}, jwks: None, HOST + "/one-key": other[1]})
    rows = {r["card"]: [k["thumbprint"] for k in r["keys"] if k["holds"]] for r in json.load(open(os.path.join(log2, "2027-01-04.json"), encoding="utf-8"))["cards"]}
    t("a PEM under its kid, a key inside the card, a key that is not in a set", rows == {ck.name_of(HOST + "/pem"): [ta], ck.name_of(HOST + "/own"): [tb], ck.name_of(HOST + "/one"): [ck.thumbprint(ck.public_part(other[1]))]})
    t("a private member never leaves public_part, and a key with half its members is none", ck.public_part(a[1]) == {k: a[1][k] for k in ("crv", "kty", "x", "y")} and ck.public_part({"kty": "EC", "crv": "P-256", "x": "aa"}) is None and ck.public_part({"kty": "RSA", "n": "a b", "e": "AQAB"}) is None)

    # one card that cannot be read, or that would fill the look, costs its own row
    log4, keep_rows, keep_row_of = os.path.join(tempfile.mkdtemp(prefix="card-keys-log-"), "log"), ck.MAX_ROWS, ck.row_of
    big = {"jwks": {"keys": [make_key("x%d" % i)[1] for i in range(40)]}}
    ck.MAX_ROWS = 9000
    week(log4, "2027-01-04", {CARD: old, HOST + "/big": signed(a, "k1", {"jku": HOST + "/big-keys"})}, {jwks: {"keys": [a[1]]}, HOST + "/big-keys": big["jwks"]})
    d = json.load(open(os.path.join(log4, "2027-01-04.json"), encoding="utf-8"))
    t("the biggest card is the one that finds no room, and the look says so", [r["card"] for r in d["cards"]] == [ck.name_of(CARD)] and d["cards_not_read"] == {"failed": 0, "no_time": 0, "no_room": 1})
    ck.MAX_ROWS = keep_rows
    ck.row_of = lambda address, *x: {}["what this card says"] if address == HOST + "/bad" else keep_row_of(address, *x)
    code, said, _ = week(log4, "2027-01-11", {CARD: old, HOST + "/bad": old}, {jwks: {"keys": [a[1]]}})
    d = json.load(open(os.path.join(log4, "2027-01-11.json"), encoding="utf-8"))
    t("a card this program fails on is counted, and nothing it says is shown", code == 0 and [r["card"] for r in d["cards"]] == [ck.name_of(CARD)] and d["cards_not_read"] == {"failed": 1, "no_time": 0, "no_room": 0} and "KeyError" in said and "::warning::" in said and "what this" not in said)
    code, said, err = week(log4, "2027-01-18", {HOST + "/bad": old}, {jwks: {"keys": [a[1]]}})
    t("a week in which no card could be read has no look, and is red", code == 2 and not os.path.exists(os.path.join(log4, "2027-01-18.json")) and "no look is written" in said + err)
    ck.row_of = keep_row_of
    keep_seconds, ck.CARD_SECONDS = ck.CARD_SECONDS, -1
    code, said, _ = week(log4, "2027-01-18", {CARD: old}, {jwks: {"keys": [a[1]]}})
    d = json.load(open(os.path.join(log4, "2027-01-18.json"), encoding="utf-8"))
    t("a card that takes too long costs its own row", code == 0 and d["cards"] == [] and d["cards_not_read"] == {"failed": 0, "no_time": 1, "no_room": 0} and "::warning::" in said)
    ck.CARD_SECONDS = keep_seconds
    t("an RSA key with an exponent of more than 64 bits is none", ck.public_part({"kty": "RSA", "e": "A" * 12, "n": "AQAB"}) is None and ck.public_part({"kty": "RSA", "e": "A" * 11, "n": "AQAB"}) is not None)
    t("a key of more than 2048 characters is none, as a JWK and as a PEM", ck.public_part({"kty": "RSA", "e": "AQAB", "n": "A" * 2049}) is None and ck.public_part({"kty": "RSA", "e": "AQAB", "n": "A" * 2048}) is not None)

    # an owner who asked to be left out; a week that was not counted; a log somebody changed
    keep_list, ck.LEAVE_OUT = ck.LEAVE_OUT, os.path.join(tempfile.mkdtemp(), "l.json")
    census.save(ck.LEAVE_OUT, [ck.name_of(CARD)])
    log3 = os.path.join(tempfile.mkdtemp(prefix="card-keys-log-"), "log")
    week(log3, "2027-01-04", {CARD: old}, {jwks: {"keys": [a[1]]}})
    t("a card whose owner asked is not written down", json.load(open(os.path.join(log3, "2027-01-04.json"), encoding="utf-8"))["cards"] == [])
    ck.LEAVE_OUT = keep_list
    empty = tempfile.mkdtemp()
    census.save(os.path.join(empty, census.NOT_COUNTED), {"at": "x"})
    t("a week that was not counted makes no file", quiet("look", empty, "--out", empty + "/log")[0] == 0 and not os.path.exists(empty + "/log"))
    path = os.path.join(log, "2027-01-04.json")
    for name, change in (("a key under another key's thumbprint", lambda d: d["cards"][0]["keys"][0].update(jwk=ck.public_part(b[1]))), ("a look under another day", lambda d: d.update(at="2027-01-05T00:00:00Z")), ("a file of another kind", lambda d: d.update(kind="x"))):
        d = json.loads(first)
        change(d)
        census.save(path, d)
        keep(old)
        t(name + " is not believed", quiet("check", where, CARD, "--at", "2027-01-05T00:00:00Z", "--log", log)[0] == 2)
    # the job that keeps a look believes the digest the look was made with, and only this form
    src, sha = os.path.join(tempfile.mkdtemp(), "look.json"), lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    kept = os.path.join(tempfile.mkdtemp(prefix="card-keys-log-"), "log")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        f.write(first)
    t("a look with other bytes than its digest is not kept", quiet("accept", src, "--sha256", "0" * 64, "--log", kept)[0] == 2 and not os.path.exists(kept))
    t("a look is kept as it is", quiet("accept", src, "--sha256", sha(src), "--log", kept)[0] == 0 and open(os.path.join(kept, "2027-01-04.json"), encoding="utf-8").read() == first)
    changes = {"an address": lambda d: d["cards"][0].update(url=CARD), "a kid": lambda d: d["cards"][0]["keys"][0].update(kid="k1"), "a private member": lambda d: d["cards"][0]["keys"][0]["jwk"].update(d="x"), "a word that is no SDK": lambda d: d["cards"][0]["keys"][0].update(holds=["x"]),
               "a card twice": lambda d: d["cards"].append(d["cards"][0]), "an observer with a link": lambda d: d.update(observer="<a href=x>"), "a time in words": lambda d: d.update(at="today"), "a digest in capitals": lambda d: d["cards"][0].update(card="A" * 64)}
    for what, change in changes.items():
        d = json.loads(first)
        d["at"] = "2027-01-06T22:45:00Z"
        change(d)
        census.save(src, d)
        t("a look with " + what + " is not kept", quiet("accept", src, "--sha256", sha(src), "--log", kept)[0] == 2 and os.listdir(kept) == ["2027-01-04.json"])
    d = json.loads(first)
    d["at"] = "2027-01-04T23:59:00Z"
    census.save(src, d)
    t("a second look of a day does not replace the first", quiet("accept", src, "--sha256", sha(src), "--log", kept)[0] == 0 and open(os.path.join(kept, "2027-01-04.json"), encoding="utf-8").read() == first)
    t("the days are UTC days with a zone", ck.when("2027-01-05T09:00:00+09:00") == datetime.datetime(2027, 1, 5, tzinfo=datetime.timezone.utc))
    print("%s: %d failed" % ("ALL PASS" if not FAILED else "FAILED", len(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
