"""A reader of ai-catalog-trust-v0, written from the AI Catalog specification at 579333f and nothing else (SPEC.md).

    python3 tools/ai_catalog_trust/reader.py --batch IN OUT

IN holds [{"name", "case"}] without the expected answers. OUT gets {"<name>": answer}. It refuses a document in which a member
stands twice, which the specification allows; reader.mjs keeps the last one, which it allows as well.
"""
import base64
import datetime
import decimal
import hashlib
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

PROFILE = "did-web-v1"
TYP = {"manifest": "ai-catalog-trust-manifest+jws", "catalog": "ai-catalog+jws"}
LABEL = "[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = re.compile(r"(?=.{1,253}\Z)%s(\.%s)*\Z" % (LABEL, LABEL))
TIME = re.compile(r"(\d{4})-(\d\d)-(\d\d)[Tt](\d\d):(\d\d):(\d\d)(\.\d+)?([Zz]|([+-])(\d\d):(\d\d))\Z", re.A)
DIGEST = re.compile(r"(sha256:[0-9a-f]{64}|sha384:[0-9a-f]{96}|sha512:[0-9a-f]{128})\Z")
BASE64URL = re.compile(r"[A-Za-z0-9_-]+\Z")


class No(Exception):
    """This does not count, for the reason given."""


def need(condition, why):
    if not condition:
        raise No(why)


# ---- JSON ------------------------------------------------------------------------------------------------------------

def parse(text):
    def once(pairs):
        out = dict(pairs)
        need(len(out) == len(pairs), "a member stands twice")
        return out

    def constant(name):
        raise No(name + " is not JSON")
    try:
        return json.loads(text, object_pairs_hook=once, parse_constant=constant)
    except (ValueError, RecursionError) as e:
        raise No("not JSON: %s" % e) from e


def string(s):
    need(not any(0xD800 <= ord(c) <= 0xDFFF for c in s), "half a surrogate pair")
    return json.dumps(s, ensure_ascii=False)


def number(x):
    """What ECMAScript prints for this double."""
    value = float(x) if abs(x) < 1 << 1024 else float("inf")
    need(value - value == 0, "a number that is not a finite double")
    need(isinstance(x, float) or int(value) == x, "an integer that is not a double")
    if value == 0:
        return "0"
    _, digits, exponent = decimal.Decimal(repr(abs(value))).normalize().as_tuple()   # the fewest digits that read back as value
    digits = "".join(map(str, digits))
    point = len(digits) + exponent
    if len(digits) <= point <= 21:
        text = digits.ljust(point, "0")
    elif 0 < point <= 21:
        text = digits[:point] + "." + digits[point:]
    elif -6 < point <= 0:
        text = "0." + "0" * -point + digits
    else:
        text = digits[0] + ("." + digits[1:] if digits[1:] else "") + "e%+d" % (point - 1)
    return "-" * (value < 0) + text


def canonical(v):
    if isinstance(v, dict):
        names = sorted(v, key=lambda k: (string(k), k.encode("utf-16-be"))[1])
        return "{" + ",".join(string(k) + ":" + canonical(v[k]) for k in names) + "}"
    if isinstance(v, list):
        return "[" + ",".join(canonical(x) for x in v) + "]"
    if isinstance(v, str):
        return string(v)
    if v is None or isinstance(v, bool):
        return {None: "null", True: "true", False: "false"}[v]
    return number(v)


def text_member(obj, name, required=True):
    if name not in obj and not required:
        return None
    need(isinstance(obj.get(name), str) and obj[name] != "", name + " is not a text")
    return obj[name]


def obj_member(obj, name):
    need(isinstance(obj.get(name), dict), name + " is not an object")
    return obj[name]


# ---- small formats ---------------------------------------------------------------------------------------------------

def raw_base64url(s):
    need(isinstance(s, str) and BASE64URL.match(s) and len(s) % 4 != 1, "not base64url")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def instant(s):
    """An RFC 3339 time as an exact number of seconds."""
    m = TIME.match(s)
    need(m, "not an RFC 3339 time")
    year, month, day, hour, minute, second = map(int, m.group(1, 2, 3, 4, 5, 6))
    try:
        at = datetime.datetime(year, month, day, hour, minute, second, tzinfo=datetime.timezone.utc)
    except ValueError as e:
        raise No("no such time: %s" % s) from e
    offset = 0
    if m.group(9):
        need(int(m.group(10)) < 24 and int(m.group(11)) < 60, "no such offset")
        offset = (int(m.group(10)) * 60 + int(m.group(11))) * (1 if m.group(9) == "+" else -1)
    whole = int((at - datetime.datetime(1, 1, 1, tzinfo=datetime.timezone.utc)).total_seconds()) - offset * 60
    return whole, (m.group(7) or ".")[1:].rstrip("0")


