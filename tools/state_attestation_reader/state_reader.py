#!/usr/bin/env python3
"""A reader of InsumerAPI's signed results, written from the State Attestation Specification (v1.0, last updated
2026-12-28) and not from the issuer's verifier. Standard library only, no network.

    read(text, jwks, now, pq_required_from=None, max_age=None)  ->  {"signature": (passed, why), ...}

The verdicts are the ones of Section 12: signature (Check 1), conditionHashes (2), counts (2a), freshness (3),
expiry (4), pq (6), and jwt for the tokens beside an attestation. Check 5, a Merkle proof against a block header, is
not done and reported as "proof". What this says is what the bytes show; it does not repeat the reading of a chain."""
import base64
import binascii
import datetime
import hashlib
import json
import re

import mldsa65
import p256

# Section 3.3.1 and 14.1: the kid selects the key, the scheme and the kind of artifact.
KIDS = {"insumer-attest-v1": ("v1", ("attestation", "trust")), "insumer-attest-v2": ("v2", ("attestation",)),
        "insumer-trust-v2": ("v2", ("trust",))}
PQ_KIDS = {"insumer-attest-pq1": "attestation", "insumer-trust-pq1": "trust"}
TRUST_FIELDS = ("id", "wallet", "conditionSetVersion", "dimensions", "summary", "profiledAt", "expiresAt")
SKEW = 60


class Unreadable(ValueError):
    pass


def parse(text):
    """JSON with one meaning only: no member named twice, no NaN, no lone surrogate."""
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise Unreadable("the member %r is there twice" % k)
            out[k] = v
        return out

    def never(word):
        raise Unreadable("%s is not JSON" % word)
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    value = json.loads(text, object_pairs_hook=pairs, parse_constant=never)
    json.dumps(value, ensure_ascii=False).encode("utf-8")          # a lone surrogate fails here
    return value


def _number(v):
    """A JSON number as ECMAScript writes it (RFC 8785, 3.2.2.3)."""
    f = float(v)
    if f != f or f in (float("inf"), float("-inf")):
        raise Unreadable("a number outside the range of a double")
    if f == 0:
        return "0"
    sign, digits, exp = re.match(r"(-?)(\d(?:\.\d+)?)e([+-]\d+)", "%s" % _shortest(f)).groups()
    digits, n = digits.replace(".", ""), int(exp) + 1
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * -n + digits
    else:
        s = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if n > 0 else "-") + str(abs(n - 1))
    return sign + s


def _shortest(f):
    for p in range(17):
        s = "%.*e" % (p, f)
        if float(s) == f:
            return re.sub(r"\.?0*e", "e", s) if "." in s else s
    return "%.16e" % f


def write(v, sort):
    """sort: the canonical form (RFC 8785). Not sort: JSON.stringify, the members in the order they came."""
    if v is None or isinstance(v, bool):
        return {None: "null", True: "true", False: "false"}[v]
    if isinstance(v, str):
        s = json.dumps(v, ensure_ascii=False)
        return s
    if isinstance(v, (int, float)):
        return _number(v)
    if isinstance(v, list):
        return "[" + ",".join(write(x, sort) for x in v) + "]"
    keys = sorted(v, key=lambda k: k.encode("utf-16-be")) if sort else list(v)
    return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + write(v[k], sort) for k in keys) + "}"


