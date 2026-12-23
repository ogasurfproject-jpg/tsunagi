#!/usr/bin/env python3
"""The cards of the measurement, and what each SDK is expected to answer, written down before any SDK is asked.

    make_cards.py --check             build everything in memory and compare it with prediction.json (exit 0: the same)
    make_cards.py --cards DIR         write one file per card into DIR, as the board's adapters read them
    make_cards.py --write             write prediction.json

40 cards in common form are signed once, over the bytes common_form.covered() gives. Each is then changed in up to 17
ways, its signature kept:
  same     the same card written differently (order, white space, escapes): every verifier should still admit it
  inside   a change after which the card is still in common form: every verifier should refuse it
  outside  a change after which it is not: the verifiers are expected to differ, and common_form.py --guard refuses it
And 20 cards that are not in common form carry one signature per distinct byte string (group every): each verifier should
find one it admits. Such a card is accepted everywhere, but not covered everywhere: only common form gives both.

The key is the published test key of a2a-card-sign-v01, derived from a public phrase. It protects nothing. ES256 with
RFC 6979 makes every signature, and so every file, the same on each run. Needs the Python package cryptography.
"""
import argparse
import base64
import copy
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common_form as cf      # noqa: E402
import readings               # noqa: E402

PREDICTION = os.path.join(HERE, "prediction.json")
PHRASE = "HORIZON SHIELD A2A card-signing interop test key v1 (public, test vectors only)"
HEADER = {"alg": "ES256", "kid": "hs-interop-test-v1", "typ": "JOSE"}
ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
WORDS = ("Recipe Agent", "請求書を読む", "naïve café", "cafe\u0301", "😀 tour guide", 'quote " back \\ slash /', "tab\tline\nend",
         "\u2028\u2029 separators", "\x7f\u0080\u00a0", "\x01\x1f", "\uffff\ue000", "a" * 300, "<script>&amp;'", "true", "0", "null")
NAMES = ("mode", "地域", "constructor", "toString", "10", "9", "a.b/c~d", "é", "😀", "\uffee", "x y", "Z", "z", "_", "$ref")
NUMBERS = (0, 1, -1, 3.5, -0.25, 1e-7, 0.000001, 123456.789, 5e-324, 2.5e-300, (1 << 53) - 1, 1 - (1 << 53), 1.5e15, 0.1)


class Draw:
    """The same choices on every Python version."""

    def __init__(self, seed):
        self.state, self.pool = hashlib.sha256(seed.encode()).digest(), b""

    def below(self, n):
        if len(self.pool) < 4:
            self.state = hashlib.sha256(self.state).digest()
            self.pool = self.state
        x, self.pool = int.from_bytes(self.pool[:4], "big"), self.pool[4:]
        return x % n

    def one(self, seq):
        return seq[self.below(len(seq))]

    def chance(self, percent):
        return self.below(100) < percent


def data(d, depth=0):
    """A JSON value with nothing empty in it."""
    k = d.below(7 if depth < 4 else 4)
    if k == 0:
        return d.one(NUMBERS)
    if k == 1:
        return d.chance(50)
    if k < 4:
        return d.one(WORDS)
    if k == 4:
        return [data(d, depth + 1) for _ in range(1 + d.below(3))]
    return {d.one(NAMES): data(d, depth + 1) for _ in range(1 + d.below(4))}


def typed(d, kind, percent):
    """A value of a type of the schema, in common form; optional members are there percent of the time."""
    if kind == "string":
        return d.one(WORDS)
    if kind == "bool":
        return d.chance(50)
    if kind == "Struct":
        return {d.one(NAMES): data(d) for _ in range(1 + d.below(4))}
    if kind[0] == "[":
        return [typed(d, kind[1:-1], percent) for _ in range(1 + d.below(2))]
    if kind[0] == "{":
        return {d.one(NAMES): typed(d, kind[1:-1], percent) for _ in range(1 + d.below(2))}
    fields = cf.SCHEMA[kind]
    if kind in cf.ONE_OF:
        name = d.one(sorted(fields))
        return {name: typed(d, fields[name], percent)}
    while True:
        out = {k: typed(d, r.rstrip("!?"), percent) for k, r in fields.items() if r[-1] == "!" or d.chance(percent)}
        out = {k: v for k, v in out.items() if not (fields[k] == "bool" and v is False)}
        if out:
            return out
        percent = 60


