"""Checks of vr_scitt_03.py on signatures, certificates, a log and records made here, offline:

    python3 -I -B tools/vr_scitt/selftest.py

Every key below is made for this test. One set of evidence is good in every point; each check then breaks one point of RULE.md
and says what the checker must answer. No file of the vectors' repository is used."""
import base64
import datetime
import hashlib
import importlib.util
import json
import os
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, utils
from cryptography.x509.oid import NameOID

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("vr_scitt_03", os.path.join(HERE, "vr_scitt_03.py"))
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)

UTC = datetime.timezone.utc
PUB, AGENT, WRITER = "https://pub.example", "https://agent.example", "https://writer.example"
SAN, AT, BOUND = "https://ci.example/pub/list.yml", 1795000000, "2026-12-16T00:00:00Z"
count, bad = [0], []
sha = lambda b: hashlib.sha256(b).hexdigest()
b64 = lambda b: base64.b64encode(b).decode()
js = lambda x: json.dumps(x, sort_keys=True, separators=(",", ":")).encode()
ed = lambda name: ed25519.Ed25519PrivateKey.from_private_bytes(hashlib.sha256(name.encode()).digest())
p256 = lambda name: ec.derive_private_key(int.from_bytes(hashlib.sha256(name.encode()).digest(), "big") >> 1, ec.SECP256R1())
raw = lambda k: k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
pem = lambda k: k.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def ok(name, got, want):
    count[0] += 1
    if got != want:
        bad.append(name)
        print("FAIL %s: got %r, want %r" % (name, got, want))


# ---- writing CBOR and COSE ---------------------------------------------------------------------------------------------

def head(major, n, size=0):
    if not size and n < 24:
        return bytes([major << 5 | n])
    for info, width in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if n < 1 << 8 * width and width >= size:
            return bytes([major << 5 | info]) + n.to_bytes(width, "big")


def cbor(x):
    if x is None:
        return b"\xf6"
    if isinstance(x, bool):
        return b"\xf5" if x else b"\xf4"
    if isinstance(x, int):
        return head(0, x) if x >= 0 else head(1, -1 - x)
    if isinstance(x, bytes):
        return head(2, len(x)) + x
    if isinstance(x, str):
        return head(3, len(x.encode())) + x.encode()
    if isinstance(x, list):
        return head(4, len(x)) + b"".join(cbor(v) for v in x)
    return head(5, len(x)) + b"".join(cbor(k) + cbor(v) for k, v in x.items())


def cose(key, iss, payload, tag=b"\xd2", alg=None, cnf=None, header=None, signed=None, attached=True, flip=False, outer=None,
         under=None):
    """A COSE_Sign1. The names after payload change one point each."""
    if isinstance(key, ed25519.Ed25519PrivateKey):
        own, number = {1: 1, -1: 6, -2: raw(key)}, -8
    else:
        n = key.public_key().public_numbers()
        own, number = {1: 2, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")}, -7
    h = {1: number if alg is None else alg, 15: {1: iss, 8: {1: own if cnf is None else cnf}}}
    h = h if header is None else header(h)
    protected = h if isinstance(h, bytes) else cbor(h)
    context = b"\x84" + cbor("Signature1") + cbor(protected) + cbor(b"") + cbor(payload if signed is None else signed)
    who = key if under is None else under
    if isinstance(who, ed25519.Ed25519PrivateKey):
        sig = who.sign(context)
    else:
        r, s = utils.decode_dss_signature(who.sign(context, ec.ECDSA(hashes.SHA256())))
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    if flip:
        sig = sig[:-1] + bytes([sig[-1] ^ 1])
    body = cbor([protected, {}, payload if attached else None, sig]) if outer is None else outer(protected, payload, sig)
    return tag + body


# ---- a certificate authority, a log and a bundle ------------------------------------------------------------------------

CA, REKOR, LEAF = p256("the authority"), p256("the log"), p256("the list's signer")


def certificate(key=LEAF, ca=CA, issuer="an authority", san=SAN, start=AT - 300, end=AT + 300, kind="uri"):
    name = lambda s: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, s)])
    b = x509.CertificateBuilder().subject_name(name("a leaf")).issuer_name(name(issuer)).public_key(key.public_key()) \
        .serial_number(7).not_valid_before(datetime.datetime.fromtimestamp(start, UTC)) \
        .not_valid_after(datetime.datetime.fromtimestamp(end, UTC))
    if san is not None:
        n = {"uri": x509.UniformResourceIdentifier, "mail": x509.RFC822Name}[kind](san)
        b = b.add_extension(x509.SubjectAlternativeName([n]), critical=True)
    return b.sign(ca, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)