def same(a, b):
    """Equal as JSON values: order of members aside, numbers by value, true is not 1."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str) or isinstance(b, str):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a == b


def seconds(text):
    m = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", text if isinstance(text, str) else "")
    if not m:
        raise Unreadable("not a UTC time: %r" % (text,))
    t = datetime.datetime.strptime(m[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp()
    return t + float("0." + (m[2] or "0"))


def _b64(text, url=False):
    try:
        if url:
            if not re.fullmatch(r"[A-Za-z0-9_-]*", text):
                raise ValueError
            raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
            again = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        else:
            raw = base64.b64decode(text, validate=True)
            again = base64.b64encode(raw).decode()
        return raw if again == text else None                      # one spelling only
    except (ValueError, binascii.Error, TypeError):
        return None


def key_of(jwks, kid):
    found = [k for k in jwks.get("keys", []) if k.get("kid") == kid] if isinstance(kid, str) else []
    return found[0] if len(found) == 1 else None


def _es256(key, message, sig):
    if key is None or key.get("kty") != "EC" or key.get("crv") != "P-256" or sig is None:
        return False
    x, y = (int.from_bytes(_b64(key[c], True) or b"", "big") for c in "xy")
    return p256.verify(x, y, message, sig)


def _pq_key(jwks, kid):
    key = key_of(jwks, kid)
    if key is None or key.get("kty") != "AKP" or key.get("alg") != "ML-DSA-65":
        return None
    return _b64(key.get("pub", ""), True)


def preimage(kind, scheme, body):
    if kind == "trust":
        if scheme == "v2":
            return ("insumer.trust.v2\n" + write(body, True)).encode()
        return write({k: body[k] for k in TRUST_FIELDS}, False).encode()
    fields = {k: body[k] for k in ("id", "pass", "results", "attestedAt")}
    if scheme == "v2":
        return ("insumer.attestation.v2\n" + write(dict(fields, v=2), True)).encode()
    return write(fields, False).encode()


def _hashes(rows):
    bad = [i for i, r in enumerate(rows) if r.get("conditionHash") != "0x" + hashlib.sha256(write(r.get("evaluatedCondition"), True).encode()).hexdigest()]
    return (not bad, "%d recomputed" % len(rows) if not bad else "not the hash of its condition: %s" % bad)


def _fresh(rows, fallback, now, max_age):
    at = [seconds(r["blockTimestamp"]) for r in rows if "blockTimestamp" in r] or [seconds(fallback)]
    age = now - min(at)
    if max_age is None:
        return True, "read as evidence, no maximum age; the oldest block is %d s old" % age
    return -SKEW <= age <= max_age + SKEW, "the oldest block is %d s old" % age


def _window(rows):
    return 300 if any(r.get("type") == "erc7710_delegation" for r in rows) else 1800


def token(text, alg):
    """A compact JWS: its header, its claims, the bytes that are signed and the signature."""
    parts = text.split(".") if isinstance(text, str) else []
    if len(parts) != 3:
        raise Unreadable("not a compact JWS")
    head, body, sig = (_b64(p, True) for p in parts)
    if head is None or body is None or sig is None:
        raise Unreadable("not base64url")
    head, claims = parse(head), parse(body)
    if not isinstance(head, dict) or not isinstance(claims, dict):
        raise Unreadable("not an object")
    if head.get("alg") != alg or "crit" in head:
        raise Unreadable("alg is %r" % head.get("alg"))
    return head, claims, (parts[0] + "." + parts[1]).encode(), sig


def _jwt_signature(text, jwks, want_kid=None):
    head, claims, signed, sig = token(text, "ES256")
    kid = head.get("kid")
    if want_kid is not None and kid != want_kid:
        return False, "the token's kid is not the response's", claims, kid
    if kid not in KIDS or "attestation" not in KIDS[kid][1] or key_of(jwks, kid) is None:
        return False, "no key or scheme for the kid %r" % kid, claims, kid
    ok = _es256(key_of(jwks, kid), signed, sig)
    return ok, "ES256 under %s" % kid if ok else "ES256 does not verify", claims, kid


def _pq_token(pq_text, claims, jwks):
    if pq_text is None:
        return "absent", "no pqJwt"
    try:
        head, pq_claims, signed, sig = token(pq_text, "ML-DSA-65")
    except (Unreadable, ValueError) as e:
        return "refuted", str(e)
    if PQ_KIDS.get(head.get("kid")) != "attestation" or _pq_key(jwks, head.get("kid")) is None:
        return "unverifiable", "no post-quantum key for %r" % head.get("kid")
    if not mldsa65.verify(_pq_key(jwks, head["kid"]), signed, sig):
        return "refuted", "ML-DSA-65 does not verify"
    if not same(claims, pq_claims):
        return "refuted", "it verifies, and it signs other claims than the jwt beside it"
    return "verified", "ML-DSA-65 under %s, the same claims" % head["kid"]


def _pq_raw(kind, data, body, jwks):
    sig, pq_kid, kid = data.get("pqSig"), data.get("pqKid"), data.get("kid")
    if sig is None and pq_kid is None:
        return "absent", "no pqSig"
    if kid not in KIDS:
        return "unverifiable", "the kid %r selects no preimage" % kid
    if PQ_KIDS.get(pq_kid) != kind or _pq_key(jwks, pq_kid) is None:
        return "unverifiable", "no post-quantum key for %r on this kind of artifact" % pq_kid
    if kind not in KIDS[kid][1]:
        return "refuted", "the kid %s is not for this kind of artifact" % kid
    tag = b"insumer.attestation.pq1\n" if kind == "attestation" else b"insumer.trust.pq1\n"
    raw = _b64(sig) if isinstance(sig, str) else None
    if raw is None or not mldsa65.verify(_pq_key(jwks, pq_kid), tag + preimage(kind, KIDS[kid][0], body), raw):
        return "refuted", "ML-DSA-65 does not verify"
    return "verified", "ML-DSA-65 under %s" % pq_kid


def _pq_verdict(status, why, now, required_from):
    needed = required_from is not None and now >= seconds(required_from)
    return status == "verified" or (status != "refuted" and not needed), status + ": " + why


def read(text, jwks, now, pq_required_from=None, max_age=None):
    data = parse(text) if isinstance(text, (str, bytes)) else text
    data, out = data["data"], {}
    if "attestation" not in data and "trust" not in data:           # the two tokens alone
        ok, why, claims, _ = _jwt_signature(data["jwt"], jwks)
        rows = claims["results"]
        out["signature"], out["conditionHashes"] = (ok, why), _hashes(rows)
        out["freshness"] = _fresh(rows, None, now, max_age)
        out["expiry"] = (now <= claims["exp"] + SKEW, "exp %d" % claims["exp"])
        out["pq"] = _pq_verdict(*_pq_token(data.get("pqJwt"), claims, jwks), now, pq_required_from)
        return out
    kind = "trust" if "trust" in data else "attestation"
    body, kid = data[kind], data.get("kid")
    if kid not in KIDS or key_of(jwks, kid) is None:
        out["signature"] = (False, "no key or scheme for the kid %r" % kid)
    elif kind not in KIDS[kid][1]:
        out["signature"] = (False, "the kid %s is not for this kind of artifact" % kid)
    else:
        ok = _es256(key_of(jwks, kid), preimage(kind, KIDS[kid][0], body), _b64(data.get("sig")) if isinstance(data.get("sig"), str) else None)
        out["signature"] = (ok, "ES256 under %s" % kid if ok else "ES256 does not verify")
    if kind == "trust":
        rows = [c for d in body["dimensions"].values() for c in d["checks"]]
        out["conditionHashes"] = _hashes(rows)
        out["counts"] = _trust_counts(body)
        out["freshness"] = _fresh(rows, body["profiledAt"], now, max_age)
        out["expiry"] = (now <= seconds(body["expiresAt"]) + SKEW, "expiresAt %s" % body["expiresAt"])
    else:
        rows = body["results"]
        out["conditionHashes"] = _hashes(rows)
        met = [r["met"] for r in rows]
        have = [body.get("passCount"), body.get("failCount")]
        out["counts"] = (have in ([None, None], [met.count(True), met.count(False)]), "met %d, not met %d" % (met.count(True), met.count(False)))
        out["freshness"] = _fresh(rows, body["attestedAt"], now, max_age)
        end, start = seconds(body["expiresAt"]), seconds(body["attestedAt"])
        moved = end > start + _window(rows) + SKEW
        out["expiry"] = (not moved and now <= end + SKEW, "expiresAt was moved" if moved else "expiresAt %s" % body["expiresAt"])
    out["pq"] = _pq_verdict(*_pq_raw(kind, data, body, jwks), now, pq_required_from)
    if "jwt" in data or "pqJwt" in data:
        out["jwt"] = _beside(data, body, jwks)
    if any("proof" in r and r["proof"].get("available") for r in rows):
        out["proof"] = (None, "a Merkle proof is there and was not checked")
    return out


def _beside(data, body, jwks):
    try:
        ok, why, claims, _ = _jwt_signature(data.get("jwt"), jwks, data.get("kid"))
        if not ok:
            return False, why
        if not _hashes(claims["results"])[0]:
            return False, "a condition hash inside the token"
        want = {"jti": body["id"], "pass": body["pass"], "results": body["results"], "exp": int(seconds(body["expiresAt"]))}
        for k, v in want.items():
            if not same(claims.get(k), v):
                return False, "the token of another attestation: %s differs" % k
        status, why = _pq_token(data.get("pqJwt"), claims, jwks)
        return status not in ("refuted",), "the token of this attestation; pqJwt %s: %s" % (status, why)
    except (Unreadable, ValueError, KeyError, TypeError) as e:
        return False, "%s: %s" % (type(e).__name__, e)


def _trust_counts(body):
    bad, total = [], {"p": 0, "f": 0, "n": 0}
    for name, d in body["dimensions"].items():
        n = sum(c.get("evaluated") is False for c in d["checks"])
        p = sum(c["met"] is True for c in d["checks"])
        f = len(d["checks"]) - n - p
        if [d["passCount"], d["failCount"], d["notEvaluatedCount"], d["total"]] != [p, f, n, len(d["checks"])]:
            bad.append(name)
        for k, v in zip("pfn", (p, f, n)):
            total[k] += v
    s = body["summary"]
    if [s["totalPassed"], s["totalFailed"], s["totalNotEvaluated"], s["totalChecks"]] != [total["p"], total["f"], total["n"], sum(total.values())]:
        bad.append("summary")
    return not bad, "met %(p)d, not met %(f)d, not evaluated %(n)d" % total if not bad else "counts differ: %s" % bad