def digest_holds(digest, raw):
    need(isinstance(digest, str) and DIGEST.match(digest), "not a digest this reader accepts")
    name, _, value = digest.partition(":")
    return hashlib.new(name, raw).hexdigest() == value


def root_did_web(did):
    """The domain of a root did:web DID."""
    need(did.startswith("did:web:"), "not did:web")
    domain = did[len("did:web:"):]
    need(DOMAIN.match(domain) and not re.search(r"(^|\.)(\d+|0x[0-9a-f]*)\Z", domain), "not a root did:web DID")
    return domain


def publisher_of(identifier):
    """The DID that may sign as the publisher of a standard urn:air identifier, or None."""
    parts = identifier.split(":")
    if parts[:2] != ["urn", "air"] or len(parts) not in (4, 5) or "" in parts:
        return None
    try:
        root_did_web("did:web:" + parts[2])
    except No:
        return None
    return "did:web:" + parts[2]


# ---- the did:web Signer Profile --------------------------------------------------------------------------------------

def signing_key(served, signer, kid):
    body = served.get("https://%s/.well-known/did.json" % root_did_web(signer))
    need(body is not None, "the DID document cannot be fetched")
    doc = parse(body)
    need(isinstance(doc, dict) and doc.get("id") == signer, "a DID document about somebody else")

    def absolute(ref):
        return signer + ref if isinstance(ref, str) and ref.startswith("#") else ref

    listed = doc.get("verificationMethod", [])
    asserting = doc.get("assertionMethod", [])
    need(isinstance(listed, list) and isinstance(asserting, list), "not a DID document")
    inside = [m for m in asserting if isinstance(m, dict)]
    found = [m for m in listed + inside if isinstance(m, dict) and absolute(m.get("id")) == kid]
    need(any(absolute(a) == kid for a in asserting if isinstance(a, str)) or any(absolute(m.get("id")) == kid for m in inside),
         "the key may not assert")
    need(len(found) == 1, "not exactly one method with this id")
    need(found[0].get("controller") == signer, "somebody else controls the key")
    k = obj_member(found[0], "publicKeyJwk")
    need(k.get("kty") == "EC" and k.get("crv") == "P-256" and "d" not in k, "not a public P-256 key")
    need(k.get("alg", "ES256") == "ES256" and k.get("use", "sig") == "sig", "a key for something else")
    need("key_ops" not in k or isinstance(k["key_ops"], list) and "verify" in k["key_ops"], "a key that may not verify")
    x, y = raw_base64url(k.get("x")), raw_base64url(k.get("y"))
    need(len(x) == len(y) == 32, "coordinates of another length")
    try:
        return ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key()
    except ValueError as e:
        raise No("not a point on the curve") from e


def signer_of(kind, obj, served, now):
    """The DID that signed obj, a trust manifest or a catalog, by did-web-v1 at now."""
    sig = obj_member(obj, "signature")
    signer = text_member(sig, "signer")
    need(sig.get("profile") == PROFILE, "another profile")
    issued = instant(text_member(sig, "issuedAt"))
    need(issued <= now, "not yet issued")
    if "expiresAt" in sig:
        expires = instant(text_member(sig, "expiresAt"))
        need(issued < expires and now < expires, "ended")

    parts = text_member(sig, "jws").split(".")
    need(len(parts) == 3 and parts[1] == "", "not a detached compact JWS")
    try:
        header = parse(raw_base64url(parts[0]).decode("utf-8"))
    except UnicodeDecodeError as e:
        raise No("a header that is not UTF-8") from e
    need(isinstance(header, dict) and header.get("alg") == "ES256" and header.get("typ") == TYP[kind], "another alg or typ")
    for name in ("b64", "crit", "jku", "jwk", "x5u", "x5c"):   # this reader knows no critical parameter
        need(name not in header, name + " in the header")
    kid = header.get("kid")
    need(isinstance(kid, str) and kid.startswith(signer + "#") and len(kid) > len(signer) + 1 and "#" not in kid[len(signer) + 1:],
         "a kid that is not the signer and a fragment")

    public = signing_key(served, signer, kid)
    payload = {k: v for k, v in obj.items() if k != "additionalSignatures"}
    payload["signature"] = {k: v for k, v in sig.items() if k != "jws"}
    body = base64.urlsafe_b64encode(canonical(payload).encode("utf-8")).rstrip(b"=")
    raw = raw_base64url(parts[2])
    need(len(raw) == 64, "not 64 bytes")
    try:
        public.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
                      parts[0].encode() + b"." + body, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature as e:
        raise No("the signature does not verify") from e
    return signer