def authority(key=CA, name="an authority"):
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    return x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(key.public_key()).serial_number(1) \
        .not_valid_before(datetime.datetime.fromtimestamp(AT - 10 ** 7, UTC)) \
        .not_valid_after(datetime.datetime.fromtimestamp(AT + 10 ** 8, UTC)).sign(key, hashes.SHA256()) \
        .public_bytes(serialization.Encoding.PEM).decode()


def bundle(data, at=AT, cert=None, signer=LEAF, log=REKOR, log_id=None, entry=None, over=None, after=None, text=None, body=None):
    cert = certificate(start=at - 300, end=at + 300) if cert is None else cert
    sig = signer.sign(data, ec.ECDSA(hashes.SHA256()))
    e = {"apiVersion": "0.0.1", "kind": "hashedrekord",
         "spec": {"data": {"hash": {"algorithm": "sha256", "value": sha(data)}},
                  "signature": {"content": b64(sig), "publicKey": {"content": b64(cert)}}}}
    if entry:
        entry(e)
    pl = {"body": b64(js(e) if body is None else body), "integratedTime": at, "logID": log_id or sha(REKOR.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)), "logIndex": 41}
    set_ = log.sign(js(pl if over is None else dict(pl, **over)), ec.ECDSA(hashes.SHA256()))
    b = {"base64Signature": b64(sig), "cert": b64(cert), "rekorBundle": {"Payload": pl, "SignedEntryTimestamp": b64(set_)}}
    if after:
        after(b)
    return json.dumps(b).encode() if text is None else text(json.dumps(b)).encode()


# ---- one good record ---------------------------------------------------------------------------------------------------

D = lambda n: "sha256:" + sha(n.encode())
LIST = {"key": PUB + "/keys.json", "sequence": 9, "digests": {"rent": [{"digest": D("r1")}, {"digest": D("r2")}],
                                                             "rate": [{"digest": D("x1")}]},
        "test_vectors": {"probe": [{"digest": D("p1")}]}}
REF = lambda sub, d, iss=PUB: {"iss": iss, "sub": sub, "digest": D(d)}
RELIED = [REF(PUB + "/figures/rent.json", "r1"), REF(PUB + "/figures/rate", "x1"), REF(PUB + "/t/probe.json", "nobody")]
ROW = lambda r, state, figure, position, entries, shown: dict(r, state=state, figure=figure, position=position, entries=entries,
                                                              receipt_before_next_revision=shown)
ROWS = [ROW(RELIED[0], "superseded", "rent", 1, 2, "not shown"), ROW(RELIED[1], "current", "rate", 1, 1, "no later revision listed"),
        ROW(RELIED[2], "unrecognized", "probe", None, 1, "not applicable")]
AGENT_KEY, WRITER_KEY = ed("the agent"), p256("the writer")


def point(k):
    n = k.public_key().public_numbers()
    return "%064x%064x" % (n.x, n.y)


ANCHORS = {"statement_keys": {AGENT: [raw(AGENT_KEY).hex()], "https://ec.example": [point(p256("the other agent"))]},
           "writers": {WRITER: {"2026": point(WRITER_KEY)}}, "digest_list_signers": {PUB: SAN},
           "rekor_public_key_pem": pem(REKOR.public_key()).decode(), "fulcio_chain_pem": [authority()]}
POLICY = {"judgement_kinds": [], "formats": [V.COSE, V.PAYLOAD, V.BUNDLE, V.LIST], "citation_depth": 0,
          "inputs_from_evidence_only": True}