def minimal():
    return {"name": "Common form", "description": "One card, one set of bytes", "version": "1.0.0",
            "supportedInterfaces": [{"url": "https://example.com/a2a/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
            "capabilities": {"streaming": False}, "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
            "skills": [{"id": "probe", "name": "Probe", "description": "Answers a probe", "tags": ["probe"]}]}


def with_scheme(name, value):
    c = minimal()
    c["securitySchemes"] = {"main": {name: value}}
    c["securityRequirements"] = [{"schemes": {"main": {"list": ["read"]}}}]
    return c


def with_params(params):
    c = minimal()
    c["capabilities"] = {"extensions": [{"uri": "https://example.com/ext/v1", "description": "An extension", "required": True, "params": params}]}
    return c


def bases():
    """The 40 cards, as plain values."""
    url = "https://auth.example.com/"
    flows = {"authorizationCode": {"authorizationUrl": url + "a", "tokenUrl": url + "t", "refreshUrl": url + "r", "scopes": {"read": "Read"}, "pkceRequired": True},
             "clientCredentials": {"tokenUrl": url + "t", "scopes": {"read": "Read", "write": "Write"}},
             "deviceCode": {"deviceAuthorizationUrl": url + "d", "tokenUrl": url + "t", "scopes": {"read": "Read"}}}
    deep = "bottom"
    for i in range(27):   # the card, capabilities, extensions, the extension, params and 27 more: 32 open at once
        deep = {"in": deep} if i % 2 else [deep]
    out = [minimal(), with_scheme("apiKeySecurityScheme", {"location": "header", "name": "X-API-Key"}),
           with_scheme("httpAuthSecurityScheme", {"scheme": "Bearer", "bearerFormat": "JWT"}),
           with_scheme("openIdConnectSecurityScheme", {"openIdConnectUrl": url + ".well-known/openid-configuration"}),
           with_scheme("mtlsSecurityScheme", {"description": "Client certificates"})]
    out += [with_scheme("oauth2SecurityScheme", {"flows": {k: v}, "oauth2MetadataUrl": url + "m"}) for k, v in flows.items()]
    out += [with_params({"numbers": list(NUMBERS)}), with_params({k: i + 1 for i, k in enumerate(NAMES)}),
            with_params({"words": list(WORDS), "flags": [True, False]}), with_params({"deep": deep})]
    draw = Draw("common form, 23 December 2026")
    while len(out) < 40:
        c = typed(draw, "AgentCard", 30 + 10 * (len(out) % 6))
        if not cf.findings(text(c).encode()):   # a random card may repeat a depth or miss nothing; keep the ones in form
            out.append(c)
    return out


def text(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def pairs(v):
    """A plain value as common_form.read gives it."""
    if isinstance(v, dict):
        return cf._Pairs((k, pairs(x)) for k, x in v.items())
    if isinstance(v, list):
        return [pairs(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) else v


def canonical(v):
    return cf.jcs(pairs(v)).encode("utf-8")


def variants(c):
    """[(group, name, the card's text without signatures)]"""
    out = [("same", "reversed", json.dumps(turn(c), ensure_ascii=False, indent=2)),
           ("same", "escaped", json.dumps(c, ensure_ascii=True).replace("/", "\\/"))]

    def edit(group, name, f):
        d = copy.deepcopy(c)
        if f(d) is not False:
            out.append((group, name, text(d)))

    def absent(o, k, v):
        if k in o:
            return False
        o[k] = v

    cap, skill, face = (lambda d: d["capabilities"]), (lambda d: d["skills"][0]), (lambda d: d["supportedInterfaces"][0])
    edit("inside", "name", lambda d: d.update(name=d["name"] + "2"))
    edit("inside", "url", lambda d: face(d).update(url=face(d)["url"] + "/other"))
    edit("inside", "streaming", lambda d: cap(d).update(streaming=not cap(d).get("streaming", False)))
    edit("inside", "tag", lambda d: skill(d)["tags"].append("added"))
    edit("inside", "documentation", lambda d: d.update(documentationUrl="https://example.com/other"))
    edit("inside", "interface", lambda d: d["supportedInterfaces"].insert(0, {"url": "https://example.net/", "protocolBinding": "GRPC", "protocolVersion": "1.0"}))
    edit("inside", "extension", lambda d: cap(d).setdefault("extensions", []).append({"uri": "https://example.net/x", "params": {"limit": 0}}))
    edit("outside", "undefined", lambda d: d.update({"x-note": "added"}))
    edit("outside", "undefined-in-skill", lambda d: skill(d).update(priority=1))
    edit("outside", "empty-optional", lambda d: absent(d, "iconUrl", ""))
    edit("outside", "null", lambda d: absent(d, "documentationUrl", None))
    edit("outside", "empty-plain", lambda d: absent(face(d), "tenant", ""))
    edit("outside", "empty-list", lambda d: absent(skill(d), "examples", []))
    edit("outside", "default", lambda d: absent(cap(d)["extensions"][0], "required", False) if "extensions" in cap(d) else False)
    edit("outside", "absent", lambda d: d.pop("description") and None)
    return out


def turn(v):
    if isinstance(v, dict):
        return {k: turn(v[k]) for k in reversed(v)}
    return [turn(x) for x in v] if isinstance(v, list) else v


def signer():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    key = ec.derive_private_key(int.from_bytes(hashlib.sha256(PHRASE.encode()).digest(), "big") % (ORDER - 1) + 1, ec.SECP256R1())
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    protected = b64(text(HEADER).encode())

    def sign(payload):
        r, s = decode_dss_signature(key.sign((protected + "." + b64(payload)).encode(), ec.ECDSA(hashes.SHA256(), deterministic_signing=True)))
        return {"protected": protected, "signature": b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}
    return sign


def build():
    """{card id: (the served card's text, the byte strings its signatures cover)}"""
    sign, out, every = signer(), {}, []
    for n, c in enumerate(bases(), 1):
        payload = cf.covered(text(c).encode())
        signature = text([sign(payload)])
        put = lambda name, t: out.__setitem__(name, (t.rstrip()[:-1] + ',"signatures":' + signature + "}", {payload}))
        put("C%02d-signed" % n, text(c))
        for group, name, t in variants(c):
            put("C%02d-%s-%s" % (n, group, name), t)
            if group == "outside":
                every.append(("C%02d-every-%s" % (n, name), t))
    for name, t in every[::len(every) // 20][:20]:
        payloads = sorted({canonical(f(json.loads(t))) for f in readings.SDKS.values()})
        out[name] = (t[:-1] + ',"signatures":' + text([sign(p) for p in payloads]) + "}", set(payloads))
    return out


def predict(cards):
    """{card id: {"guard": passes or not, SDK: admitted or not}}"""
    out = {}
    for name, (t, payloads) in cards.items():
        v = json.loads(t)
        out[name] = dict({"guard": not cf.findings(t.encode(), guard=True)}, **{s: canonical(f(v)) in payloads for s, f in readings.SDKS.items()})
    return out


def document(cards):
    digest = hashlib.sha256("".join("%s %s\n" % (n, hashlib.sha256(t.encode()).hexdigest()) for n, (t, _) in sorted(cards.items())).encode()).hexdigest()
    columns = ["guard"] + list(readings.SDKS)
    answers = predict(cards)
    return {"what": "What common_form.py --guard says of each card, and what each SDK is expected to answer, written before any SDK was "
                    "asked. One letter per column: y passes or admits, n refuses. make_cards.py builds the cards.",
            "columns": columns, "cards": len(cards), "cards_sha256": digest,
            "answers": {n: "".join("ny"[answers[n][c]] for c in columns) for n in cards}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--cards")
    a = ap.parse_args(argv)
    cards = build()
    doc = json.dumps(document(cards), ensure_ascii=False, indent=1) + "\n"
    if a.cards:
        os.makedirs(a.cards)
        for n, (t, _) in cards.items():
            with open(os.path.join(a.cards, n + ".json"), "w", encoding="utf-8", newline="\n") as f:
                f.write('{"id":"%s","served_card":%s}' % (n, t))
    if a.write:
        with open(PREDICTION, "w", encoding="utf-8", newline="\n") as f:
            f.write(doc)
    with open(PREDICTION, encoding="utf-8") as f:
        same = f.read() == doc
    print("%d cards, prediction.json %s" % (len(cards), "is what they give" if same else "DIFFERS from what they give"))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
