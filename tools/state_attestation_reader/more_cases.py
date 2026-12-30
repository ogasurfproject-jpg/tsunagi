#!/usr/bin/env python3
"""Cases that the thirty vectors do not have. Each is one of them with one edit, so nothing here needs the issuer's key,
and each is there because a wrong reader passes the thirty and fails on it (break_it.py).
usage: python3 more_cases.py FOLDER [--json]      prints what the text says and what state_reader.py says"""
import base64
import copy
import json
import os
import sys
import state_reader as r

folder = sys.argv[1]
V = {n[:2]: r.parse(open(os.path.join(folder, n), "rb").read()) for n in sorted(os.listdir(folder)) if n[:2].isdigit() and n.endswith(".json")}
JWKS = r.parse(open(os.path.join(folder, "jwks-2026-09-18.json"), "rb").read())
LATE = "2026-12-31T00:00:00Z"


def clock(text, minutes):
    t = r.datetime.datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S") + r.datetime.timedelta(minutes=minutes)
    return t.strftime("%Y-%m-%dT%H:%M:%S") + text[19:]              # the part of the second stays as it was


def b64url(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def recode(token, part, change):
    """A compact JWS with one of its parts changed as JSON (0 header, 1 claims) or as bytes (2)."""
    parts = token.split(".")
    raw = base64.urlsafe_b64decode(parts[part] + "=" * (-len(parts[part]) % 4))
    if part == 2:
        raw = change(raw)
    else:
        obj = json.loads(raw)
        change(obj)
        raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()
    parts[part] = b64url(raw)
    return ".".join(parts)


def flip(raw):
    return raw[:100] + bytes([raw[100] ^ 1]) + raw[101:]


def second_hints(text):
    """The last byte of the list of hints, which is unused in this signature, set to 1. Everything that is hashed stays."""
    raw = bytearray(base64.b64decode(text))
    at = len(raw) - r.mldsa65.K - 1
    if raw[at] or raw[-1] >= r.mldsa65.OMEGA:
        sys.exit("this signature uses all its hints")
    raw[at] = 1
    return base64.b64encode(bytes(raw)).decode()


CASES = []


def case(name, base, says, edit, want, now=LATE, max_age=None):
    response = copy.deepcopy(V[base]["response"])
    edit(response["data"])
    CASES.append({"name": name, "from": V[base]["vector"], "says": says, "now": now, "maxAge": max_age, "response": response, "expected": want})


def put(d, k, v):
    d[k] = v


at = V["01"]["response"]["data"]["attestation"]["attestedAt"]
case("m01-pqjwt-signature-edited", "17", "12, Check 6", lambda d: put(d, "pqJwt", recode(d["pqJwt"], 2, flip)),
     {"signature": True, "conditionHashes": True, "pq": "refuted"})
case("m02-jwt-has-one-claim-more", "17", "12, Check 6: an extra member on either side", lambda d: put(d, "jwt", recode(d["jwt"], 1, lambda c: put(c, "note", "x"))),
     {"signature": False, "conditionHashes": True, "pq": "refuted"})
case("m03-jwt-has-one-claim-less", "17", "12, Check 6: a missing member", lambda d: put(d, "jwt", recode(d["jwt"], 1, lambda c: c.pop("blockTimestamp"))),
     {"signature": False, "conditionHashes": True, "pq": "refuted"})
case("m04-true-is-not-1", "17", "12, Check 6: a deeply equal JSON value", lambda d: put(d, "jwt", recode(d["jwt"], 1, lambda c: put(c, "pass", 1))),
     {"signature": False, "conditionHashes": True, "pq": "refuted"})
case("m05-pqjwt-under-the-trust-kid", "17", "12, Check 6: a pqKid of the other artifact type", lambda d: put(d, "pqJwt", recode(d["pqJwt"], 0, lambda h: put(h, "kid", "insumer-trust-pq1"))),
     {"signature": True, "conditionHashes": True, "pq": "unverifiable"})
case("m06-pqsig-without-its-kid", "12", "12, Check 1: unverifiable when one was transmitted", lambda d: d.pop("pqKid"),
     {"signature": True, "conditionHashes": True, "pq": "unverifiable"})
case("m07-a-count-edited", "01", "12, Check 2a", lambda d: put(d["attestation"], "passCount", 2),
     {"signature": True, "conditionHashes": True, "counts": False, "pq": "absent"})
case("m08-one-count-only", "01", "12, Check 2a: only one of the two is present", lambda d: d["attestation"].pop("failCount"),
     {"signature": True, "conditionHashes": True, "counts": False, "pq": "absent"})
case("m09-no-counts", "01", "12, Check 2a: neither count passes", lambda d: (d["attestation"].pop("failCount"), d["attestation"].pop("passCount")),
     {"signature": True, "conditionHashes": True, "counts": True, "pq": "absent"})
case("m10-the-tokens-of-another-attestation", "26", "12, a response verified whole", lambda d: d.update({k: V["28"]["response"]["data"][k] for k in ("jwt", "pqJwt")}),
     {"signature": True, "conditionHashes": True, "pq": "verified", "jwt": False})
case("m11-the-pqjwt-beside-edited", "26", "12, a response verified whole: the pqJwt as in Check 6", lambda d: put(d, "pqJwt", recode(d["pqJwt"], 2, flip)),
     {"signature": True, "conditionHashes": True, "pq": "verified", "jwt": False})
case("m12-the-end-edited-and-the-token-says-so", "26", "12, a response verified whole: exp equals expiresAt", lambda d: put(d["attestation"], "expiresAt", clock(d["attestation"]["expiresAt"], -5)),
     {"signature": True, "conditionHashes": True, "pq": "verified", "jwt": False})
case("m13-pass-edited", "26", "12, a response verified whole: pass", lambda d: put(d["attestation"], "pass", not d["attestation"]["pass"]),
     {"signature": False, "conditionHashes": True, "pq": "refuted", "jwt": False})
case("m14-the-id-edited", "26", "12, a response verified whole: jti equals id", lambda d: put(d["attestation"], "id", "ATST-0000000000000000"),
     {"signature": False, "conditionHashes": True, "pq": "refuted", "jwt": False})
case("m15-the-response-under-the-v1-kid", "26", "12, a response verified whole: the same kid", lambda d: put(d, "kid", "insumer-attest-v1"),
     {"signature": False, "conditionHashes": True, "pq": "refuted", "jwt": False})
case("m16-ten-minutes-old", "01", "12, Check 4: a control, not expired", lambda d: None,
     {"signature": True, "conditionHashes": True, "expiry": True, "pq": "absent"}, clock(at, 10))
case("m17-the-end-moved-by-an-hour", "01", "12, Check 4, step 2", lambda d: put(d["attestation"], "expiresAt", clock(d["attestation"]["expiresAt"], 60)),
     {"signature": True, "conditionHashes": True, "expiry": False, "pq": "absent"}, clock(at, 45))
case("m18-one-minute-old-for-a-live-decision", "01", "9.4: 120 seconds, a control", lambda d: None,
     {"signature": True, "freshness": True, "expiry": True, "pq": "absent"}, clock(at, 1), 120)
case("m19-ten-minutes-old-for-a-live-decision", "01", "9.4: 120 seconds", lambda d: None,
     {"signature": True, "freshness": False, "expiry": True, "pq": "absent"}, clock(at, 10), 120)
case("m20-the-same-hints-written-another-way", "12", "FIPS 204, algorithm 21: the unused bytes of the hints are zero", lambda d: put(d, "pqSig", second_hints(d["pqSig"])),
     {"signature": True, "conditionHashes": True, "pq": "refuted"})

if __name__ == "__main__":
    if "--json" in sys.argv:
        print(json.dumps(CASES, indent=1, ensure_ascii=False))
        sys.exit(0)
    bad = 0
    for c in CASES:
        got = r.read({"data": c["response"]["data"]}, JWKS, r.seconds(c["now"]), None, c["maxAge"])
        got = {k: v[1].split(":")[0] if k == "pq" else v[0] for k, v in got.items()}
        diff = {k: (w, got.get(k)) for k, w in c["expected"].items() if got.get(k) != w}
        bad += bool(diff)
        print("%-5s %-42s from %s" % ("same" if not diff else "DIFF", c["name"], c["from"][:2]) + "".join("\n        %s: the text says %s, we say %s" % (k, w, g) for k, (w, g) in diff.items()))
    print("\n%d cases, %d read as the text says, %d not" % (len(CASES), len(CASES) - bad, bad))
    sys.exit(1 if bad else 0)