def build(lst=LIST, relied=RELIED, rows=None, receipt=None, bundles=None, formats=(V.COSE, V.PAYLOAD, V.BUNDLE, V.LIST), payload=None,
          change=None, container=None, more=(), drop=(), policy=None, anchors=None, bound=BOUND, sequence=9, list_bytes=None):
    """(state, steps, whether the container shows the record) for evidence made of these parts."""
    payload = js({"relied": relied}) if payload is None else payload
    receipt = cose(AGENT_KEY, AGENT, payload) if receipt is None else receipt(payload)
    lst = js(lst) if list_bytes is None else list_bytes
    bundles = [bundle(lst)] if bundles is None else bundles(lst)
    cited = [receipt, payload, bundles[0], lst]
    r = {"v": "verdict-record/1", "kind": "rule-result", "key": "k", "version": 1, "writer": WRITER,
         "body": {"claim": {"text": "c"}}, "evidence": [{"sha256": sha(b), "format": f} for b, f in zip(cited, formats)],
         "check": {"rule": V.RULE, "inputs": {"list": {"evidence": 3, "pointer": ""}, "relied": {"evidence": 1, "pointer": "/relied"}},
                   "result": {"list_sequence": sequence, "relied": ROWS if rows is None else rows}}}
    if change:
        change(r)
    rec = js(r)
    con = js({"statement_b64": b64(cose(WRITER_KEY, WRITER, rec))}) if container is None else container(rec)
    items = {sha(b): b for b in [*cited, *bundles, *more] if sha(b) not in {sha(cited[i]) for i in drop}}
    out = V.check(rec, con, items, policy or POLICY, anchors or ANCHORS, bound)
    return out["state"], "/".join(out["steps"][k] for k in "123") if out["steps"] else None, out["container"] == "shows the record"


GOOD, LOST = ("released", "PASS/PASS/PASS", True), ("held", "PASS/NOT RUN/NOT RUN", True)
with_ = lambda d, **k: dict(d, **k)


