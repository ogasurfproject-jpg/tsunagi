"""Builds tools/tsunagi/expected/ai-catalog-trust-v0.json, the corpus described in SPEC.md beside this file.

The keys are made from fixed seeds and every ECDSA signature is deterministic (RFC 6979), so the file comes out byte for
byte the same on every run. They are test keys and sign nothing outside this corpus. Every name is under .example. The
expected answers are written here by hand, case by case, from the specification; no reader computes them.

    python3 tools/ai_catalog_trust/build_corpus.py          writes the corpus
    python3 tools/ai_catalog_trust/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import base64
import copy
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "ai-catalog-trust-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")
SPEC = {"repository": "https://github.com/Agent-Card/ai-catalog", "file": "specification/ai-catalog.md",
        "commit": "579333fa30f843e7573deab9e2b2aa6b1b28f2a2", "version": "0.9 (release candidate for 1.0)"}
NOW = "2026-12-27T00:00:00Z"
ISSUED = "2026-12-01T09:00:00Z"
ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
MANIFEST_TYP, CATALOG_TYP = "ai-catalog-trust-manifest+jws", "ai-catalog+jws"
CONTEXT = ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/suites/jws-2020/v1"]
PUB, ASSESSOR, OTHER, HOST = ("did:web:%s.example" % n for n in ("publisher", "assessor", "other", "registry"))
IDENT = "urn:air:publisher.example:tools/ledger-reader:server"
TYPE = "application/mcp-server-card+json"
URL = "https://publisher.example/cards/ledger-reader.json"
ARTIFACT = '{"name":"ledger-reader","version":"1.4.0","remotes":[{"type":"streamable-http","url":"https://publisher.example/mcp"}]}\n'
NONE, PUBLISHER, CONTRIBUTOR = "none", "publisher", "contributor"


# ---- bytes -----------------------------------------------------------------------------------------------------------

def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def number(x):
    """A JSON number as ECMAScript prints it (RFC 8785, section 3.2.2.3)."""
    if isinstance(x, int):
        return str(x)
    if x == 0:
        return "0"
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    mantissa, _, exponent = repr(abs(x)).partition("e")
    whole, _, part = mantissa.partition(".")
    digits, point = whole + ("" if part == "0" else part), len(whole) + int(exponent or 0)
    stripped = digits.lstrip("0")
    point -= len(digits) - len(stripped)
    digits = stripped.rstrip("0")
    if 0 < point <= 21:
        text = digits + "0" * (point - len(digits)) if len(digits) <= point else digits[:point] + "." + digits[point:]
    elif -6 < point <= 0:
        text = "0." + "0" * -point + digits
    else:
        text = digits[0] + ("." + digits[1:] if len(digits) > 1 else "") + "e%+d" % (point - 1)
    return ("-" if x < 0 else "") + text


def jcs(v):
    """RFC 8785: keys by UTF-16 code units, no spaces, UTF-8."""
    if isinstance(v, dict):
        return "{%s}" % ",".join(json.dumps(k, ensure_ascii=False) + ":" + jcs(v[k])
                                 for k in sorted(v, key=lambda k: k.encode("utf-16-be", "surrogatepass")))
    if isinstance(v, list):
        return "[%s]" % ",".join(map(jcs, v))
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return number(v)


def sha(text, algorithm="sha256"):
    return "%s:%s" % (algorithm, hashlib.new(algorithm, text.encode("utf-8")).hexdigest())


# ---- keys and DID documents ------------------------------------------------------------------------------------------

def key(who):
    seed = int.from_bytes(hashlib.sha256((NAME + " test key " + who).encode()).digest(), "big")
    return ec.derive_private_key(seed % (ORDER - 1) + 1, ec.SECP256R1())


def jwk(private, **more):
    n = private.public_key().public_numbers()
    return dict({"kty": "EC", "crv": "P-256", "x": b64(n.x.to_bytes(32, "big")), "y": b64(n.y.to_bytes(32, "big"))}, **more)


def method(did, public, ident=None, controller=None, **more):
    m = {"id": ident or did + "#key-1", "type": "JsonWebKey2020", "controller": controller or did, "publicKeyJwk": public}
    m.update(more)
    return {k: v for k, v in m.items() if v is not None}


def did_doc(did, methods=None, **more):
    methods = [method(did, jwk(key(did)))] if methods is None else methods
    d = {"@context": CONTEXT, "id": did, "verificationMethod": methods, "assertionMethod": [did + "#key-1"]}
    d.update(more)
    return {k: v for k, v in d.items() if v is not None}


def did_key(private):
    """The did:key of a P-256 key: its compressed point behind the multicodec prefix 0x1200, in base58."""
    n = private.public_key().public_numbers()
    raw, text = b"\x80\x24" + bytes([2 + (n.y & 1)]) + n.x.to_bytes(32, "big"), ""
    value = int.from_bytes(raw, "big")
    while value:
        value, digit = divmod(value, 58)
        text = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[digit] + text
    return "did:key:z" + text


def did_url(did):
    return "https://%s/.well-known/did.json" % did[len("did:web:"):]


# ---- signing ---------------------------------------------------------------------------------------------------------

def ecdsa(private, signing_input, high_s=False):
    r, s = decode_dss_signature(private.sign(signing_input, ec.ECDSA(hashes.SHA256(), deterministic_signing=True)))
    if high_s != (s > ORDER // 2):
        s = ORDER - s
    return r, s


def jws(payload, did, typ, private=None, header=None, high_s=False, raw_header=None):
    """A detached compact JWS over the bytes of payload. header changes the protected header; None drops a member."""
    h = {"alg": "ES256", "kid": did + "#key-1", "typ": typ}
    h.update(header or {})
    head = b64((raw_header or json.dumps({k: v for k, v in h.items() if v is not None}, separators=(",", ":"))).encode())
    r, s = ecdsa(private or key(did), ("%s.%s" % (head, b64(payload.encode("utf-8")))).encode(), high_s)
    return "%s..%s" % (head, b64(r.to_bytes(32, "big") + s.to_bytes(32, "big")))


def payload_of(obj):
    p = {k: v for k, v in obj.items() if k != "additionalSignatures"}
    p["signature"] = {k: v for k, v in obj["signature"].items() if k != "jws"}
    return p


def sign(obj, did, typ=MANIFEST_TYP, issued=ISSUED, expires=None, signer=None, profile="did-web-v1", over=None, more=None, **how):
    """obj with its signature. over is the text that is signed when it is not the canonical payload."""
    obj = copy.deepcopy(obj)
    sig = {"signer": signer or did, "profile": profile, "issuedAt": issued, "expiresAt": expires}
    obj["signature"] = dict({k: v for k, v in sig.items() if v is not None}, **(more or {}))
    text = jcs(payload_of(obj)) if over is None else over(obj) if callable(over) else over
    obj["signature"]["jws"] = jws(text, did, typ, **how)
    return obj


def patched(base, change):
    """base with the members of change set, one level deep for dicts; None drops a member."""
    out = copy.deepcopy(base)
    for k, v in (change or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


SUBJECT = {"identifier": IDENT, "type": TYPE, "digest": sha(ARTIFACT)}
ENTRY = {"identifier": IDENT, "type": TYPE, "displayName": "Ledger reader", "url": URL, "digest": sha(ARTIFACT)}


def manifest(did=PUB, subject=None, body=None, **how):
    """One signed trust manifest of did. subject and body change it before it is signed."""
    return sign(dict({"contributor": did, "subject": patched(SUBJECT, subject)}, **(body or {})), did, **how)


CASES = []
# the section of the specification that decides each case, as its heading reads there
SECTIONS = {
    "Contributor Identity": "signer-not-contributor claims-to-be-publisher",
    "Independent Contributions and Updates": "publisher-and-assessor one-bad-one-good",
    "Manifest Validity": "unsigned-beside no-subject",
    "Top-Level Structure": "lone-surrogate number-too-large duplicate-last-counts",
    "Digest Format": "sha512 sha1",
    "Signature Object": "issued-missing",
    "Profile Selection": "unsupported-beside profile-case profile-unknown",
    "Signed Payload and JWS Construction":
        "plain written-differently unknown-members-signed additional-signatures nested-names-stay numbers numbers-full-precision "
        "utf16-key-order header-spaces header-extra claim-changed unknown-member-changed unknown-member-added expiry-moved "
        "typ-missing typ-catalog typ-twice typ-prefixed alg-none b64-true crit-unknown payload-attached jws-newline not-canonical "
        "jws-member-signed nested-names-dropped codepoint-key-order",
    "Signature Acceptance and Time":
        "expiry-ahead issued-now offset-ahead fraction lowercase-t-z expired expires-now offset-behind not-yet issued-date-only "
        "issued-no-offset issued-short-hour issued-no-such-day expires-not-a-time expires-empty expires-null",
    "Entry Release Coverage":
        "url-only url-only-unfetched digest-and-url version-both entry-text-changed release-swapped version-entry-only version-subject-only "
        "version-empty version-differs digest-entry-only digest-subject-only url-differs url-spelled-differently url-not-https "
        "url-with-inline-data nothing-bound type-case entry-no-type identifier-differs",
    "Extension Digest Verification":
        "ext-match ext-changed ext-one-of-two ext-not-selected ext-missing ext-null ext-key-case ext-nested-names ext-sha1 "
        "ext-none-selected ext-digest-swapped ext-expired",
    "Catalog Snapshot Coverage":
        "cat-plain cat-unknown-members cat-additional-signatures cat-manifest-additional cat-manifest-removed cat-entry-text "
        "cat-entry-order cat-typ-manifest cat-expired",
    "The `did:web` Signer Profile": "a-label did-path did-port did-ip did-capital did-root-dot did-u-label did-key",
    "JWS Algorithm and Key Requirements":
        "high-s leading-zero alg-es384 der-signature header-jwk header-jku kid-bare-did kid-empty-fragment kid-with-path "
        "kid-relative kid-missing",
    "DID Document Resolution and Key Selection":
        "jwk-allows did-relative did-embedded did-two-keys foreign-key-right-kid did-gone did-not-json did-other-id "
        "key-listed-only key-authentication-only two-methods-one-id foreign-controller key-p384 key-private key-use-enc "
        "key-ops-sign key-alg-es384 key-no-jwk",
    "Current-State Verification": "key-rotated-out key-replaced-same-id",
    "The `did:web` Publisher Profile": "assessor no-kind not-urn-air five-parts no-name subdomain capital-publisher",
    "The `did:web` Catalog Profile": "cat-no-host-identifier cat-other-host cat-host-case",
    "Verifying Artifact Integrity": "inline-data bytes-swapped bytes-swapped-url-holds artifact-gone inline-data-changed",
}


def case(ident, note, expected, manifests, entry=None, docs=None, now=NOW, text=None, group="endorsement", catalog=None, **more):
    """One case. docs changes what the URLs return: None means that nothing comes back."""
    e = patched(ENTRY, entry)
    if manifests is not None:
        e["trustManifests"] = manifests
    c = {"specVersion": "0.9", "host": {"displayName": "Registry", "identifier": HOST}, "entries": [e]}
    c = catalog(c) if catalog else c
    served = {URL: ARTIFACT}
    served.update({did_url(d): json.dumps(did_doc(d)) for d in (PUB, ASSESSOR, OTHER, HOST)})
    for url, body in (docs or {}).items():
        served[url] = body if isinstance(body, (str, type(None))) else json.dumps(body)
    raw = json.dumps(c, indent=1, ensure_ascii=False)
    if text:
        for old, new in text:
            if raw.count(old) != 1:
                raise ValueError("%s: %r stands %d times" % (ident, old, raw.count(old)))
            raw = raw.replace(old, new)
    used = json.dumps(c, ensure_ascii=False)
    served = {u: b for u, b in served.items() if b is not None and (
        u == e.get("url") or (docs and u in docs) or u.split("/")[2] in used)}
    CASES.append(dict({"id": ident, "group": group, "section": None, "note": note, "now": now, "catalog": raw, "served": served}, **more,
                      expected=expected))


def ok(ident, note, manifests, expected=(PUBLISHER,), **more):
    case(ident, note, {"manifests": list(expected)}, manifests, **more)


def no(ident, note, one, **more):
    case(ident, note, {"manifests": [NONE]}, [one], **more)


def accepted():
    ok("plain", "the publisher signs a manifest that names the release and its digest", [manifest()])
    ok("expiry-ahead", "the endorsement ends after now", [manifest(expires="2027-06-01T00:00:00Z")])
    ok("assessor", "somebody else than the publisher endorses the release", [manifest(ASSESSOR, body={"attestations": [
        {"type": "observed-conduct", "uri": "https://assessor.example/r/1.json", "digest": sha("report 1\n")}]})], [CONTRIBUTOR])
    ok("publisher-and-assessor", "two manifests, each stands on its own", [manifest(), manifest(ASSESSOR)], [PUBLISHER, CONTRIBUTOR])
    ok("one-bad-one-good", "a manifest that fails does not touch the next one, also of the same contributor",
       [manifest(expires="2026-12-20T00:00:00Z"), manifest()], [NONE, PUBLISHER])
    ok("unsupported-beside", "a profile the reader does not know, beside one it knows",
       [manifest(ASSESSOR, profile="https://assessor.example/profiles/v7"), manifest()], [NONE, PUBLISHER])
    ok("unsigned-beside", "an unsigned manifest is not an endorsement and spoils nothing",
       [{"contributor": ASSESSOR, "provenance": [{"relation": "publishedFrom", "sourceId": "https://git.example/r"}]}, manifest()],
       [NONE, PUBLISHER])
    ok("url-only", "neither side has a digest and the subject names the URL", [manifest(subject={"digest": None, "url": URL})],
       entry={"digest": None})
    ok("url-only-unfetched", "a URL binding names a place, not its content, so it holds although nothing comes back from there",
       [manifest(subject={"digest": None, "url": URL})], entry={"digest": None}, docs={URL: None})
    ok("digest-and-url", "both bindings are there and both hold", [manifest(subject={"url": URL})])
    ok("version-both", "the version stands on both sides", [manifest(subject={"version": "1.4.0"})], entry={"version": "1.4.0"})
    ok("sha512", "a digest with a stronger algorithm", [manifest(subject={"digest": sha(ARTIFACT, "sha512")})],
       entry={"digest": sha(ARTIFACT, "sha512")})
    data = {"name": "ledger-reader", "limits": {"\u20ac": 4.50, "a": 1E30, "B": 2e-3}, "note": "caf\u00e9 \u2028 \u0007"}
    ok("inline-data", "inline data is hashed in canonical form, not as it is written in the catalog",
       [manifest(subject={"digest": sha(jcs(data))})], entry={"url": None, "digest": sha(jcs(data)), "data": data})
    ok("written-differently", "the manifest is written with other escapes, spaces and member order than its signed form",
       [dict(reversed(list(manifest(body={"extensions": {"com.publisher.note": "ledger/reader"}}).items())))],
       text=[('"ledger/reader"', '"\\u006cedger\\/reader"')])
    ok("unknown-members-signed", "members the specification does not define, in the manifest, the subject and the signature, are part of what is signed",
       [manifest(subject={"region": "eu"}, body={"reviewedBy": "group 4"}, more={"batch": 17})])
    ok("additional-signatures", "the reserved member is ignored and is not part of what is signed",
       [dict(manifest(), additionalSignatures=[{"jws": "anything"}])])
    nested = {"com.publisher.archive": {"signature": {"jws": "aaaa..bbbb"}, "additionalSignatures": ["kept"], "jws": "kept"}}
    ok("nested-names-stay", "only the manifest's own signature.jws and additionalSignatures are left out, not members of those names further down",
       [manifest(body={"extensions": nested})])
    ok("entry-text-changed", "displayName and description are outside the manifest", [manifest()],
       entry={"displayName": "Another name", "description": "Another text"})
    numbers = {"com.publisher.numbers": [1E30, 4.50, 2e-3, 0.000000000000000000000000001, -0.0, 1e21, 1e-7, 0.1 + 0.2,
                                         123456789012345680, 5e-324, 1.7976931348623157e308, 2.2250738585072014e-308,
                                         64.56734178511498, 0.8364562389474517, 9.5367431640625e-07]}
    ok("numbers", "numbers whose canonical form is not how they are written", [manifest(body={"extensions": numbers})],
       text=[("1e+30", "1E30"), ("4.5,", "4.50,"), ("0.002", "2e-3")])
    exact = {"com.publisher.scores": [51.248178375505404, 31.245270191439438, 121.48791951161945, 333333333.33333329]}
    ok("numbers-full-precision", "numbers that need all of their digits, and a parser that rounds correctly, to come back as the same double",
       [manifest(body={"extensions": exact})], text=[("333333333.3333333", "333333333.33333329")])
    keys = {"com.publisher.keys": {"\u20ac": 1, "\r": 2, "\ufb33": 3, "1": 4, "\U0001f600": 5, "\u0080": 6, "\u00f6": 7}}
    ok("utf16-key-order", "members are sorted by UTF-16 code units, not by code point", [manifest(body={"extensions": keys})])
    ok("high-s", "ES256 does not forbid the larger of the two values of s", [manifest(high_s=True)])
    n = next(i for i in range(4000) if decode_sig(manifest(body={"serial": i}))[0] == 0)
    ok("leading-zero", "r begins with a zero byte and still takes 32 bytes", [manifest(body={"serial": n})])
    ok("header-spaces", "the protected header is written with spaces and in another order",
       [manifest(raw_header='{ "typ": "%s",\n  "kid": "%s#key-1", "alg": "ES256" }' % (MANIFEST_TYP, PUB))])
    ok("header-extra", "a header parameter nobody marked as critical", [manifest(header={"note": "x"})])
    ok("jwk-allows", "the key says itself what it is for, and carries a kid that nobody reads", [manifest()], docs={
        did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB), alg="ES256", use="sig", key_ops=["verify"], kid="other-name"))])})
    ok("did-relative", "the DID document writes its own ids without the DID in front", [manifest()], docs={
        did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB)), ident="#key-1")], assertionMethod=["#key-1"])})
    ok("did-embedded", "the key stands inside assertionMethod", [manifest()], docs={
        did_url(PUB): did_doc(PUB, None, verificationMethod=None, assertionMethod=[method(PUB, jwk(key(PUB)))])})
    ok("did-two-keys", "a second key beside the one that signed", [manifest()], docs={did_url(PUB): did_doc(PUB, [
        method(PUB, jwk(key("next key")), ident=PUB + "#key-2"), method(PUB, jwk(key(PUB)))], assertionMethod=[PUB + "#key-2", PUB + "#key-1"])})
    ok("issued-now", "issued in this second, and the reader has no tolerance", [manifest(issued=NOW)])
    ok("offset-ahead", "expiresAt is an hour ahead, though its text sorts before now", [manifest(expires="2026-12-26T20:00:00-05:00")])
    ok("fraction", "issued half a second ago", [manifest(issued="2026-12-26T23:59:59.5Z")])
    ok("lowercase-t-z", "RFC 3339 allows a lower-case t and z", [manifest(issued="2026-12-01t09:00:00z")])
    idn = "did:web:xn--bcher-kva.example"
    name = "urn:air:xn--bcher-kva.example:catalogue"
    ok("a-label", "an internationalized domain in its ASCII form", [manifest(idn, {"identifier": name})], entry={"identifier": name},
       docs={did_url(idn): did_doc(idn)})
    for ident, note, name in (
            ("no-kind", "the kind at the end of urn:air is optional", "urn:air:publisher.example:ledger-reader"),):
        ok(ident, note, [manifest(subject={"identifier": name})], entry={"identifier": name})
    for ident, note, name in (
            ("not-urn-air", "an identifier that is not urn:air has no publisher to match", "https://publisher.example/agents/ledger-reader"),
            ("five-parts", "urn:air has at most a name and a kind after the publisher", "urn:air:publisher.example:tools:ledger-reader:server"),
            ("no-name", "urn:air without a name is not the standard form", "urn:air:publisher.example"),
            ("subdomain", "the publisher is a subdomain of the signer, which is not the same", "urn:air:tools.publisher.example:ledger-reader"),
            ("capital-publisher", "the publisher is written with a capital", "urn:air:Publisher.example:ledger-reader")):
        ok(ident, note + ": the endorsement stands, but not as the publisher's", [manifest(subject={"identifier": name})],
           [CONTRIBUTOR], entry={"identifier": name})


def decode_sig(m):
    seg = m["signature"]["jws"].rsplit(".", 1)[1]
    return base64.urlsafe_b64decode(seg + "==")


def refused():
    changed = manifest(body={"attestations": [{"type": "SOC2-Type1", "uri": "https://publisher.example/soc2.pdf"}]})
    changed["attestations"][0]["type"] = "SOC2-Type2"
    no("claim-changed", "a claim was changed after signing", changed)
    unknown = manifest(body={"reviewedBy": "group 4"})
    unknown["reviewedBy"] = "group 5"
    no("unknown-member-changed", "a member the specification does not define was changed after signing", unknown)
    added = manifest()
    added["note"] = "added later"
    no("unknown-member-added", "a member was added after signing", added)
    later = manifest(expires="2026-12-20T00:00:00Z")
    later["signature"]["expiresAt"] = "2027-12-20T00:00:00Z"
    no("expiry-moved", "expiresAt was moved after signing", later)
    other = ARTIFACT.replace("1.4.0", "6.6.6")
    no("release-swapped", "the artifact and the entry's digest were both replaced", manifest(), entry={"digest": sha(other)}, docs={URL: other})
    no("bytes-swapped", "the artifact is no longer the one with this digest", manifest(), docs={URL: other})
    no("bytes-swapped-url-holds", "the URL still matches, which does not excuse the digest", manifest(subject={"url": URL}), docs={URL: other})
    no("artifact-gone", "the entry has a digest and its artifact cannot be fetched", manifest(), docs={URL: None})
    no("inline-data-changed", "inline data that is not the data with this digest", manifest(subject={"digest": sha('{"a":1}')}),
       entry={"url": None, "digest": sha('{"a":1}'), "data": {"a": 2}})
    no("version-entry-only", "the entry names a version and the subject does not", manifest(), entry={"version": "1.4.0"})
    no("version-subject-only", "the subject names a version and the entry does not", manifest(subject={"version": "1.4.0"}))
    no("version-empty", "the entry's version is an empty text, which is not the same as no version", manifest(), entry={"version": ""})
    no("version-differs", "two versions", manifest(subject={"version": "1.4.0"}), entry={"version": "1.4.1"})
    no("digest-entry-only", "the entry has a digest that the subject leaves out, and the URL matches", manifest(subject={"digest": None, "url": URL}))
    no("digest-subject-only", "the subject has a digest that the entry leaves out, and the URL matches", manifest(subject={"url": URL}), entry={"digest": None})
    no("url-differs", "the digest holds and the subject names another URL", manifest(subject={"url": "https://publisher.example/cards/other.json"}))
    no("url-spelled-differently", "the same place in another spelling is not the same string", manifest(subject={"digest": None, "url": URL.replace(".example/", ".example:443/")}),
       entry={"digest": None})
    http = URL.replace("https:", "http:")
    no("url-not-https", "the bound URL is not https", manifest(subject={"digest": None, "url": http}), entry={"digest": None, "url": http}, docs={http: ARTIFACT})
    no("url-with-inline-data", "an inline entry has no URL that a subject could name", manifest(subject={"digest": sha('{"a":1}'), "url": URL}),
       entry={"url": None, "digest": sha('{"a":1}'), "data": {"a": 1}})
    no("nothing-bound", "neither a digest nor a URL", manifest(subject={"digest": None}), entry={"digest": None})
    no("type-case", "the type differs in one capital", manifest(subject={"type": "application/MCP-server-card+json"}))
    no("entry-no-type", "the entry has no type that the subject's could equal", manifest(), entry={"type": None})
    no("identifier-differs", "signed for another artifact of the same publisher", manifest(subject={"identifier": "urn:air:publisher.example:tools/other:server"}))
    bare = sign({"contributor": PUB}, PUB)
    no("no-subject", "signed, but without a subject", bare)
    no("sha1", "a digest algorithm shorter than SHA-256, correct on both sides", manifest(subject={"digest": sha(ARTIFACT, "sha1")}), entry={"digest": sha(ARTIFACT, "sha1")})

    no("signer-not-contributor", "a correct signature under another name than the contributor's", sign({"contributor": PUB, "subject": SUBJECT}, OTHER))
    no("claims-to-be-publisher", "signed with somebody else's key and kid under the publisher's name", sign({"contributor": PUB, "subject": SUBJECT}, OTHER, signer=PUB))
    no("foreign-key-right-kid", "the kid is the publisher's and the key is not", manifest(private=key(OTHER)))
    no("kid-bare-did", "the kid has no fragment", manifest(header={"kid": PUB}))
    no("kid-empty-fragment", "the kid has an empty fragment", manifest(header={"kid": PUB + "#"}), docs={
        did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB)), ident=PUB + "#")], assertionMethod=[PUB + "#"])})
    no("kid-with-path", "the kid has a path", manifest(header={"kid": PUB + "/keys#key-1"}), docs={
        did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB)), ident=PUB + "/keys#key-1")], assertionMethod=[PUB + "/keys#key-1"])})
    no("kid-relative", "the kid is only a fragment", manifest(header={"kid": "#key-1"}))
    no("kid-missing", "the header has no kid", manifest(header={"kid": None}))
    no("typ-missing", "the header has no typ", manifest(header={"typ": None}))
    no("typ-catalog", "the signature was made for a catalog", manifest(typ=CATALOG_TYP))
    no("typ-twice", "typ stands twice; a reader that does not refuse that keeps the last one, which is the catalog's", manifest(
        raw_header='{"alg":"ES256","kid":"%s#key-1","typ":"%s","typ":"%s"}' % (PUB, MANIFEST_TYP, CATALOG_TYP)))
    no("typ-prefixed", "typ with application/ in front is not the exact value", manifest(typ="application/" + MANIFEST_TYP))
    no("alg-none", "alg is none and the signature is correct", manifest(header={"alg": "none"}))
    no("alg-es384", "alg names another algorithm", manifest(header={"alg": "ES384"}))
    no("b64-true", "b64 stands in the header, even with its default value", manifest(header={"b64": True}))
    no("crit-unknown", "a critical parameter the reader does not know", manifest(header={"crit": ["exp"], "exp": 1900000000}))
    no("header-jwk", "the header brings a key, although the DID document would verify it", manifest(header={"jwk": jwk(key(PUB))}))
    no("header-jku", "the header points at a key set, although the DID document would verify it", manifest(header={"jku": "https://publisher.example/jwks.json"}))
    attached = manifest()
    head, _, sig = attached["signature"]["jws"].split(".")
    attached["signature"]["jws"] = "%s.%s.%s" % (head, b64(jcs(payload_of(attached)).encode()), sig)
    no("payload-attached", "the payload was left inside the JWS", attached)
    broken = manifest()
    broken["signature"]["jws"] += "\n"
    no("jws-newline", "a line break after the signature; base64url in a JWS has none", broken)
    der = manifest()
    r, s = (int.from_bytes(x, "big") for x in (decode_sig(der)[:32], decode_sig(der)[32:]))
    der["signature"]["jws"] = "%s..%s" % (head, b64(der_of(r, s)))
    no("der-signature", "the signature is in ASN.1 DER, not the 64 bytes of JWS", der)
    no("not-canonical", "signed over the manifest as it is written, not over its canonical form",
       manifest(over=lambda o: json.dumps(payload_of(o), indent=1)))
    no("jws-member-signed", "the signer left an empty jws inside the signed object",
       manifest(over=lambda o: jcs(dict(payload_of(o), signature=dict(payload_of(o)["signature"], jws="")))))
    no("nested-names-dropped", "the signer left out members named jws further down as well",
       manifest(body={"extensions": {"com.publisher.archive": {"jws": "kept", "n": 1}}},
                over=lambda o: jcs(dict(payload_of(o), extensions={"com.publisher.archive": {"n": 1}}))))
    no("codepoint-key-order", "signed with members sorted by code point",
       manifest(body={"extensions": {"com.publisher.keys": {"\ufb33": 3, "\U0001f600": 5}}},
                over=lambda o: json.dumps(payload_of(o), sort_keys=True, separators=(",", ":"), ensure_ascii=False)))
    no("lone-surrogate", "half a surrogate pair cannot be canonicalized, whatever a reader puts in its place",
       manifest(body={"extensions": {"com.publisher.note": "\ufffd"}}), text=[('"com.publisher.note": "\ufffd"', '"com.publisher.note": "\\ud83d"')])
    no("number-too-large", "a number that is not a finite double cannot be canonicalized",
       manifest(body={"extensions": {"com.publisher.n": None}}), text=[('"com.publisher.n": null', '"com.publisher.n": 1e400')])

    no("did-gone", "the DID document cannot be fetched", manifest(), docs={did_url(PUB): None})
    no("did-not-json", "the DID document is a web page", manifest(), docs={did_url(PUB): "<!doctype html><title>moved</title>"})
    no("did-other-id", "the DID document is about somebody else", manifest(), docs={did_url(PUB): did_doc(PUB, id=OTHER)})
    no("key-listed-only", "the key is in the document and nothing authorizes it to assert", manifest(), docs={did_url(PUB): did_doc(PUB, assertionMethod=[])})
    no("key-authentication-only", "the key may authenticate, not assert", manifest(), docs={
        did_url(PUB): did_doc(PUB, assertionMethod=None, authentication=[PUB + "#key-1"])})
    no("key-rotated-out", "the publisher has replaced the key", manifest(), docs={did_url(PUB): did_doc(PUB, [
        method(PUB, jwk(key("next key")), ident=PUB + "#key-2")], assertionMethod=[PUB + "#key-2"])})
    no("key-replaced-same-id", "another key stands under the same id", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key("next key")))])})
    no("two-methods-one-id", "two verification methods carry the id", manifest(), docs={did_url(PUB): did_doc(PUB, [
        method(PUB, jwk(key(PUB))), method(PUB, jwk(key("next key")))])})
    no("foreign-controller", "somebody else controls the key", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB)), controller=OTHER)])})
    p384 = ec.derive_private_key(7, ec.SECP384R1())
    n = p384.public_key().public_numbers()
    no("key-p384", "the key is on another curve", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, {
        "kty": "EC", "crv": "P-384", "x": b64(n.x.to_bytes(48, "big")), "y": b64(n.y.to_bytes(48, "big"))})])})
    d = b64(key(PUB).private_numbers().private_value.to_bytes(32, "big"))
    no("key-private", "the document publishes the private key as well", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB), d=d))])})
    no("key-use-enc", "the key is meant for encryption", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB), use="enc"))])})
    no("key-ops-sign", "key_ops does not permit verify", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB), key_ops=["sign"]))])})
    no("key-alg-es384", "the key names another algorithm", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, jwk(key(PUB), alg="ES384"))])})
    no("key-no-jwk", "the method carries no publicKeyJwk", manifest(), docs={did_url(PUB): did_doc(PUB, [method(PUB, None, publicKeyMultibase="zDnaeSampleOnly")])})

    for ident, note, did, url in (
            ("did-path", "a DID with a path is not a root did:web", PUB + ":agents", "https://publisher.example/agents/did.json"),
            ("did-port", "a DID with a port", PUB + "%3A8443", "https://publisher.example:8443/.well-known/did.json"),
            ("did-ip", "a DID with an IP address", "did:web:192.0.2.7", "https://192.0.2.7/.well-known/did.json"),
            ("did-capital", "a DID with a capital in its domain", "did:web:Publisher.example", "https://Publisher.example/.well-known/did.json"),
            ("did-root-dot", "a DID with the dot of the root at its end", PUB + ".", "https://publisher.example./.well-known/did.json"),
            ("did-u-label", "an internationalized domain in Unicode", "did:web:b\u00fccher.example", "https://b\u00fccher.example/.well-known/did.json")):
        no(ident, note, manifest(did), docs={url: did_doc(did, [method(did, jwk(key(did)))])})
    by_key = did_key(key(PUB))
    no("did-key", "a DID of another method, which carries its key itself", manifest(by_key, private=key(PUB), header={
        "kid": "%s#%s" % (by_key, by_key[len("did:key:"):])}))
    no("profile-case", "a profile is compared exactly", manifest(profile="DID-WEB-V1"))
    no("profile-unknown", "a profile the reader does not know, with a signature that did-web-v1 would accept", manifest(profile="https://publisher.example/profiles/v7"))

    no("expired", "the endorsement has ended", manifest(expires="2026-12-26T00:00:00Z"))
    no("expires-now", "it ends in this second", manifest(expires=NOW))
    no("offset-behind", "expiresAt is half an hour behind, though its text sorts after now", manifest(expires="2026-12-27T08:30:00+09:00"))
    no("not-yet", "issued tomorrow", manifest(issued="2026-12-28T00:00:00Z"))
    no("issued-date-only", "issuedAt is a date without a time", manifest(issued="2026-12-01"))
    no("issued-no-offset", "issuedAt has no offset", manifest(issued="2026-12-01T09:00:00"))
    no("issued-short-hour", "the hour is written with one digit", manifest(issued="2026-12-01T9:00:00Z"))
    no("issued-no-such-day", "issuedAt names a day that does not exist", manifest(issued="2026-02-30T09:00:00Z"))
    no("issued-missing", "no issuedAt", manifest(more={"issuedAt": None}, over=lambda o: (o["signature"].pop("issuedAt"), jcs(payload_of(o)))[1]))
    no("expires-not-a-time", "expiresAt cannot be read", manifest(expires="next year"))
    no("expires-empty", "expiresAt is an empty text: the member is there and names no time", manifest(expires=""))
    no("expires-null", "expiresAt is null: the member is there and names no time", manifest(more={"expiresAt": None}))
    no("duplicate-last-counts", "a member stands twice; a reader that does not refuse that keeps the last one, which does not match",
       manifest(), text=[('   "digest": "%s",\n   "trustManifests"' % ENTRY["digest"],
                          '   "digest": "%s",\n   "digest": "%s",\n   "trustManifests"' % (ENTRY["digest"], sha("something else")))])


def der_of(r, s):
    def integer(x):
        raw = x.to_bytes(33, "big").lstrip(b"\0")
        raw = b"\0" + raw if raw[0] & 0x80 else raw
        return b"\x02" + bytes([len(raw)]) + raw
    body = integer(r) + integer(s)
    return b"\x30" + bytes([len(body)]) + body


def extensions():
    policy = "https://ai-catalog.org/extensions/policy-urls"
    value = {"privacyPolicyUrl": "https://publisher.example/privacy", "termsOfServiceUrl": "https://publisher.example/terms"}
    note = "com.publisher.note"

    def ext(ident, what, expected, chosen, present, keys=None, change=None, endorsement=PUBLISHER, **how):
        m = manifest(subject={"extensionDigests": chosen}, **how)
        case(ident, what, {"manifests": [endorsement], "extensions": expected}, [change(m) if change else m],
             entry={"extensions": present}, group="extensions", ask=sorted(keys or expected))

    ext("ext-match", "the selected extension is the one that was signed", {policy: "match"}, {policy: sha(jcs(value))}, {policy: value})
    ext("ext-changed", "the extension was changed: its binding fails and the endorsement of the artifact stands", {policy: "failed"},
        {policy: sha(jcs(value))}, {policy: dict(value, termsOfServiceUrl="https://other.example/terms")})
    ext("ext-one-of-two", "one binding fails and the other still holds", {policy: "match", note: "failed"},
        {policy: sha(jcs(value)), note: sha('"checked"')}, {policy: value, note: "unchecked"})
    ext("ext-not-selected", "an extension the manifest does not select is not authenticated by it", {policy: "match", note: "not_selected"},
        {policy: sha(jcs(value))}, {policy: value, note: "whatever"})
    ext("ext-missing", "the manifest selects an extension that the entry does not have", {policy: "failed"}, {policy: sha(jcs(value))}, {note: "x"})
    ext("ext-null", "null is a value, not a missing member", {note: "match"}, {note: sha("null")}, {note: None})
    ext("ext-key-case", "keys are compared without folding case", {"com.Publisher.note": "failed", note: "not_selected"},
        {"com.Publisher.note": sha('"x"')}, {note: "x"})
    inner = {"signature": {"jws": "a..b"}, "additionalSignatures": [1], "z": 1, "a": 4.50}
    ext("ext-nested-names", "nothing is left out of an extension before it is hashed", {note: "match"}, {note: sha(jcs(inner))}, {note: inner})
    ext("ext-sha1", "a digest algorithm shorter than SHA-256", {note: "failed"}, {note: sha('"x"', "sha1")}, {note: "x"})
    ext("ext-none-selected", "an empty map selects nothing", {note: "not_selected"}, {}, {note: "x"})

    def swap(m):
        m["subject"]["extensionDigests"][note] = sha('"y"')
        return m
    ext("ext-digest-swapped", "the extension and its digest were both replaced after signing: the signature is gone, so nothing is authenticated",
        {note: "failed"}, {note: sha('"x"')}, {note: "y"}, change=swap, endorsement=NONE)
    ext("ext-expired", "the extension matches and the endorsement has ended", {note: "failed"}, {note: sha('"x"')}, {note: "x"},
        endorsement=NONE, expires="2026-12-26T00:00:00Z")


def catalogs():
    def cat(ident, note, expected, change=None, before=None, did=HOST, **how):
        def build(c):
            if before:
                before(c)
            c = sign(c, did, how.pop("typ", CATALOG_TYP), **how)
            if change:
                change(c)
            return c
        case(ident, note, {"catalog": expected}, [manifest()], group="catalog", catalog=build)

    def host(value):
        def f(c):
            if value is None:
                del c["host"]["identifier"]
            else:
                c["host"]["identifier"] = value
        return f

    cat("cat-plain", "the operator named in host.identifier signs the whole catalog", "operator")
    cat("cat-unknown-members", "members the specification does not define are part of what is signed", "operator", before=lambda c: c.update(zone="eu"))
    cat("cat-additional-signatures", "the catalog's own reserved member is not part of what is signed", "operator",
        change=lambda c: c.update(additionalSignatures={"x": 1}))
    cat("cat-manifest-additional", "the same member inside a manifest is part of what the catalog signs", NONE,
        change=lambda c: c["entries"][0]["trustManifests"][0].update(additionalSignatures=[]))
    cat("cat-manifest-removed", "a contribution was taken out", NONE, change=lambda c: c["entries"][0].pop("trustManifests"))
    cat("cat-entry-text", "the display name of an entry was changed", NONE, change=lambda c: c["entries"][0].update(displayName="Official reader"))
    cat("cat-entry-order", "two entries changed places", NONE,
        before=lambda c: c["entries"].append({"identifier": "urn:air:other.example:b", "type": TYPE, "url": "https://other.example/b.json"}),
        change=lambda c: c["entries"].reverse())
    cat("cat-typ-manifest", "the signature was made for a trust manifest", NONE, typ=MANIFEST_TYP)
    cat("cat-no-host-identifier", "signed, and the catalog does not say who operates it", NONE, before=host(None))
    cat("cat-other-host", "signed by somebody else than the operator it names", NONE, before=host(PUB))
    cat("cat-host-case", "the operator is compared exactly", NONE, before=host("did:web:Registry.example"))
    cat("cat-expired", "the endorsement of the catalog has ended", NONE, expires="2026-12-26T00:00:00Z")


def build():
    CASES.clear()
    accepted()
    refused()
    extensions()
    catalogs()
    ids = [c["id"] for c in CASES]
    where = [(i, s) for s, named in SECTIONS.items() for i in named.split()]
    if sorted(ids) != sorted(i for i, _ in where) or len(set(ids)) != len(ids):
        raise ValueError("not every case stands once in SECTIONS: %s" % sorted(set(ids) ^ {i for i, _ in where}))
    for c in CASES:
        c["section"] = dict(where)[c["id"]]
    return {"schema": "hs-tsunagi-ai-catalog-trust-corpus-v0", "name": NAME, "specification": SPEC,
            "rules": "tools/ai_catalog_trust/SPEC.md", "cases": CASES}


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=True) + "\n"
    if sys.argv[1:] == ["--check"]:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                sys.exit("%s differs from what build_corpus.py builds" % OUT)
        print("%s is what build_corpus.py builds" % NAME)
        return
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    groups = {}
    for c in CASES:
        groups[c["group"]] = groups.get(c["group"], 0) + 1
    print("%d cases %s sha256 %s" % (len(CASES), groups, hashlib.sha256(text.encode()).hexdigest()))


if __name__ == "__main__":
    main()
