"""A checker of verdict records carried as SCITT Signed Statements, for records that follow draft-wright-verdict-record-03
or -05 and cite the rule and the four formats of scitt-composition/RULE.md.

    python3 -I -B vr_scitt_03.py FOLDER ITEMS_DIR [--bound TIME] [--report OUT.json]

FOLDER holds RULE.md's companions: policy.json, anchors.json, verdicts/ and evidence/. ITEMS_DIR holds the evidence items that
are not in FOLDER, under any file name. An item is found by the SHA-256 of its bytes and never by its name. The reading of the
record itself (strict JSON, canonical form, members, steps) is the one in ../vr05/vr_read_05.py; this file adds what
needs a signature: COSE_Sign1, the Sigstore bundle, and the container.

It was written from RULE.md, policy.json, anchors.json, FETCH.json and the drafts' text. The .py files, results.json and the
README of that folder were not opened. Signatures and certificates are read by the package cryptography (42 or later); CBOR is
read by the decoder below. Nothing is fetched: the program opens no connection.

READINGS lists every place where the text left a choice, and what this checker does there."""
import argparse
import base64
import binascii
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vr05"))
import vr_read_05 as vr  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, utils  # noqa: E402

READINGS = [
    "An item of evidence whose bytes do not parse by its format makes step 2 NOT RUN, as -03 says for an item that does not "
    "verify. (-05 makes it a FAIL. No record here has such an item.)",
    "CBOR is taken as RFC 8949 writes it, in any length form, but an indefinite length, a map key that comes twice and bytes "
    "after the item are refused.",
    "A COSE_Sign1 is read with its CBOR tag 18 or without a tag, and refused under any other tag.",
    "The algorithm is read from the protected header only (RFC 9052 allows it in either).",
    "In the Sigstore bundle, \"the log entry names the bundle's certificate and signature\" is read as: the two strings of the "
    "entry (spec.signature.content and spec.signature.publicKey.content) are the bundle's base64Signature and cert, decoded.",
    "\"The canonical JSON of body, integratedTime, logID and logIndex\" is read as the JCS form of an object with exactly these "
    "four members.",
    "\"integratedTime lies inside the certificate's validity\" includes both ends.",
    "A subject alternative name of any anchored signer is enough, whatever kind of name it is (URI, mail address, DNS name). The "
    "rule does not ask that the signer's origin is the origin of the list, and this checker reports when it is not.",
    "\"The bundle's certificate\" is one: a cert member with more than one PEM block is refused.",
    "A payload item and a digest list are verified with any Signed Statement or bundle among all the evidence held, cited by the "
    "record or not.",
    "Where more than one bundle signs the same digest list, the earliest integratedTime is the list's upper time bound.",
    "The upper time bound of a Signed Statement and of its payload is none, because these statements state none that this checker "
    "reads (a receipt was not checked). An item without a bound does not make step 2 NOT RUN.",
    "A key in the anchors file that is not written as lowercase hex of the right length matches no key.",
    "Base64 is the standard alphabet with its padding and nothing else, so a line feed in it is refused. (The .b64 files of the "
    "evidence folder are read with their line feeds taken out.)",
    "The host part of the list's key runs from after https:// to the first /, ? or #, so a port is a part of the origin.",
    "A member of digests that is not an array is as if it were not there, and test_vectors is then looked at.",
    "Where a figure's array holds the relied-on digest twice and it is also the last element, the state is current and the "
    "position is still the first equal element.",
    "An entry of relied may have members beside iss, sub and digest. They are not read and not copied into the result.",
    "A record that Sections 2.1 to 2.3 refuse is reported refused when its container carries its bytes in its writer's name, and "
    "held when it does not.",
]

COSE = 'application/cose; cose-type="cose-sign1"'
PRE = "urn:sencor:verdict-record:format:"
PAYLOAD, BUNDLE, LIST = PRE + "cose-sign1-payload:1", PRE + "cosign-bundle-hashedrekord:1", PRE + "figure-statement-digest-list:1"
RULE = "urn:sencor:verdict-record:rule:figure-reliance:1"