def statements():
    ok("everything in order", build(), GOOD)
    st = lambda **k: lambda p: cose(AGENT_KEY, AGENT, p, **k)
    other, two = ed("somebody"), p256("the other agent")
    ok("the receipt untagged", build(receipt=st(tag=b"")), GOOD)
    ok("a receipt under ES256", build(receipt=lambda p: cose(two, "https://ec.example", p)), GOOD)
    for name, f in (("another tag", st(tag=b"\xd1")), ("one bit of the signature", st(flip=True)), ("no payload in it", st(attached=False)),
                    ("signed over another payload", st(signed=b"{}")), ("alg ES256 with an Ed25519 key", st(alg=-7)),
                    ("an algorithm the format does not name", st(alg=-35)), ("signed by somebody else", st(under=other)),
                    ("a key the anchors do not hold", lambda p: cose(other, AGENT, p)),
                    ("an anchored key under another iss", lambda p: cose(AGENT_KEY, "https://else.example", p)),
                    ("the other agent's key under this iss", lambda p: cose(two, AGENT, p)),
                    ("an ES256 signature in DER", lambda p: cose(two, "https://ec.example", p, outer=lambda h, b, s: cbor(
                        [h, {}, b, utils.encode_dss_signature(int.from_bytes(s[:32], "big"), int.from_bytes(s[32:], "big"))]))),
                    ("the two halves of an ES256 signature with a zero between them", lambda p: cose(two, "https://ec.example", p, outer=lambda
                        h, b, s: cbor([h, {}, b, s[:32] + b"\x00" + s[32:]]))),
                    ("a P-256 key given by x and a sign", lambda p: cose(two, "https://ec.example", p, cnf={
                        1: 2, -1: 1, -2: two.public_key().public_numbers().x.to_bytes(32, "big"), -3: b""})),
                    ("the protected header not wrapped in bytes", st(outer=lambda h, b, s: b"\x84" + h + cbor({}) + cbor(b) + cbor(s))),
                    ("no cnf", st(header=lambda h: {1: h[1], 15: {1: AGENT}})), ("no CWT claims", st(header=lambda h: {1: h[1]})),
                    ("no iss", st(header=lambda h: {1: h[1], 15: {8: h[15][8]}})),
                    ("the algorithm not in the protected header", st(header=lambda h: {15: h[15]})),
                    ("a header member twice", st(header=lambda h: head(5, 3) + cbor(1) + cbor(-8) + cbor(h)[1:])),
                    ("bytes after the protected map", st(header=lambda h: cbor(h) + b"\x00")),
                    ("an array of five", st(outer=lambda h, b, s: cbor([h, {}, b, s, 1]))),
                    ("the unprotected header not a map", st(outer=lambda h, b, s: cbor([h, [], b, s]))),
                    ("bytes after it", st(outer=lambda h, b, s: cbor([h, {}, b, s]) + b"\x00")),
                    ("cut short", st(outer=lambda h, b, s: cbor([h, {}, b, s])[:-1])),
                    ("a payload of indefinite length", st(outer=lambda h, b, s: b"\x84" + cbor(h) + b"\xa0\x5f" + cbor(b) + b"\xff" + cbor(s)))):
        ok("the receipt: " + name, build(receipt=f), LOST)
    ok("long heads in the receipt's CBOR", build(receipt=st(outer=lambda h, b, s: head(4, 4, 8) + head(2, len(h), 4) + h + head(5, 0, 2)
                                                            + head(2, len(b), 8) + b + head(2, len(s), 2) + s)), GOOD)
    for n in (1, 23, 24, 255, 256, 65535, 65536):
        ok("a payload of %d bytes" % n, V.statement(cose(AGENT_KEY, AGENT, b"p" * n), lambda iss: ANCHORS["statement_keys"][iss])[1], b"p" * n)
    off = {1: 2, -1: 1, -2: bytes(31) + b"\x05", -3: bytes(31) + b"\x05"}
    try:
        V.statement(cose(two, "https://ec.example", b"{}", cnf=off), lambda iss: [(off[-2] + off[-3]).hex()])
        ok("an anchored key that is no point of the curve", "accepted", "refused")
    except V.No:
        ok("an anchored key that is no point of the curve", "refused", "refused")
    spare = cose(two, "https://ec.example", js({"relied": RELIED}))
    ok("the payload carried by another statement, which the record does not cite, while the cited one is broken",
       build(receipt=st(flip=True), more=[spare]), ("held", "PASS/NOT RUN/PASS", True))
    f = (V.PAYLOAD, V.PAYLOAD, V.BUNDLE, V.LIST)
    ok("the payload cited twice, carried by a statement that the record does not cite",
       build(receipt=lambda p: p, formats=f, more=[spare]), GOOD)
    ok("the payload cited, no statement held", build(receipt=lambda p: p, formats=f), LOST)