# ---- Entry Release Coverage ------------------------------------------------------------------------------------------

def artifact_holds(entry, served):
    """The bytes at the entry's URL, or its inline data in canonical form, have the entry's digest."""
    if "data" in entry:
        need("url" not in entry, "both url and data")
        raw = canonical(entry["data"]).encode("utf-8")
    else:
        body = served.get(text_member(entry, "url"))
        need(body is not None, "the artifact cannot be fetched")
        raw = body.encode("utf-8")
    need(digest_holds(entry["digest"], raw), "another artifact")


def endorsement(entry, m, served, now):
    """'publisher' or 'contributor' when the manifest counts for this entry, otherwise No."""
    need(isinstance(m, dict), "not a manifest")
    signer = signer_of("manifest", m, served, now)
    need(signer == m.get("contributor"), "signed by somebody else than the contributor")
    subject = obj_member(m, "subject")
    for name in ("identifier", "type"):
        need(text_member(subject, name) == text_member(entry, name), "another " + name)
    for name in ("version", "digest"):
        need(text_member(subject, name, False) == text_member(entry, name, False), "another " + name)
    if "url" in subject:
        need(text_member(subject, "url").startswith("https://") and subject["url"] == entry.get("url"), "another url")
    need("digest" in subject or "url" in subject, "bound to nothing")
    if "digest" in subject:
        artifact_holds(entry, served)
    return "publisher" if publisher_of(entry["identifier"]) == signer else "contributor"


def binding(entry, m, name):
    """What the manifest says about one extension of the entry, once the manifest itself counts."""
    chosen, present = m["subject"].get("extensionDigests"), entry.get("extensions")
    chosen, present = (x if isinstance(x, dict) else {} for x in (chosen, present))   # what is not a map holds no extension
    if name not in chosen:
        return "not_selected"
    try:
        need(name in present, "the entry does not have it")
        return "match" if digest_holds(chosen[name], canonical(present[name]).encode("utf-8")) else "failed"
    except No:
        return "failed"


def read(case):
    """{"manifests": [...]}, with "extensions" for a case that asks for them, or {"catalog": ...}."""
    now = instant(case["now"])
    served = case["served"]
    if case["group"] == "catalog":
        try:
            catalog = parse(case["catalog"])
            signer = signer_of("catalog", catalog, served, now)
            need(obj_member(catalog, "host").get("identifier") == signer, "signed by somebody else than the operator")
            return {"catalog": "operator"}
        except No:
            return {"catalog": "none"}
    try:
        entry = parse(case["catalog"])["entries"][0]
    except No:
        return {"manifests": "refused"}   # the whole document, so no manifest in it counts
    words = []
    for m in entry["trustManifests"]:
        try:
            words.append(endorsement(entry, m, served, now))
        except No:
            words.append("none")
    if case["group"] == "endorsement":
        return {"manifests": words}
    found = {name: binding(entry, entry["trustManifests"][0], name) for name in case["ask"]}
    if words[0] == "none":   # an extension is authenticated through a manifest that counts, or not at all
        found = {name: "failed" if w == "match" else w for name, w in found.items()}
    return {"manifests": words, "extensions": found}


def main():
    if len(sys.argv) != 4 or sys.argv[1] != "--batch":
        sys.exit("usage: reader.py --batch IN OUT")
    with open(sys.argv[2], encoding="utf-8") as f:
        batch = json.load(f)
    with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
        json.dump({b["name"]: read(b["case"]) for b in batch}, f)


if __name__ == "__main__":
    main()
