#!/usr/bin/env python3
"""Break the reader in one place at a time and see who notices: the thirty vectors, the twenty cases of more_cases.py,
or NIST's cases for ML-DSA-65.
usage: python3 break_it.py FOLDER [NIST-FILE]"""
import os, shutil, subprocess, sys, tempfile
here, folder = os.path.dirname(os.path.abspath(__file__)), os.path.abspath(sys.argv[1])
nist = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
BREAKS = [   # rule of the specification, what is broken, old, new
 ("Check 1", "a kid for the other kind of artifact is accepted", 'elif kind not in KIDS[kid][1]:\n        out["signature"]', 'elif False:\n        out["signature"]'),
 ("Check 1", "no kid: the first key and the v1 scheme", 'body, kid = data[kind], data.get("kid")', 'body, kid = data[kind], data.get("kid", "insumer-attest-v1")'),
 ("Check 1", "an unknown kid: the v2 key", 'body, kid = data[kind], data.get("kid")', 'body, kid = data[kind], (lambda k: k if k in KIDS or k is None else "insumer-attest-v2")(data.get("kid"))'),
 ("Check 1", "the v1 scheme is not known", '"insumer-attest-v1": ("v1", ("attestation", "trust")), ', ''),
 ("Check 1", "the ES256 signature is not checked", 'out["signature"] = (ok, "ES256', 'out["signature"] = (True, "ES256'),
 ("Check 2", "the condition hashes are not checked", 'return (not bad,', 'return (True,'),
 ("Check 2a", "the counts are not checked", 'out["counts"] = (have in ([None, None], [met.count(True), met.count(False)]),', 'out["counts"] = (True,'),
 ("Check 3", "a maximum age has no effect", 'return -SKEW <= age <= max_age + SKEW,', 'return True,'),
 ("Check 4", "an expiresAt moved after signing is not seen as moved", 'out["expiry"] = (not moved and now <= end + SKEW,', 'out["expiry"] = (now <= end + SKEW,'),
 ("Check 4", "the end is not looked at, only whether it was moved", 'out["expiry"] = (not moved and now <= end + SKEW,', 'out["expiry"] = (not moved,'),
 ("Check 4", "the end of a token is not looked at", 'out["expiry"] = (now <= claims["exp"] + SKEW,', 'out["expiry"] = (True,'),
 ("Check 4", "a delegation has the window of 30 minutes too", 'return 300 if any', 'return 1800 if any'),
 ("Check 6", "the ML-DSA-65 signature is not checked (raw)", 'if raw is None or not mldsa65.verify(_pq_key(jwks, pq_kid), tag + preimage(kind, KIDS[kid][0], body), raw):', 'if raw is None:'),
 ("Check 6", "the ML-DSA-65 signature is not checked (pqJwt)", 'if not mldsa65.verify(_pq_key(jwks, head["kid"]), signed, sig):', 'if False:'),
 ("Check 6", "the claims of pqJwt are not compared", 'if not same(claims, pq_claims):', 'if False:'),
 ("Check 6", "the claims of pqJwt: only jti, exp and pass", 'if not same(claims, pq_claims):', 'if any(claims.get(k) != pq_claims.get(k) for k in ("jti", "exp", "pass")):'),
 ("Check 6", "the claims of pqJwt: a member that only it has is not seen", 'return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)', 'return all(k in b and same(a[k], b[k]) for k in a)'),
 ("Check 6", "the claims of pqJwt: a member that only the jwt has is not seen", 'return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)', 'return all(k in a and same(a[k], b[k]) for k in b)'),
 ("Check 6", "true and 1 are the same claim", 'return type(a) is type(b) and a == b', 'return a == b'),
 ("Check 6", "a pqKid for the other kind of artifact is accepted", 'if PQ_KIDS.get(pq_kid) != kind or', 'if'),
 ("Check 6", "a pqJwt under the trust key is accepted", 'if PQ_KIDS.get(head.get("kid")) != "attestation" or', 'if'),
 ("Check 6", "an unknown kid is refuted, not unverifiable", 'return "unverifiable", "the kid %r selects no preimage" % kid', 'return "refuted", ""'),
 ("Check 6", "the cutoff has no effect", 'needed = required_from is not None and now >= seconds(required_from)', 'needed = False'),
 ("Check 6", "a pqSig without its pqKid counts as absent", 'if sig is None and pq_kid is None:', 'if sig is None or pq_kid is None:'),
 ("jwt", "the token beside the attestation is not checked", 'out["jwt"] = _beside(data, body, jwks)', 'out["jwt"] = (True, "")'),
 ("jwt", "the token's signature is not checked", '    ok = _es256(key_of(jwks, kid), signed, sig)\n    return ok, "ES256', '    ok = True\n    return ok, "ES256'),
 ("jwt", "alg in the token's header is not looked at", 'if head.get("alg") != alg or "crit" in head:', 'if False:'),
 ("jwt", "a token under another kid than the response's", 'if want_kid is not None and kid != want_kid:', 'if False:'),
 ("jwt", "a token under the trust kid", 'if kid not in KIDS or "attestation" not in KIDS[kid][1] or', 'if kid not in KIDS or'),
 ("jwt", "jti is not compared with id", '"jti": body["id"], ', ''),
 ("jwt", "pass is not compared", '"pass": body["pass"], "results": body["results"], "exp"', '"results": body["results"], "exp"'),
 ("jwt", "results are not compared", '"results": body["results"], "exp"', '"exp"'),
 ("jwt", "exp is not compared with expiresAt", ', "exp": int(seconds(body["expiresAt"]))}', '}'),
 ("jwt", "the token pair of another attestation is accepted (no binding at all)", 'for k, v in want.items():', 'for k, v in ():'),
 ("jwt", "the condition hashes inside the token are not checked", 'if not _hashes(claims["results"])[0]:', 'if False:'),
 ("jwt", "a refuted pqJwt beside the attestation does not count", 'return status not in ("refuted",),', 'return True,'),
 ("JSON", "a member named twice: the last one counts", 'if k in out:', 'if False:'),
 ("JSON", "a second base64 spelling of the same signature", 'return raw if again == text else None', 'return raw'),
 ("JSON", "the canonical form does not sort", 'keys = sorted(v, key=lambda k: k.encode("utf-16-be")) if sort else list(v)', 'keys = list(v)'),
 ("11.3", "the counts of a trust profile are not checked", 'return not bad, "met', 'return True, "met'),
 ("ML-DSA", "the length of z is not checked", 'max(abs(v) for p in z for v in p) >= GAMMA1 - BETA', 'False'),
 ("ML-DSA", "an encoding of the hints that is not the only one", 'return None if any(y[index:OMEGA]) else h', 'return h'),
]
src = {n: open(os.path.join(here, n), encoding="utf-8").read() for n in ("state_reader.py", "mldsa65.py", "p256.py", "run_vectors.py", "more_cases.py", "mldsa65_nist.py")}
RUNS = [("the thirty", ["run_vectors.py", folder, "--now", "2026-12-31T00:00:00Z"]), ("more cases", ["more_cases.py", folder])]
RUNS += [("NIST", ["mldsa65_nist.py", nist])] if nist else []