def bundles():
    one = lambda **k: lambda lst: [bundle(lst, **k)]
    half = ("held", "PASS/NOT RUN/NOT RUN", True)
    now = AT + 90
    ok("integratedTime at the start of the certificate", build(bundles=one(cert=certificate(start=AT, end=AT + 600))), GOOD)
    ok("integratedTime at the end of the certificate", build(bundles=one(cert=certificate(start=AT - 600, end=AT))), GOOD)
    mail = with_(ANCHORS, digest_list_signers={PUB: "list@pub.example"})
    ok("a signer named by mail address", build(bundles=one(cert=certificate(san="list@pub.example", kind="mail")), anchors=mail), GOOD)
    ok("two anchored authorities, the second signed", build(anchors=with_(ANCHORS, fulcio_chain_pem=[authority(p256("z"), "z"), authority()])),
       GOOD)
    wrong = p256("somebody")

    def put(*path, to):
        def f(e):
            for p in path[:-1]:
                e = e[p]
            e[path[-1]] = to(e[path[-1]]) if callable(to) else to
        return f
    for name, k in (("the log is another one", dict(log_id=sha(b"z"))), ("the timestamp signed by another key", dict(log=wrong)),
                    ("the timestamp over another time", dict(over={"integratedTime": now})),
                    ("the timestamp over another index", dict(over={"logIndex": 42})),
                    ("the timestamp over another body", dict(over={"body": "e30="})),
                    ("an entry of another kind", dict(entry=put("kind", to="intoto"))),
                    ("another hash algorithm", dict(entry=put("spec", "data", "hash", "algorithm", to="sha512"))),
                    ("a hash in upper case", dict(entry=put("spec", "data", "hash", "value", to=str.upper))),
                    ("the entry names another signature", dict(entry=put("spec", "signature", "content", to=b64(b"z")))),
                    ("the entry names another certificate",
                     dict(entry=put("spec", "signature", "publicKey", "content", to=b64(certificate(wrong))))),
                    ("the bundle names another certificate", dict(after=put("cert", to=b64(certificate(wrong))))),
                    ("the bundle names another signature", dict(after=put("base64Signature", to=b64(b"z")))),
                    ("a certificate that no anchored authority signed", dict(cert=certificate(ca=wrong))),
                    ("a certificate that names another issuer", dict(cert=certificate(issuer="z"))),
                    ("one second before the certificate", dict(cert=certificate(start=AT + 1, end=AT + 600))),
                    ("one second after the certificate", dict(cert=certificate(start=AT - 600, end=AT - 1))),
                    ("another signer", dict(cert=certificate(san=SAN + "x"))), ("no subject alternative name", dict(cert=certificate(san=None))),
                    ("signed with another key than the certificate's", dict(signer=wrong)),
                    ("integratedTime as a string", dict(over={"integratedTime": str(AT)}, after=put("rekorBundle", "Payload", "integratedTime",
                                                                                                    to=str(AT)))),
                    ("a log entry that is not JSON", dict(body=b"{")), ("a hash that is not hex", dict(entry=put("spec", "data", "hash", "value", to="z" * 64))),
                    ("a certificate that is a number", dict(after=put("cert", to=5))), ("a signature with a line feed in its base64", dict(
                        after=put("base64Signature", to=lambda t: t[:8] + "\n" + t[8:]))),
                    ("a certificate for an Ed25519 key", dict(cert=certificate(ed("the list's signer")))),
                    ("no timestamp", dict(after=lambda b: b["rekorBundle"].pop("SignedEntryTimestamp"))),
                    ("two certificates, the signer's first", dict(cert=certificate() + authority().encode())),
                    ("two certificates, the signer's last", dict(cert=authority().encode() + certificate())),
                    ("a member twice", dict(text=lambda t: t.replace('"cert"', '"cert": "", "cert"', 1)))):
        ok("the bundle: " + name, build(bundles=one(**k)), half)
    ok("the bundle signs another list", build(bundles=lambda lst: [bundle(lst + b" ")]), half)
    late = 1796860801  # 2026-12-10T00:00:01Z
    ok("a bundle later than the record's bound", build(bundles=one(at=late), bound="2026-12-10T00:00:00Z"), half)
    ok("a bundle at the record's bound", build(bundles=one(at=late - 1), bound="2026-12-10T00:00:00Z"), GOOD)
    f = (V.COSE, V.PAYLOAD, V.LIST, V.LIST)
    both = lambda *at: lambda lst: [lst] + [bundle(lst, at=t) for t in at]
    ok("the list with two bundles, one of them in time", build(bundles=both(late + 9, late - 9), formats=f, bound="2026-12-10T00:00:00Z"), GOOD)
    ok("the list with two bundles, both late", build(bundles=both(late + 9, late + 1), formats=f, bound="2026-12-10T00:00:00Z"), half)