class No(Exception):
    """The item does not verify, and why."""


# ---- CBOR (RFC 8949), as far as COSE_Sign1 needs it --------------------------------------------------------------------

class Tag:
    def __init__(self, number, value):
        self.number, self.value = number, value


def cbor(data):
    """(the value, the exact bytes of each byte string are kept as bytes). Everything has to be used."""
    def head(i):
        if i >= len(data):
            raise No("CBOR ends early")
        b = data[i]
        major, info = b >> 5, b & 31
        i += 1
        if info < 24:
            return major, info, info, i
        if info > 27:
            raise No("CBOR with an indefinite length or a reserved head")
        n = 1 << (info - 24)
        if i + n > len(data):
            raise No("CBOR ends early")
        return major, info, int.from_bytes(data[i:i + n], "big"), i + n

    def item(i, depth):
        if depth > 32:
            raise No("CBOR nested too deep")
        major, info, n, i = head(i)
        if major == 0:
            return n, i
        if major == 1:
            return -1 - n, i
        if major in (2, 3):
            if i + n > len(data):
                raise No("CBOR ends early")
            raw = data[i:i + n]
            if major == 2:
                return raw, i + n
            try:
                return raw.decode("utf-8"), i + n
            except UnicodeDecodeError:
                raise No("CBOR text that is not UTF-8")
        if major == 4:
            out = []
            for _ in range(n):
                v, i = item(i, depth + 1)
                out.append(v)
            return out, i
        if major == 5:
            out = {}
            for _ in range(n):
                k, i = item(i, depth + 1)
                if not isinstance(k, (int, str, bytes)) or isinstance(k, bool):
                    raise No("a CBOR map key of another type")
                if (type(k), k) in {(type(x), x) for x in out}:
                    raise No("a CBOR map key comes twice")
                out[k], i = item(i, depth + 1)
            return out, i
        if major == 6:
            v, i = item(i, depth + 1)
            return Tag(n, v), i
        if info in (20, 21, 22):
            return {20: False, 21: True, 22: None}[info], i
        raise No("a CBOR simple value or float")
    v, end = item(0, 0)
    if end != len(data):
        raise No("bytes after the CBOR item")
    return v


def bstr(b):
    n = len(b)
    if n < 24:
        return bytes([0x40 | n]) + b
    for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if n < 1 << (8 * size):
            return bytes([0x40 | info]) + n.to_bytes(size, "big") + b
    raise No("a byte string too long")


# ---- a Signed Statement ------------------------------------------------------------------------------------------------

