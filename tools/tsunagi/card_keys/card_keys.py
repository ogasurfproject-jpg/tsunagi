#!/usr/bin/env python3
"""Which keys did the host of a signed Agent Card serve, and when?

A signed card names its key by a kid and an address (jku, or /.well-known/jwks.json of its own host). The signature can be
checked as long as that address serves the key. When the host changes the key or goes away, a card that somebody kept can
no longer be checked, and nobody can say whether the key was ever the host's. So the public keys are written down once a
week, with the day, beside the count of the cards (census.py fetches them; this asks no host for anything more).

    card_keys.py look FOLDER --out DIR             FOLDER is the census's; writes DIR/<day>.json, one look
    card_keys.py accept FILE --sha256 H [--log DIR]   the job that keeps a look: puts it into the log when it has this form
    card_keys.py keys ADDRESS [--at TIME]          the keys on file for the card at that address, or those served at TIME
    card_keys.py check CARD ADDRESS --at TIME      a kept card: does a signature hold, with a key the host served at TIME?
       [--log DIR] [--window-days 8]

Exit 0: yes. 1: it cannot be said, or no (the line says which). 2: the question could not be read.

A card is on file under the SHA-256 of its address, not under the address, and a key without its kid. Whoever has the card
has the address and finds the row. What a look shows: that on that day the address named in the card's own signature answered with these public
keys, and which of them the card's signature held with. It does not show who holds the private key, that a key was not
copied, or anything about a week in which nobody looked. A key that is on file and gone at a later look was withdrawn, or
replaced, or the host made a mistake; nothing here says which.
"""
import argparse
import base64
import collections
import datetime
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common_form"))
import census      # noqa: E402

KIND = "tsunagi-card-keys-v0"
LOG = os.path.join(HERE, "log")
LEAVE_OUT = os.path.join(HERE, "LEAVE_OUT.json")   # SHA-256 of the addresses whose owners asked not to be written down
MEMBERS = {"EC": ("crv", "kty", "x", "y"), "OKP": ("crv", "kty", "x"), "RSA": ("e", "kty", "n")}   # RFC 7638, section 3.2
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?(Z|[+-][0-9]{2}:[0-9]{2})")
MAX_KEYS = 200         # read from one key address, and the signatures of one card whose own key is read
MAX_VALUE = 2048       # characters of one member of a key: an RSA key of up to 12288 bits
MAX_EXPONENT = 11      # characters of an RSA key's e, 64 bits: a longer one makes each check of a signature as slow as the host likes
CARD_SECONDS, LOOK_SECONDS = 60, 900      # for the signatures of one card, and of all
MAX_LOOK = 16 << 20    # bytes; the look of 30 December 2026, with 53 signed cards, has 36 thousand
MAX_ROWS = 12 << 20    # bytes of the cards in one look; what is over it is left out, the biggest cards first


def name_of(address):
    return hashlib.sha256(address.encode("utf-8")).hexdigest()


def is_address(a):
    """An address that can be written as bytes. A card may name one that cannot (half a surrogate); nobody can ask it."""
    try:
        return bool(a.encode("utf-8"))
    except (AttributeError, UnicodeEncodeError):
        return False