def other_types():
    """Every value in a bundle, in its log entry and in a container, and the numbers in a statement's header, each put to a value of
    another type: the checker says that the item does not verify, and never stops."""
    others = (None, True, False, 0, 5, -1, 1.5, 10 ** 400, "", "z", [], ["a"], {}, {"a": "b"})

    def paths(v, at=()):
        yield at
        for k, x in (v.items() if isinstance(v, dict) else ()):
            yield from paths(x, at + (k,))

    def changed(v, at, to):
        return dict(v, **{at[0]: changed(v[at[0]], at[1:], to)}) if at else to

    def refusals(read, v):
        """(how many of the changed values read() refuses, how many there are, the members whose change it takes)"""
        n, total, taken = 0, 0, set()
        for at in paths(v):
            for to in others:
                total += 1
                try:
                    read(changed(v, at, to))
                    taken.add(".".join(at))
                except V.No:
                    n += 1
        return n, total, taken
    lst = js(LIST)
    good = json.loads(bundle(lst))
    entry = json.loads(base64.b64decode(good["rekorBundle"]["Payload"]["body"]))
    n, total, taken = refusals(lambda b: V.bundle(json.dumps(b).encode(), ANCHORS), good)
    ok("a bundle with a value of another type does not verify (%d values)" % total, (n, taken), (total, set()))
    def logged(e):   # the same bundle with this log entry, signed by the log
        pl = dict(good["rekorBundle"]["Payload"], body=b64(json.dumps(e).encode()))
        stamp = b64(REKOR.sign(js(pl), ec.ECDSA(hashes.SHA256())))
        return V.bundle(json.dumps(dict(good, rekorBundle={"Payload": pl, "SignedEntryTimestamp": stamp})).encode(), ANCHORS)
    logged(entry)
    n, total, taken = refusals(logged, entry)
    ok("a log entry with a value of another type does not verify, its apiVersion aside, which is not read (%d values)" % total,
       (total - n, taken), (len(others), {"apiVersion"}))

    def show(c):
        if not V.shown(json.dumps(c).encode(), rec, ANCHORS["writers"])[0]:
            raise V.No("not shown")
    rec = js({"writer": WRITER})
    c = {"statement_b64": b64(cose(WRITER_KEY, WRITER, rec))}
    show(c)
    n, total, taken = refusals(show, c)
    ok("a container with a value of another type shows nothing (%d values)" % total, (n, taken), (total, set()))
    for what, f in (("the key type", lambda h: h[15][8][1].update({1: True})), ("the algorithm", lambda h: h.update({1: True}))):
        ok("true where the header holds a number: " + what, build(receipt=lambda p, f=f: cose(AGENT_KEY, AGENT, p, header=lambda h: (f(h), h)[1])), LOST)