def statement(data, keys):
    """(iss, payload, the key's identity) of a COSE_Sign1 that verifies under the key in its own cnf, when keys(iss) holds it."""
    v = cbor(data)
    if isinstance(v, Tag):
        if v.number != 18:
            raise No("a CBOR tag other than 18")
        v = v.value
    if not isinstance(v, list) or len(v) != 4 or not isinstance(v[0], bytes) or not isinstance(v[1], dict) \
            or not isinstance(v[3], bytes):
        raise No("not a COSE_Sign1")
    protected, payload, signature = v[0], v[2], v[3]
    if not isinstance(payload, bytes):
        raise No("the payload is not attached")
    h = cbor(protected) if protected else {}
    claims = h.get(15) if isinstance(h, dict) else None
    cnf = claims.get(8) if isinstance(claims, dict) else None
    key = cnf.get(1) if isinstance(cnf, dict) else None
    if not isinstance(key, dict):
        raise No("no COSE_Key in the CWT claims")
    iss, alg, x = claims.get(1), h.get(1), key.get(-2)
    if any(isinstance(v, bool) for v in (alg, key.get(1), key.get(-1))):   # Python takes true for 1
        raise No("the algorithm or the key's type or curve is not a number")
    if not isinstance(iss, str):
        raise No("no iss in the CWT claims")
    signed = b"\x84" + b"\x6aSignature1" + bstr(protected) + b"\x40" + bstr(payload)
    try:
        if alg == -8 and key.get(1) == 1 and key.get(-1) == 6 and isinstance(x, bytes) and len(x) == 32:
            identity = x.hex()
            ed25519.Ed25519PublicKey.from_public_bytes(x).verify(signature, signed)
        elif alg == -7 and key.get(1) == 2 and key.get(-1) == 1 and isinstance(x, bytes) and len(x) == 32 \
                and isinstance(key.get(-3), bytes) and len(key[-3]) == 32:
            identity = (x + key[-3]).hex()
            if len(signature) != 64:
                raise No("an ES256 signature that is not 64 bytes")
            der = utils.encode_dss_signature(int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big"))
            ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(key[-3], "big"), ec.SECP256R1()) \
                .public_key().verify(der, signed, ec.ECDSA(hashes.SHA256()))
        else:
            raise No("another algorithm or key type than the two the format names")
    except InvalidSignature:
        raise No("the signature does not hold")
    except ValueError as e:
        raise No("the key is not a point of its curve (%s)" % str(e)[:60])
    if identity not in keys(iss):
        raise No("the anchors do not hold this key for %s" % iss[:60])
    return iss, payload, identity


# ---- a Sigstore bundle -------------------------------------------------------------------------------------------------

def plain(v):
    """A strictly parsed JSON value with integers as int, for members whose type is then looked at."""
    if isinstance(v, vr.Num):
        return vr.int_of(v.text) if v.integer else float(v.text)
    if isinstance(v, list):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    return v


def b64(s, what):
    if not isinstance(s, str):
        raise No("%s is not a string" % what)
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise No("%s is not base64" % what)


def member(d, *path):
    for p in path:
        if not isinstance(d, dict) or p not in d:
            raise No("no member " + ".".join(path))
        d = d[p]
    return d