def notice(files):
    d, out = tempfile.mkdtemp(prefix="insr-"), {}
    for k, text in files.items():
        open(os.path.join(d, k), "w", encoding="utf-8", newline="\n").write(text)
    for who, argv in RUNS:
        r = subprocess.run([sys.executable, "-I", "-B", "-c", "import sys; sys.path.insert(0, %r); sys.argv = sys.argv[1:]; import runpy; runpy.run_path(%r + '/' + sys.argv[0], run_name='__main__')" % (d, d)] + argv,
                           cwd=d, capture_output=True, text=True, encoding="utf-8")
        out[who] = r.returncode and ([x.split()[1].split("-")[0] for x in r.stdout.splitlines() if x.startswith("DIFF")] or ["yes"])
    shutil.rmtree(d)
    return out


if any(notice(src).values()):
    sys.exit("the reader does not pass before anything is broken")
groups = {}
for rule, what, old, new in BREAKS:
    n = "mldsa65.py" if rule == "ML-DSA" else "state_reader.py"
    if src[n].count(old) != 1:
        sys.exit("the text of %r is there %d times" % (what, src[n].count(old)))
    got = notice(dict(src, **{n: src[n].replace(old, new)}))
    first = next((who for who, _ in RUNS if got[who]), "nobody")
    groups.setdefault(first, []).append("  %-9s %s%s" % (rule, what, ": " + " ".join(got[first]) if first != "nobody" else ""))
for who in [w for w, _ in RUNS] + ["nobody"]:
    print("%s (%d)" % ({"the thirty": "noticed by the thirty vectors", "more cases": "not by them, but by more_cases.py", "NIST": "only by NIST's cases", "nobody": "by none of these"}[who], len(groups.get(who, []))))
    print("\n".join(groups.get(who, [])))