def b64u(n, size=None):
    return base64.urlsafe_b64encode(n.to_bytes(size or (n.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


def public_part(k):
    """The members of a JWK that make the key, and no other: never a private one, whatever the host serves. None when it is no such key, or one of more than MAX_VALUE."""
    out = members_of(k)
    return out if out and len(str(out.get("e", ""))) <= MAX_EXPONENT and all(isinstance(v, str) and 0 < len(v) <= MAX_VALUE and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in out.values()) else None


def members_of(k):
    if isinstance(k, str):      # a PEM, as an SDK sample serves it
        from cryptography.exceptions import UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
        try:
            p = load_pem_public_key(k.encode())
        except (ValueError, TypeError, UnsupportedAlgorithm):
            return None
        if isinstance(p, ec.EllipticCurvePublicKey):
            crv = {"secp256r1": "P-256", "secp384r1": "P-384", "secp521r1": "P-521", "secp256k1": "secp256k1"}.get(p.curve.name)
            n, size = p.public_numbers(), (p.curve.key_size + 7) // 8
            return crv and {"crv": crv, "kty": "EC", "x": b64u(n.x, size), "y": b64u(n.y, size)}
        if isinstance(p, ed25519.Ed25519PublicKey):
            return {"crv": "Ed25519", "kty": "OKP", "x": base64.urlsafe_b64encode(p.public_bytes(Encoding.Raw, PublicFormat.Raw)).rstrip(b"=").decode()}
        if isinstance(p, rsa.RSAPublicKey):
            return {"e": b64u(p.public_numbers().e), "kty": "RSA", "n": b64u(p.public_numbers().n)}
        return None
    if not isinstance(k, dict) or not isinstance(k.get("kty"), str) or k["kty"] not in MEMBERS:
        return None
    return {m: k.get(m) for m in MEMBERS[k["kty"]]}


def thumbprint(jwk):
    """RFC 7638"""
    return base64.urlsafe_b64encode(hashlib.sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode()).digest()).rstrip(b"=").decode()


def served(document):
    """The public parts of the keys in what a key address answered: a JWK Set, one JWK, or {kid: PEM}."""
    if not isinstance(document, dict):
        return []
    keys = document["keys"] if isinstance(document.get("keys"), list) else [document] if "kty" in document else [x for x in document.values() if isinstance(x, str) and "PUBLIC KEY" in x]
    return [p for p in map(public_part, keys[:MAX_KEYS]) if p]


class NoTime(Exception):
    pass


def holds_with(card, jwk, until=None):
    """The SDKs under whose bytes a signature of the card holds with this key. NoTime when it is not known by `until` (time.monotonic)."""
    good, covered = set(), census.forms(card)
    keys = census.public_keys({"jwk": jwk}, [])
    for e in census.entries(card)[:MAX_KEYS]:
        h = census.header(e)
        try:
            signature, protected = census.b64(e["signature"]), e["protected"]
        except (KeyError, TypeError, ValueError):
            continue
        for sdk, payload in covered.items():
            if payload is not None and sdk not in good:
                if until is not None and time.monotonic() > until:
                    raise NoTime()
                signed = ("%s.%s" % (protected, base64.urlsafe_b64encode(payload).rstrip(b"=").decode())).encode()
                if any(census.fits(k, h.get("alg"), signed, signature) for k in keys):
                    good.add(sdk)
    return [s for s in census.SDKS if s in good]


# ---- one look -------------------------------------------------------------------------------------------------------
def row_of(address, raw, v, sets):
    """What a look holds of one signed card."""
    asked = sorted({a for e in census.entries(v) for a in census.key_addresses(address, e) if is_address(a)})
    found, places = {}, collections.defaultdict(set)
    for a in asked:
        for jwk in served(sets.get(a)):
            found[thumbprint(jwk)] = jwk
            places[thumbprint(jwk)].add(name_of(a))
    for h in map(census.header, census.entries(v)[:MAX_KEYS]):      # a key inside the card itself is served with it
        jwk = public_part(h.get("jwk"))
        if jwk:
            found[thumbprint(jwk)] = jwk
            places[thumbprint(jwk)].add("card")
    return {"card": name_of(address), "card_sha256": hashlib.sha256(raw).hexdigest(),
            "key_addresses": [{"address_sha256": name_of(a), "answered": sets.get(a) is not None} for a in asked],
            "keys": [{"thumbprint": t, "jwk": jwk, "served_at": sorted(places[t]), "holds": []} for t, jwk in sorted(found.items())]}      # look() fills in what holds


def look(folder, out):
    if census.not_counted(folder):
        print("no card was fetched this week: no look")
        return 0
    index, sets = census.load(os.path.join(folder, "index.json")), census.load(os.path.join(folder, "keys.json"))
    left_out = set(census.load(LEAVE_OUT)) if os.path.exists(LEAVE_OUT) else set()
    waiting, sized, missed = [], [], {"failed": 0, "no_time": 0, "no_room": 0}
    for _, address, raw, v in census.cards_of(folder):
        if v is None or not is_address(address) or not census.version_1(v) or not census.entries(v) or name_of(address) in left_out:
            continue
        try:      # one card that this program cannot read costs its own row, and not the week of all the others
            row = card_row(row_of(address, raw, v, sets))
            waiting.append((len(row["keys"]) * len(census.entries(v)), row["card"], v, row))
        except Exception as e:
            missed["failed"] += 1
            print("a signed card was not read: %s" % type(e).__name__)      # never what the card says
    end = time.monotonic() + LOOK_SECONDS
    for _, _, v, row in sorted(waiting, key=lambda x: x[:2]):      # the ones with the most to check are the last to get their time
        try:
            until = min(end, time.monotonic() + CARD_SECONDS)
            for k in row["keys"]:
                k["holds"] = holds_with(v, k["jwk"], until)
            sized.append((len(json.dumps(row, indent=1)), row["card"], card_row(row)))
        except NoTime:
            missed["no_time"] += 1
        except Exception as e:
            missed["failed"] += 1
            print("a signed card was not read: %s" % type(e).__name__)
    rows, size = [], 0
    for n, _, row in sorted(sized, key=lambda x: x[:2]):      # and the biggest are the last to find room, so nobody can crowd out the others
        size += n + len(row["keys"]) * 200 + 200      # as it is written, a little deeper in
        if size > MAX_ROWS:
            missed["no_room"] += 1
        else:
            rows.append(row)
    rows.sort(key=lambda r: r["card"])
    if any(missed.values()):
        print("::warning::signed cards that were not read: " + ", ".join("%s %d" % x for x in missed.items()))
    if missed["failed"] > len(rows):      # that is this program, and not the cards; a day has one look, so a bad one would stay
        raise ValueError("%d signed cards could not be read and %d could: no look is written" % (missed["failed"], len(rows)))
    doc = {"kind": KIND, "at": index["at"], "observer": "GitHub Actions, " + os.environ.get("GITHUB_REPOSITORY", "local") + (" run " + os.environ["GITHUB_RUN_ID"] if os.environ.get("GITHUB_RUN_ID") else ""),
           "addresses_asked": len(index["cards"]), "cards_not_read": missed, "cards": rows}
    os.makedirs(out, exist_ok=True)
    census.save(os.path.join(out, index["at"][:10] + ".json"), well_formed(doc))
    print("%s: %d signed cards, %d with a key that holds, %d different keys, %d cards not read" % (index["at"][:10], len(rows),
          sum(any(k["holds"] for k in r["keys"]) for r in rows), len({k["thumbprint"] for r in rows for k in r["keys"]}), sum(missed.values())))
    return 0


def need(ok, what):
    if not ok:
        raise ValueError("not a look: " + what)


def hexes(x):
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None


def card_row(r):
    """One card of a look, when it has the form. The look puts nothing down that accept() would refuse."""
    need(isinstance(r, dict) and set(r) == {"card", "card_sha256", "key_addresses", "keys"} and hexes(r["card"]) and hexes(r["card_sha256"]), "a card")
    need(isinstance(r["key_addresses"], list) and all(isinstance(a, dict) and set(a) == {"address_sha256", "answered"} and hexes(a["address_sha256"]) and isinstance(a["answered"], bool) for a in r["key_addresses"]), "a key address")
    need(isinstance(r["keys"], list) and len(r["keys"]) <= MAX_KEYS * (len(r["key_addresses"]) + 1), "the keys of a card")
    places = {a["address_sha256"] for a in r["key_addresses"] if a["answered"]} | {"card"}
    for k in r["keys"]:
        need(isinstance(k, dict) and set(k) == {"thumbprint", "jwk", "served_at", "holds"} and k["jwk"] is not None and public_part(k["jwk"]) == k["jwk"] and thumbprint(k["jwk"]) == k["thumbprint"], "a key that is not the one of its thumbprint")
        need(isinstance(k["served_at"], list) and k["served_at"] and all(isinstance(a, str) for a in k["served_at"]) and set(k["served_at"]) <= places, "where a key was served")
        need(isinstance(k["holds"], list) and all(isinstance(s, str) for s in k["holds"]) and set(k["holds"]) <= set(census.SDKS), "what a key holds with")
    return r


def well_formed(doc):
    """A look holds digests, public keys and the names of SDKs, and nothing else. Raises ValueError with the first thing that is not so."""
    need(isinstance(doc, dict) and set(doc) == {"kind", "at", "observer", "addresses_asked", "cards_not_read", "cards"} and doc["kind"] == KIND, "its members")
    need(isinstance(doc["at"], str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", doc["at"]), "its time")
    missed = doc["cards_not_read"]
    need(isinstance(missed, dict) and set(missed) == {"failed", "no_time", "no_room"}, "the cards that were not read")
    need(all(type(n) is int and 0 <= n <= census.MAX_CARDS for n in [doc["addresses_asked"], *missed.values()]), "its numbers")
    when(doc["at"])            # a day of the calendar
    need(isinstance(doc["observer"], str) and re.fullmatch(r"[A-Za-z0-9 ,./_-]{1,200}", doc["observer"]), "its observer")
    need(isinstance(doc["cards"], list) and len(doc["cards"]) <= census.MAX_CARDS, "its cards")
    for r in doc["cards"]:
        card_row(r)
    need(len({r["card"] for r in doc["cards"]}) == len(doc["cards"]), "a card is in it twice")
    return doc


def once(pairs):
    """A member named twice is read once and written twice, so it could carry anything into the log."""
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("not a look: a member is named twice")
    return d


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def days(log):
    """the days on file, the earliest first"""
    return sorted(f[:10] for f in (os.listdir(log) if os.path.isdir(log) else []) if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.json", f))


def accept(path, digest, log):
    with open(path, "rb") as f:
        body = f.read(MAX_LOOK + 1)
    if len(body) > MAX_LOOK:
        raise ValueError("this is bigger than a look can be")
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("these are not the bytes the look wrote")
    doc = well_formed(json.loads(body.decode("utf-8"), object_pairs_hook=once))
    day, kept = doc["at"][:10], days(log)
    where = os.path.join(log, day + ".json")
    if day in kept:
        print("a look of " + day + " is on file already; it stays as it is")
        return 0
    if kept and day < kept[-1]:
        raise ValueError("a look of %s cannot be put on file after the one of %s" % (day, kept[-1]))
    if when(doc["at"]) > now() + datetime.timedelta(hours=1):
        raise ValueError("a look of a time that has not come: " + doc["at"])
    os.makedirs(log, exist_ok=True)
    with open(where, "wb") as f:
        f.write(body)
    print(where)
    return 0


# ---- the reader's questions -----------------------------------------------------------------------------------------
def when(text):
    if not TIME.fullmatch(text or ""):
        raise ValueError("a time with its zone is needed, such as 2027-01-05T00:00:00Z")
    return datetime.datetime.fromisoformat(re.sub("Z$", "+00:00", text))


def looks(log, address):
    """[(time, {thumbprint: its row}, {the key addresses that did not answer})] for one card, the earliest first"""
    out, card = [], name_of(address)
    for day in days(log):
        doc = well_formed(census.load(os.path.join(log, day + ".json")))
        if doc["at"][:10] != day:
            raise ValueError(day + ".json is not a look of its day")
        for r in doc["cards"]:
            if r["card"] == card:
                out.append((when(doc["at"]), {k["thumbprint"]: k for k in r["keys"]}, {a["address_sha256"] for a in r["key_addresses"] if not a["answered"]}))
    return out


def its_own(seen):
    """{thumbprint: jwk}: the keys with which some look found the card of this address signed. A key set can hold keys of others."""
    return {t: k["jwk"] for _, keys, _ in seen for t, k in keys.items() if k["holds"]}


def state(seen, t, at, window):
    """What the looks say of the key t at the time `at`.

    served_then           the last look before it found the key, and so did the next one, and one of the two is at most `window` days away; or there was no later look, and the last is
    changed_around_then   the look before it found the key and the look after it did not
    nobody_looked         found before and after, and both looks are more than `window` days away
    served_later          only looks after it found the key
    served_before         the key was gone at a look before it, or the last look is too old to say
    """
    known, places = [], set()      # where a look up to then found the key; what a later look finds elsewhere does not unsay an earlier one
    for w, keys, silent in seen:
        if t in keys:
            places |= set(keys[t]["served_at"])
        if t in keys or not places & silent:      # an address that served the key and does not answer cannot say that it is gone
            known.append((w, t in keys))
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


def check(card, address, at, log, window):
    v = census.value(card)
    if v is None or not census.entries(v):
        raise ValueError("this is not a signed Agent Card")
    seen, ok = looks(log, address), False
    if not seen:
        print("no    no look at a signed card at this address is on file")
        return 1
    own, any_key = its_own(seen), False
    for t, jwk in sorted(own.items()):
        good = holds_with(v, jwk)
        if good:
            any_key, s = True, state(seen, t, at, window)
            ok |= s == "served_then"
            print("%s %s  the signature holds with key %s (bytes as %s signs them)" % ("ok   " if s == "served_then" else "no   ", s, t, ", ".join(good)))
    if not any_key:
        beside = sorted({t for _, keys, _ in seen for t, k in keys.items() if t not in own and holds_with(v, k["jwk"])})
        print("no    " + ("the key %s was served beside the card's own, and no look found the card of this address signed with it" % beside[0] if beside else "none of the keys on file for this card makes this signature"))
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Which keys the host of a signed Agent Card served, and when.")
    s = p.add_subparsers(dest="what", required=True)
    a = s.add_parser("look")
    a.add_argument("folder")
    a.add_argument("--out", required=True)
    a = s.add_parser("accept")
    a.add_argument("file")
    a.add_argument("--sha256", required=True)
    a.add_argument("--log", default=LOG)
    a = s.add_parser("keys")
    a.add_argument("address")
    a.add_argument("--at")
    b = s.add_parser("check")
    b.add_argument("card")
    b.add_argument("address")
    b.add_argument("--at", required=True)
    for x in (a, b):
        x.add_argument("--log", default=LOG)
        x.add_argument("--window-days", type=int, default=8)
    o = p.parse_args(argv)
    try:
        if o.what == "look":
            return look(o.folder, o.out)
        if o.what == "accept":
            return accept(o.file, o.sha256, o.log)
        if o.window_days < 0:
            raise ValueError("--window-days is 0 or more")
        if o.what == "check":
            with open(o.card, "rb") as f:
                return check(f.read(), o.address, when(o.at), o.log, o.window_days)
        seen, n = looks(o.log, o.address), 0
        own = its_own(seen)
        for t, jwk in sorted({t: k["jwk"] for _, keys, _ in seen for t, k in keys.items()}.items()):
            when_seen = [w.strftime("%Y-%m-%d") for w, keys, _ in seen if t in keys]
            s_ = state(seen, t, when(o.at), o.window_days) if o.at else ""
            n += not o.at or s_ == "served_then"
            print("%s  on %s%s%s  %s" % (t, ", ".join(when_seen), "  " + s_ if s_ else "", "" if t in own else "  (beside the card's own)", json.dumps(jwk, sort_keys=True)))
        print("%d looks at this card on file" % len(seen))
        return 0 if n else 1
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("could not read the question: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