def bundle(data, anchors):
    """(the SHA-256 the log entry names, integratedTime, the signer's name) of a cosign bundle that verifies."""
    try:
        b = plain(vr.strict(data))
    except vr.Broken as e:
        raise No("not JSON (%s)" % e)
    cert_pem, sig = b64(member(b, "cert"), "cert"), b64(member(b, "base64Signature"), "base64Signature")
    pl, set_ = member(b, "rekorBundle", "Payload"), b64(member(b, "rekorBundle", "SignedEntryTimestamp"), "SignedEntryTimestamp")
    body, at, log_id, index = (member(pl, k) for k in ("body", "integratedTime", "logID", "logIndex"))
    if type(at) is not int or type(index) is not int or not isinstance(log_id, str) or not isinstance(body, str) \
            or not 0 <= at < 253402300800:
        raise No("body, integratedTime, logID or logIndex of another type")
    rekor = serialization.load_pem_public_key(anchors["rekor_public_key_pem"].encode())
    der = rekor.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if log_id != hashlib.sha256(der).hexdigest():
        raise No("the log is not the anchored one")
    signed = ('{"body":%s,"integratedTime":%d,"logID":%s,"logIndex":%d}' % (vr.quoted(body), at, vr.quoted(log_id), index)) \
        .encode("utf-8")
    sha = ec.ECDSA(hashes.SHA256())
    try:
        rekor.verify(set_, signed, sha)
    except InvalidSignature:
        raise No("the signed entry timestamp does not hold")
    try:
        entry = plain(vr.strict(b64(body, "body")))
    except vr.Broken as e:
        raise No("the log entry is not JSON (%s)" % e)
    if member(entry, "kind") != "hashedrekord" or member(entry, "spec", "data", "hash", "algorithm") != "sha256":
        raise No("the log entry is not a hashedrekord with a SHA-256 data hash")
    digest = member(entry, "spec", "data", "hash", "value")
    if not vr.digest(digest):
        raise No("the data hash of the log entry")
    if b64(member(entry, "spec", "signature", "content"), "the entry's signature") != sig \
            or b64(member(entry, "spec", "signature", "publicKey", "content"), "the entry's certificate") != cert_pem:
        raise No("the log entry names another certificate or signature")
    if cert_pem.count(b"-----BEGIN ") != 1:
        raise No("cert does not hold exactly one PEM block")
    try:
        cert = x509.load_pem_x509_certificate(cert_pem)
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (ValueError, x509.ExtensionNotFound, x509.DuplicateExtension) as e:
        raise No("the certificate cannot be read (%s)" % str(e)[:60])

    def signed_by(ca):
        try:
            cert.verify_directly_issued_by(ca)
            return True
        except (InvalidSignature, ValueError, TypeError, UnsupportedAlgorithm):
            return False
    if not any(signed_by(x509.load_pem_x509_certificate(p.encode())) for p in anchors["fulcio_chain_pem"]):
        raise No("no anchored Fulcio certificate signed the certificate")
    if not cert.not_valid_before_utc.timestamp() <= at <= cert.not_valid_after_utc.timestamp():
        raise No("integratedTime lies outside the certificate's validity")
    values = {n.value for n in names if isinstance(n, (x509.UniformResourceIdentifier, x509.RFC822Name, x509.DNSName))}
    signers = sorted(values & set(anchors["digest_list_signers"].values()))
    if not signers:
        raise No("no subject alternative name is an anchored digest-list signer")
    pub = cert.public_key()
    if not isinstance(pub, ec.EllipticCurvePublicKey):
        raise No("the certificate's key is not an EC key")
    try:
        pub.verify(sig, bytes.fromhex(digest), ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    except InvalidSignature:
        raise No("the signature over the data hash does not hold")
    return digest, at, signers[0]


def utc(seconds):
    """A count of seconds since 1970 as a time the record's own bound can be compared with."""
    day, rest = divmod(seconds, 86400)
    a = day + 719468                         # days from 0000-03-01 (civil-from-days, Gregorian)
    era, doe = divmod(a, 146097)
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d, m = doy - (153 * mp + 2) // 5 + 1, mp + 3 if mp < 10 else mp - 9
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (yoe + era * 400 + (m <= 2), m, d, rest // 3600, rest // 60 % 60, rest % 60)


# ---- the rule ----------------------------------------------------------------------------------------------------------

def figure_reliance(v):
    lst, out = v["list"], []
    key = lst.get("key")
    origin = None
    if isinstance(key, str) and key.startswith("https://"):
        host = key[8:]
        for stop in "/?#":
            host = host.split(stop)[0]
        origin = "https://" + host
    seq = lst.get("sequence")
    for r in v["relied"]:
        row = {"iss": r["iss"], "sub": r["sub"], "digest": r["digest"], "figure": None, "position": None, "entries": 0,
               "receipt_before_next_revision": "not applicable"}
        if origin is None or r["iss"] != origin or not r["sub"].startswith(origin + "/"):
            row["state"] = "not comparable"
            out.append(row)
            continue
        name = r["sub"].rsplit("/", 1)[1]
        name = name[:-5] if name.endswith(".json") else name
        found = None
        for where in ("digests", "test_vectors"):
            holder = lst.get(where, {})
            if isinstance(holder, dict) and isinstance(holder.get(name), list):
                found = holder[name]
                break
        row["state"] = "unrecognized"
        if found is not None:
            row["figure"], row["entries"] = name, len(found)
            at = [i for i, e in enumerate(found, 1) if isinstance(e, dict) and isinstance(e.get("digest"), str)
                  and e["digest"] == r["digest"]]
            if at and at[-1] == len(found):
                row.update(state="current", position=at[0], receipt_before_next_revision="no later revision listed")
            elif at:
                row.update(state="superseded", position=at[0], receipt_before_next_revision="not shown")
        out.append(row)
    num = lambda n: vr.strict(str(n).encode())
    for row in out:
        row["entries"] = num(row["entries"])
        row["position"] = None if row["position"] is None else num(row["position"])
    return {"list_sequence": seq if isinstance(seq, vr.Num) and seq.integer else None, "relied": out}


def references(x):
    return isinstance(x, list) and all(isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("iss", "sub", "digest"))
                                       for r in x)


# ---- the record and its container --------------------------------------------------------------------------------------

class Scitt(vr.Case):
    def __init__(self, items, policy, anchors):
        super().__init__({h: (b, None) for h, b in items.items()}, policy, set(), None)
        self.anchors = anchors
        stmt = anchors.get("statement_keys", {})
        self.statements, self.bundles, self.why = {}, {}, {}
        for h, b in items.items():
            for into, read in ((self.statements, lambda b=b: statement(b, lambda iss: stmt.get(iss, []))),
                               (self.bundles, lambda b=b: bundle(b, anchors))):
                try:
                    into[h] = read()
                except No as e:
                    self.why[h, into is self.bundles] = str(e)

    def rule(self, name):
        if name == RULE:
            return {"list": lambda x: isinstance(x, dict), "relied": references}, figure_reliance, "specification"
        return None

    def look(self, e, bound, depth):
        held = self.items.get(e["sha256"])
        if held is None:
            return "NOT RUN", "no item with that digest is held"
        if e["format"] not in self.policy["formats"]:
            return "NOT RUN", "the policy does not list its format"
        h, own = e["sha256"], None
        if e["format"] == COSE:
            if h not in self.statements:
                return "NOT RUN", "it does not verify: " + self.why[h, False]
        elif e["format"] == BUNDLE:
            if h not in self.bundles:
                return "NOT RUN", "it does not verify: " + self.why[h, True]
            own = self.bundles[h][1]
        elif e["format"] == PAYLOAD:
            if not any(p == held[0] for _, p, _ in self.statements.values()):
                return "NOT RUN", "it does not verify: no Signed Statement that verifies carries these bytes"
        elif e["format"] == LIST:
            times = [t for d, t, _ in self.bundles.values() if d == h]
            if not times:
                return "NOT RUN", "it does not verify: no bundle that verifies signs these bytes"
            own = min(times)
        else:
            return "NOT RUN", "no rules are held for its format"
        if own is not None and (bound is None or vr.instant(utc(own)) > vr.instant(bound)):
            return "NOT RUN", "its upper time bound is later than the record's"
        return "PASS", ""


def shown(container, record, writers):
    """Whether the container shows the record: (True, the key's identity) or (False, why)."""
    try:
        c = plain(vr.strict(container))
        iss, payload, identity = statement(b64(member(c, "statement_b64"), "statement_b64"),
                                           lambda iss: list(writers.get(iss, {}).values()))
        if payload != record:
            raise No("its payload is not the record's bytes")
        try:
            r = vr.strict(record)
        except vr.Broken:
            raise No("the record is not JSON")
        if not isinstance(r, dict) or r.get("writer") != iss:
            raise No("its iss is not the record's writer")
        return True, identity
    except vr.Broken as e:
        return False, "the container is not JSON (%s)" % e
    except No as e:
        return False, str(e)


def check(record, container, items, policy, anchors, bound):
    """The report on one record."""
    ok, unknown = vr.policy_of(policy)
    if not ok:
        return {"state": "no verdict", "steps": None, "named": None, "container": None, "why": {"policy": "invalid"}}
    if vr.instant(bound) is None:
        raise ValueError("the upper time bound names no instant")
    out = Scitt(items, policy, anchors).check(record, bound)
    ok, what = shown(container, record, anchors.get("writers", {}))
    out["container"] = "shows the record" if ok else "does not show the record: " + what
    if not ok:
        out["state"] = "held"
    out["policy_members_not_used"] = unknown
    return out


# ---- the folder, and the three altered copies --------------------------------------------------------------------------

def items_of(*dirs):
    out = {}
    for d in dirs:
        for f in sorted(os.listdir(d)):
            p = os.path.join(d, f)
            if os.path.isfile(p):
                b = open(p, "rb").read()
                if f.endswith(".b64"):
                    try:
                        b = base64.b64decode(b"".join(b.split()), validate=True)
                    except binascii.Error:
                        sys.exit("not base64: " + p)
                out[hashlib.sha256(b).hexdigest()] = b
    return out


STATES = {"released": "accept", "held": "held", "refused": "reject", "no verdict": "no verdict"}
LATE = "verdicts/late-correction/v2"
TAKEN = "62c1670ff2ee6a2a4e0fb7a7a2bcdcbdae9c7c3d5de81855cd4404f06673507e"


def cases(folder, items):
    rd = lambda p: open(os.path.join(folder, p), "rb").read()
    for root in ("current/v1", "late-correction/v1", "late-correction/v2", "unrecognized/v1"):
        yield "verdicts/%s.record.json" % root, rd("verdicts/%s.record.json" % root), rd("verdicts/%s.container.json" % root), items
    rec, con = rd(LATE + ".record.json"), rd(LATE + ".container.json")
    was = b'"receipt_before_next_revision":"not shown","state":"superseded"'
    assert rec.count(was) == 1, "the words of altered-1 are not there one time"
    yield "altered-1", rec.replace(was, was.replace(b"superseded", b"current")), con, items
    assert TAKEN in items, "the item of altered-2 is not held"
    yield "altered-2", rec, con, {h: b for h, b in items.items() if h != TAKEN}
    c = json.loads(con)
    s = bytearray(base64.b64decode(c["statement_b64"], validate=True))
    s[-1] ^= 1
    c["statement_b64"] = base64.b64encode(bytes(s)).decode()
    yield "altered-3", rec, json.dumps(c).encode(), items


def pack(folder):
    """LC_ALL=C sha256sum verdicts/*/*.json RULE.md policy.json anchors.json | sha256sum"""
    names = sorted("verdicts/%s/%s" % (d, f) for d in os.listdir(os.path.join(folder, "verdicts"))
                   for f in os.listdir(os.path.join(folder, "verdicts", d)) if f.endswith(".json"))
    lines = "".join("%s  %s\n" % (hashlib.sha256(open(os.path.join(folder, n), "rb").read()).hexdigest(), n)
                    for n in names + ["RULE.md", "policy.json", "anchors.json"])
    return hashlib.sha256(lines.encode()).hexdigest()


def main(argv):
    a = argparse.ArgumentParser()
    a.add_argument("folder")
    a.add_argument("items")
    a.add_argument("--bound", default="2026-12-16T00:00:00Z")
    a.add_argument("--report")
    o = a.parse_args(argv)
    js = lambda n: json.loads(open(os.path.join(o.folder, n), "rb").read())
    policy, anchors = js("policy.json"), js("anchors.json")
    items = items_of(os.path.join(o.folder, "evidence"), o.items)
    rows = []
    for name, rec, con, held in cases(o.folder, items):
        r = check(rec, con, held, policy, anchors, o.bound)
        steps = [r["steps"][k] for k in "123"] if r["steps"] else []
        rows.append({"file": name, "verdict": STATES[r["state"]], "steps": steps, "rule": RULE, "report": r})
        print("%-42s %-8s %-28s %s" % (name, STATES[r["state"]], " / ".join(steps), r["container"]))
        for k, w in r["why"].items():
            print("    step %s: %s" % (k, w))
    print("pack_sha256", pack(o.folder))
    if o.report:
        with open(o.report, "w", encoding="utf-8") as f:
            json.dump({"pack_sha256": pack(o.folder), "upper_time_bound": o.bound, "records": rows, "readings": READINGS}, f,
                      ensure_ascii=False, indent=1)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