def rules():
    refused = ("refused", "PASS/PASS/FAIL", True)
    row = lambda i, **k: [with_(r, **k) if j == i else r for j, r in enumerate(ROWS)]
    for name, rows in (("superseded written as current", row(0, state="current", receipt_before_next_revision="no later revision listed")),
                       ("a position one further", row(0, position=2)), ("an entry too many", row(1, entries=2)),
                       ("unrecognized written as not comparable", row(2, state="not comparable", figure=None, entries=0)),
                       ("a row missing", ROWS[:2]), ("two rows exchanged", [ROWS[1], ROWS[0], ROWS[2]]),
                       ("a member too many in a row", row(0, note="x"))):
        ok("the result: " + name, build(rows=rows), refused)
    ok("the result: another sequence", build(sequence=8), refused)
    one = lambda r, *a: dict(relied=[r], rows=[ROW(r, *a)])
    rent, na = PUB + "/figures/rent.json", "not applicable"
    L = lambda **k: {"lst": {a: b for a, b in with_(LIST, **k).items() if b is not None}}
    twice = L(digests={"rent": [{"digest": D("r1")}, {"digest": D("r2")}, {"digest": D("r1")}]})
    for name, k in (("another publisher", one(REF(rent, "r1", "https://else.example"), "not comparable", None, None, 0, na)),
                    ("a sub outside the origin", one(REF(PUB + "x/rent", "r1"), "not comparable", None, None, 0, na)),
                    ("the key's host in another case", {**one(REF(rent, "r1"), "not comparable", None, None, 0, na), **L(key="https://PUB.example/k")}),
                    ("a key over http", {**one(REF(rent, "r1"), "not comparable", None, None, 0, na), **L(key="http://pub.example/k")}),
                    ("no key", {**one(REF(rent, "r1"), "not comparable", None, None, 0, na), **L(key=None)}),
                    ("an unknown figure", one(REF(PUB + "/figures/none.json", "r1"), "unrecognized", None, None, 0, na)),
                    ("only the last .json goes", one(REF(PUB + "/rent.json.json", "r1"), "unrecognized", None, None, 0, na)),
                    ("the last path segment", one(REF(PUB + "/a/rate/rent", "r2"), "current", "rent", 2, 2, "no later revision listed")),
                    ("no digests, no test_vectors", {**one(REF(rent, "r1"), "unrecognized", None, None, 0, na), **L(digests=None, test_vectors=None)}),
                    ("the same digest first and last", {**one(REF(rent, "r1"), "current", "rent", 1, 3, "no later revision listed"), **twice}),
                    ("the same digest twice, and another last", {**one(REF(rent, "r1"), "superseded", "rent", 1, 3, "not shown"),
                                                                 **L(digests={"rent": [{"digest": D("r1")}, {"digest": D("r1")}, {"digest": D("r2")}]})}),
                    ("a digest in upper case", {**one(REF(rent, "r1"), "unrecognized", "rent", None, 1, na),
                                                **L(digests={"rent": [{"digest": D("r1").upper()}]})}),
                    ("elements that are not entries count", {**one(REF(rent, "r1"), "superseded", "rent", 3, 4, "not shown"),
                                                             **L(digests={"rent": [5, {"x": 1}, {"digest": D("r1")}, {"digest": 5}]})}),
                    ("a figure in both objects", {**one(REF(rent, "r2"), "current", "rent", 2, 2, "no later revision listed"),
                                                  **L(test_vectors={"rent": [{"digest": D("z")}]})}),
                    ("a figure that is not an array there, and is one in test_vectors", {**one(
                        REF(rent, "r2"), "current", "rent", 1, 1, "no later revision listed"),
                        **L(digests={"rent": 5}, test_vectors={"rent": [{"digest": D("r2")}]})}),
                    ("nothing relied on", dict(relied=[], rows=[]))):
        ok("the rule: " + name, build(**k), GOOD)
    for v, want in ((None, None), ("9", None), (0, 0), (-3, -3), (True, None)):
        ok("the rule: a sequence of %r" % (v,), build(**L(sequence=v), sequence=want), GOOD)
    ok("a sequence of 9.0 is no integer", build(list_bytes=js(LIST).replace(b'"sequence":9', b'"sequence":9.0'), sequence=None), GOOD)
    ok("an input of another type", build(payload=js({"relied": {"iss": 1}})), refused)
    ok("a reference without a digest", build(payload=js({"relied": [{"iss": PUB, "sub": rent}]})), refused)
    ok("a reference with another member, which is not copied", build(payload=js({"relied": [with_(r, note="n") for r in RELIED]})), GOOD)
    ok("a result that copies it", build(payload=js({"relied": [with_(r, note="n") for r in RELIED]}), rows=[with_(r, note="n") for r in ROWS]), refused)
    ok("an input that the rule does not take", build(change=lambda r: r["check"]["inputs"].update(more={"evidence": 3, "pointer": ""})), refused)
    ok("an input missing", build(change=lambda r: r["check"]["inputs"].pop("list")), refused)
    ok("a pointer that does not resolve", build(change=lambda r: r["check"]["inputs"]["relied"].update(pointer="/none"))[1:],
       ("PASS/PASS/FAIL", True))
    ok("a rule that is not held", build(change=lambda r: r["check"].update(rule=V.RULE + "x")), ("held", "PASS/PASS/NOT RUN", True))
    for i, name in enumerate(("receipt", "payload", "bundle", "list")):
        ok("the %s is not held" % name, build(drop=[i]), LOST)
    ok("the policy does not list a format", build(policy=with_(POLICY, formats=[V.COSE, V.PAYLOAD, V.LIST])), ("held", "PASS/NOT RUN/PASS", True))


