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
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common_form"))
import census      # noqa: E402

KIND = "tsunagi-card-keys-v0"
LOG = os.path.join(HERE, "log")
LEAVE_OUT = os.path.join(HERE, "LEAVE_OUT.json")   # SHA-256 of the addresses whose owners asked not to be written down
MEMBERS = {"EC": ("crv", "kty", "x", "y"), "OKP": ("crv", "kty", "x"), "RSA": ("e", "kty", "n")}   # RFC 7638, section 3.2
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d{1,6})?)?(Z|[+-]\d\d:\d\d)")


def name_of(address):
    return hashlib.sha256(address.encode("utf-8")).hexdigest()


def b64u(n, size=None):
    return base64.urlsafe_b64encode(n.to_bytes(size or (n.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


def public_part(k):
    """The members of a JWK that make the key, and no other: never a private one, whatever the host serves. None when it is no such key."""
    if isinstance(k, str):      # a PEM, as an SDK sample serves it
        from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
        try:
            p = load_pem_public_key(k.encode())
        except (ValueError, TypeError):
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
    out = {m: k.get(m) for m in MEMBERS[k["kty"]]}
    if not all(isinstance(v, str) and 0 < len(v) <= 2048 and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in out.values()):
        return None
    return out


def thumbprint(jwk):
    """RFC 7638"""
    return base64.urlsafe_b64encode(hashlib.sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode()).digest()).rstrip(b"=").decode()


def served(document):
    """The public parts of the keys in what a key address answered: a JWK Set, one JWK, or {kid: PEM}."""
    if not isinstance(document, dict):
        return []
    keys = document["keys"] if isinstance(document.get("keys"), list) else [document] if "kty" in document else [x for x in document.values() if isinstance(x, str) and "PUBLIC KEY" in x]
    return [p for p in map(public_part, keys[:200]) if p]


def holds_with(card, jwk):
    """The SDKs under whose bytes a signature of the card holds with this key."""
    good, covered = set(), census.forms(card)
    for e in census.entries(card):
        h = census.header(e)
        keys = census.public_keys({"jwk": jwk}, [])
        try:
            signature = census.b64(e["signature"])
        except (KeyError, TypeError, ValueError):
            continue
        for sdk, payload in covered.items():
            if payload is not None:
                signed = ("%s.%s" % (e["protected"], base64.urlsafe_b64encode(payload).rstrip(b"=").decode())).encode()
                if any(census.fits(k, h.get("alg"), signed, signature) for k in keys):
                    good.add(sdk)
    return [s for s in census.SDKS if s in good]


# ---- one look -------------------------------------------------------------------------------------------------------
def look(folder, out):
    if census.not_counted(folder):
        print("no card was fetched this week: no look")
        return 0
    index, sets = census.load(os.path.join(folder, "index.json")), census.load(os.path.join(folder, "keys.json"))
    left_out = set(census.load(LEAVE_OUT)) if os.path.exists(LEAVE_OUT) else set()
    rows = []
    for _, address, raw, v in census.cards_of(folder):
        if v is None or not census.version_1(v) or not census.entries(v) or name_of(address) in left_out:
            continue
        asked = sorted({a for e in census.entries(v) for a in census.key_addresses(address, e)})
        found = {}
        for a in asked:
            found.update({thumbprint(jwk): jwk for jwk in served(sets.get(a))})
        for h in map(census.header, census.entries(v)):      # a key inside the card itself is served with it
            jwk = public_part(h.get("jwk"))
            if jwk:
                found[thumbprint(jwk)] = jwk
        rows.append({"card": name_of(address), "card_sha256": hashlib.sha256(raw).hexdigest(),
                     "key_addresses": [{"address_sha256": name_of(a), "answered": sets.get(a) is not None} for a in asked],
                     "keys": [{"thumbprint": t, "jwk": jwk, "holds": holds_with(v, jwk)} for t, jwk in sorted(found.items())]})
    rows.sort(key=lambda r: r["card"])
    doc = {"kind": KIND, "at": index["at"], "observer": "GitHub Actions, " + os.environ.get("GITHUB_REPOSITORY", "local") + (" run " + os.environ["GITHUB_RUN_ID"] if os.environ.get("GITHUB_RUN_ID") else ""),
           "addresses_asked": len(index["cards"]), "cards": rows}
    os.makedirs(out, exist_ok=True)
    census.save(os.path.join(out, index["at"][:10] + ".json"), doc)
    print("%s: %d signed cards, %d with a key that holds, %d different keys" % (index["at"][:10], len(rows),
          sum(any(k["holds"] for k in r["keys"]) for r in rows), len({k["thumbprint"] for r in rows for k in r["keys"]})))
    return 0


def well_formed(doc):
    """A look holds digests, public keys and the names of SDKs, and nothing else. Raises ValueError with the first thing that is not so."""
    def need(ok, what):
        if not ok:
            raise ValueError("not a look: " + what)
    hexes = lambda x: isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None
    need(isinstance(doc, dict) and set(doc) == {"kind", "at", "observer", "addresses_asked", "cards"} and doc["kind"] == KIND, "its members")
    need(isinstance(doc["at"], str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", doc["at"]) and isinstance(doc["addresses_asked"], int), "its time")
    need(isinstance(doc["observer"], str) and re.fullmatch(r"[A-Za-z0-9 ,./_-]{1,200}", doc["observer"]), "its observer")
    need(isinstance(doc["cards"], list) and len(doc["cards"]) <= census.MAX_CARDS, "its cards")
    for r in doc["cards"]:
        need(isinstance(r, dict) and set(r) == {"card", "card_sha256", "key_addresses", "keys"} and hexes(r["card"]) and hexes(r["card_sha256"]), "a card")
        need(isinstance(r["key_addresses"], list) and all(isinstance(a, dict) and set(a) == {"address_sha256", "answered"} and hexes(a["address_sha256"]) and isinstance(a["answered"], bool) for a in r["key_addresses"]), "a key address")
        need(isinstance(r["keys"], list), "the keys of a card")
        for k in r["keys"]:
            need(isinstance(k, dict) and set(k) == {"thumbprint", "jwk", "holds"} and public_part(k["jwk"]) == k["jwk"] and thumbprint(k["jwk"]) == k["thumbprint"], "a key that is not the one of its thumbprint")
            need(isinstance(k["holds"], list) and set(k["holds"]) <= set(census.SDKS), "what a key holds with")
    need(len({r["card"] for r in doc["cards"]}) == len(doc["cards"]), "a card is in it twice")
    return doc


def accept(path, digest, log):
    with open(path, "rb") as f:
        body = f.read(32 << 20)
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("these are not the bytes the look wrote")
    doc = well_formed(json.loads(body))
    where = os.path.join(log, doc["at"][:10] + ".json")
    if os.path.exists(where):
        print("a look of " + doc["at"][:10] + " is on file already; it stays as it is")
        return 0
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
    """[(time, {thumbprint: jwk}, whether every key address answered)] for one card, the earliest first"""
    out, card = [], name_of(address)
    for f in sorted(os.listdir(log)) if os.path.isdir(log) else []:
        if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f):
            doc = well_formed(census.load(os.path.join(log, f)))
            if doc["at"][:10] != f[:10]:
                raise ValueError(f + " is not a look of its day")
            for r in doc["cards"]:
                if r["card"] == card:
                    out.append((when(doc["at"]), {k["thumbprint"]: k["jwk"] for k in r["keys"]}, all(a["answered"] for a in r["key_addresses"])))
    return out


def state(seen, t, at, window):
    """What the looks say of the key t at the time `at`.

    served_then           the last look before it found the key, and so did the next one; or there was no later look, and the last is at most `window` days old
    changed_around_then   the look before it found the key and the look after it did not
    served_later          only looks after it found the key
    served_before         the key was gone at a look before it, or the last look is too old to say
    """
    known = [(w, t in keys) for w, keys, whole in seen if t in keys or whole]      # a look at which an address did not answer cannot say that a key is gone
    if not any(there for _, there in known):
        return "never_seen"
    before, after = [x for x in known if x[0] <= at], [x for x in known if x[0] > at]
    if not any(there for _, there in before):
        return "served_later"
    if not before[-1][1]:
        return "served_before"
    if after:
        return "served_then" if after[0][1] else "changed_around_then"
    return "served_then" if at - before[-1][0] <= datetime.timedelta(days=window) else "served_before"


def check(card, address, at, log, window):
    v = census.value(card)
    if v is None or not census.entries(v):
        raise ValueError("this is not a signed Agent Card")
    seen, ok = looks(log, address), False
    if not seen:
        print("no    no look at a signed card at this address is on file")
        return 1
    for t, jwk in sorted({t: j for _, keys, _ in seen for t, j in keys.items()}.items()):
        good = holds_with(v, jwk)
        if good:
            s = state(seen, t, at, window)
            ok |= s == "served_then"
            print("%s %s  the signature holds with key %s (bytes as %s signs them)" % ("ok   " if s == "served_then" else "no   ", s, t, ", ".join(good)))
    if not ok and not any(holds_with(v, j) for _, keys, _ in seen for j in keys.values()):
        print("no    none of the keys on file for this card makes this signature")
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
        for t, jwk in sorted({t: j for _, keys, _ in seen for t, j in keys.items()}.items()):
            days = [w.strftime("%Y-%m-%d") for w, keys, _ in seen if t in keys]
            s_ = state(seen, t, when(o.at), o.window_days) if o.at else ""
            n += not o.at or s_ == "served_then"
            print("%s  on %s%s  %s" % (t, ", ".join(days), "  " + s_ if s_ else "", json.dumps(jwk, sort_keys=True)))
        print("%d looks at this card on file" % len(seen))
        return 0 if n else 1
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("could not read the question: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