def containers():
    held = lambda steps="PASS/PASS/PASS": ("held", steps, False)
    con = lambda **k: lambda rec: js({"statement_b64": b64(cose(WRITER_KEY, WRITER, rec, **k))})
    for name, f in (("one bit of the signature", con(flip=True)), ("another payload", lambda rec: js({"statement_b64": b64(cose(WRITER_KEY, WRITER, rec + b" "))})),
                    ("no payload", con(attached=False)), ("a key that is not a writer's", lambda rec: js({"statement_b64": b64(cose(AGENT_KEY, WRITER, rec))})),
                    ("an evidence key and its iss", lambda rec: js({"statement_b64": b64(cose(AGENT_KEY, AGENT, rec))})),
                    ("another iss", lambda rec: js({"statement_b64": b64(cose(WRITER_KEY, WRITER + "x", rec))})),
                    ("no statement", lambda rec: b"{}"), ("not JSON", lambda rec: b"{"), ("not an object", lambda rec: b"[]"),
                    ("a statement that is not base64", lambda rec: b'{"statement_b64":"*"}'),
                    ("a statement twice", lambda rec: con()(rec)[:-1] + b',"statement_b64":""}')):
        ok("the container: " + name, build(container=f), held())
    ok("the container: a statement that is a number", build(container=lambda rec: b'{"statement_b64":5}'), held())
    ok("the container: a line feed in the base64", build(container=lambda rec: con()(rec).replace(b'":"0', b'":"\\n0', 1)), held())
    ok("the container: bytes that are no record", V.shown(con()(b"{"), b"{", ANCHORS["writers"])[0], False)
    two = with_(ANCHORS, writers=with_(ANCHORS["writers"], **{"https://w2.example": {"a": point(WRITER_KEY)}}))
    ok("the container: an anchored writer that is not the record's",
       build(anchors=two, container=lambda rec: js({"statement_b64": b64(cose(WRITER_KEY, "https://w2.example", rec))})), held())
    ok("a container that does not show a record that fails", build(rows=ROWS[:2], container=con(flip=True)), held("PASS/PASS/FAIL"))
    for name, f in (("a member more", lambda r: r.update(more=1)), ("claim with text and ref", lambda r: r["body"]["claim"].update(ref={"sha256": "0" * 64, "format": V.COSE}))):
        ok("a record that the draft refuses, in its writer's container: " + name, build(change=f), ("refused", None, True))
        ok("the same, in a container that does not show it: " + name, build(change=f, container=con(flip=True)), ("held", None, False))
    ok("more members in the container", build(container=lambda rec: con()(rec)[:-1] + b',"receipts":[]}'), GOOD)


def cbor_reader():
    def read(b):
        try:
            return V.cbor(b)
        except V.No:
            return "refused"
    for name, b in (("nothing", b""), ("a break", b"\xff"), ("a reserved head", b"\x1c"), ("a float", b"\xf9\x3c\x00"), ("undefined", b"\xf7"),
                    ("a number cut short", b"\x19\x05"), ("two items", b"\x01\x01"), ("a text that is not UTF-8", b"\x61\xff"), ("a length past the end", b"\x5b" + b"\xff" * 8),
                    ("an array of 2^64 - 1", b"\x9b" + b"\xff" * 8), ("a map key twice, once long", b"\xa2\x01\x01\x18\x01\x01"),
                    ("an array as a map key", b"\xa1\x80\x01"), ("40 arrays deep", b"\x81" * 40 + b"\x01")):
        ok("CBOR: " + name, read(b), "refused")
    ok("CBOR: -1 and -2^64", (read(b"\x20"), read(b"\x3b" + b"\xff" * 8)), (-1, -2 ** 64))
    ok("CBOR: 1 and \"1\" are two keys", read(b"\xa2\x01\x01\x61\x31\x02"), {1: 1, "1": 2})
    ok("CBOR: false, true and null", read(b"\x83\xf4\xf5\xf6"), [False, True, None])
    for t, want in ((0, "1970-01-01T00:00:00Z"), (951782400, "2000-02-29T00:00:00Z"), (4107542399, "2100-02-28T23:59:59Z"), (AT, None)):
        ok("a time from seconds: %d" % t, V.utc(t), want or datetime.datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))


def published():
    """The result file in this folder is the one its bundle signs, and is about the records this checker names."""
    at = os.path.join(os.path.dirname(os.path.abspath(__file__)), "horizon-shield.outsider-check-result")
    raw = open(at + ".json", "rb").read()
    signed = json.load(open(at + ".sigstore.json", encoding="utf-8"))["messageSignature"]["messageDigest"]
    ok("the published result is the file that was signed", (signed["algorithm"], base64.b64decode(signed["digest"]).hex()), ("SHA2_256", sha(raw)))
    ok("it gives one answer for each of the seven records", [r["verdict"] for r in json.loads(raw)["records"]], ["accept"] * 4 + ["held"] * 3)


def main():
    for f in (statements, bundles, other_types, rules, containers, cbor_reader, published):
        f()
    print("%d checks, %d failed" % (count[0], len(bad)))
    return 1 if bad or count[0] < 160 else 0


if __name__ == "__main__":
    sys.exit(main())
