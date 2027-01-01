#!/usr/bin/env python3
"""Fuzzing of the board's code that reads what outside implementations produce. Run after tools/tsunagi/fetch_hs.py.

Everything an implementation hands back is untrusted: what it prints, the output file it writes, and the tape lines its
job log carries. This test feeds the board's readers and scorers seeded random and mutated inputs (valid outputs with
bytes flipped, cut or repeated, deep nesting, huge numbers, control and surrogate characters, wrong types) and checks
that each one either returns a well-formed result or says "no output", and never raises or passes what it should not:

- run_board.parse(kind, ...) for every kind: a result dict; passed only with exit 0 and reproduced == of == total.
- run_board.read_back(data): None or the parsed output, for any string as the kept bytes.
- tape_gate.read_log(...): a 4-tuple or None, for any log text.
- each corpus scorer (score(name, cases, result, total)) and the approval and canonical scorers, for any result value: a
  cell with 0 <= reproduced <= of == the number of cases and one per_vector entry per case, nothing reproduced when the
  output is not an object, and a cell the board can write as JSON once cleaned. A correct answer to every case, the
  starting point of the mutations, reproduces every case.

The seeds are fixed, so a failure reproduces. TSUNAGI_FUZZ_ROUNDS raises the number of rounds (default 300 per target).
"""

import base64
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ci_run  # noqa: E402
import tape_gate  # noqa: E402

ROUNDS = int(os.environ.get("TSUNAGI_FUZZ_ROUNDS", "300"))
FAILS = []


def fail(what, value):
    FAILS.append(what)
    if len(FAILS) <= 20:
        print("FAIL: %s with %r" % (what, repr(value)[:300]))


ODD = ["", "\x00", "\ufeff", "\ud800", "\u202e", "\r", "\n" * 3, "9" * 400, "-0", "1e400", "NaN", "Infinity",
       "{", "}", "[" * 2000, "]" * 3, "\"", "\\", "ALL PASS", " verdict signatures reproduced", " agree", " passed",
       " failed", "ok", "NG", "Passed!  - Failed: 0, Passed: ", "Test summary: total: ", "TSUNAGI_TAPE ",
       "TSUNAGI_TAPE_PART ", "TSUNAGI_TAPE_TOO_LARGE ", "/", "999999999", "0", "2026-12-19T00:00:00Z "]


def rand_text(rng, n=None):
    n = rng.randint(0, 60) if n is None else n
    out = []
    for _ in range(n):
        r = rng.random()
        if r < 0.45:
            out.append(rng.choice(ODD))
        elif r < 0.8:
            out.append("".join(chr(rng.randint(32, 126)) for _ in range(rng.randint(1, 12))))
        else:
            out.append(chr(rng.choice([rng.randint(0, 31), rng.randint(0x80, 0xffff), rng.randint(0x10000, 0x10ffff)])))
    return "".join(out)


def mutate(rng, s):
    if not s:
        return rand_text(rng)
    b = list(s)
    for _ in range(rng.randint(1, 6)):
        op = rng.random()
        i = rng.randrange(len(b)) if b else 0
        if op < 0.3 and b:
            b[i] = rng.choice(ODD) or "x"
        elif op < 0.5 and b:
            del b[i:i + rng.randint(1, 20)]
        elif op < 0.7:
            b[i:i] = list(rand_text(rng, 2))
        elif op < 0.85 and b:
            b = b[:i] + b[i:i + 50] * rng.randint(2, 5) + b[i + 50:]
        else:
            b = b[:i]
    return "".join(b)


def rand_value(rng, depth=0):
    r = rng.random()
    if depth > 4 or r < 0.25:
        return rng.choice([None, True, False, 0, -1, 10 ** 30, 1.5, float("nan"), "", rand_text(rng, 3), [], {}])
    if r < 0.5:
        return [rand_value(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    if r < 0.6:
        return rand_text(rng, 4)
    return {rng.choice(["results", "id", "matches", "verdict", "reason", "cases", "ok", rand_text(rng, 2)]):
            rand_value(rng, depth + 1) for _ in range(rng.randint(0, 5))}


def shaped_like(rng, valid):
    """A result shaped like a valid one, with keys kept and values replaced, removed or retyped."""
    if isinstance(valid, dict):
        out = {}
        for k, v in valid.items():
            r = rng.random()
            if r < 0.15:
                continue
            out[k] = rand_value(rng) if r < 0.45 else shaped_like(rng, v)
        if rng.random() < 0.2:
            out[rand_text(rng, 2)] = rand_value(rng)
        return out
    if isinstance(valid, list):
        items = [shaped_like(rng, v) for v in valid]
        rng.shuffle(items)
        return items[:rng.randint(0, len(items))] if rng.random() < 0.3 else items
    return rand_value(rng) if rng.random() < 0.5 else valid


rb = ci_run.board_module()
rng = random.Random(20261219)

# 1. parse() for every kind: what an implementation prints
SAMPLES = {
    "count_line": "12/12 verdict signatures reproduced",
    "all_pass": "ALL PASS",
    "approval_lines": "ok v1 accepted\nNG v2 refused reason\n1/2 agree",
    "json_results": json.dumps({"results": [{"id": "a", "matches": True, "canonical_sha256": "0" * 64}]}),
    "pytest": "5 passed, 1 failed",
    "dotnet_test": "Passed!  - Failed: 0, Passed: 11, Skipped: 0, Total: 11",
    "expectation_lines": "PASS  a\nFAIL  b detail\nNOTE  c\n\n1 expectation failures: ['b']",
}
for kind, sample in SAMPLES.items():
    for _ in range(ROUNDS):
        out = mutate(rng, sample) if rng.random() < 0.6 else rand_text(rng)
        code = rng.choice([0, 0, 1, -9, 137])
        total = rng.choice([1, 2, 5, 11, 12])
        try:
            r = rb.parse(kind, code, out, total)
        except Exception as e:  # noqa: BLE001
            fail("parse(%s) raised %s" % (kind, type(e).__name__), out)
            continue
        if not isinstance(r, dict) or not isinstance(r.get("passed"), bool):
            fail("parse(%s) returned a malformed result" % kind, out)
        elif r["passed"] and not (code == 0 and r["reproduced"] == r["of"] == total):
            fail("parse(%s) passed without exit 0 and every case" % kind, out)
try:
    rb.parse("no-such-kind", 0, "", 1)
    fail("parse accepted an unknown kind", "no-such-kind")
except ValueError:
    pass

# 2. read_back(): the output file's bytes as a tape kept them
good = base64.b64encode(json.dumps({"results": [{"id": "x", "verdict": "accepted"}]}).encode()).decode()
for _ in range(ROUNDS):
    r = rng.random()
    data = mutate(rng, good) if r < 0.4 else (
        base64.b64encode(rand_text(rng).encode("utf-8", "surrogatepass")).decode() if r < 0.8 else rand_text(rng))
    try:
        v = rb.read_back(data)
    except Exception as e:  # noqa: BLE001
        fail("read_back raised %s" % type(e).__name__, data)
        continue
    if v is not None and not isinstance(v, (dict, list, str, int, float, bool)):
        fail("read_back returned %s" % type(v).__name__, data)

# 3. tape_gate.read_log(): the job log lines that carry a tape
iid = "some-row"
line = "2026-12-19T00:00:00Z TSUNAGI_TAPE %s %s" % (iid, "a" * 64)
part = "TSUNAGI_TAPE_PART %s 1/2 %s" % (iid, base64.b64encode(b"tape").decode())
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "log.txt")
    for _ in range(ROUNDS):
        lines = [rng.choice([mutate(rng, line), mutate(rng, part), rand_text(rng), line, part]) for _ in range(rng.randint(0, 12))]
        with open(p, "w", encoding="utf-8", errors="surrogatepass", newline="\n") as f:
            f.write("\n".join(lines))
        try:
            v = tape_gate.read_log(p, iid)
        except Exception as e:  # noqa: BLE001
            fail("read_log raised %s" % type(e).__name__, lines)
            continue
        if v is not None and not (isinstance(v, tuple) and len(v) == 4):
            fail("read_log returned a malformed result", lines)


# 4. the corpus scorers: whatever an implementation's output file holds
def check_score(label, fn, cases, valid):
    r = fn(valid)
    if r.get("reproduced") != len(cases) or r.get("extra_cases"):
        fail("%s did not reproduce every case from a correct answer (a fault in this test)" % label, r.get("reproduced"))
    for _ in range(ROUNDS):
        result = shaped_like(rng, valid) if rng.random() < 0.7 else rand_value(rng)
        try:
            r = fn(result)
        except Exception as e:  # noqa: BLE001
            fail("%s raised %s" % (label, type(e).__name__), result)
            continue
        rep, of = r.get("reproduced") if isinstance(r, dict) else None, r.get("of") if isinstance(r, dict) else None
        if (not isinstance(rep, int) or isinstance(rep, bool) or of != len(cases) or not 0 <= rep <= of
                or not isinstance(r.get("per_vector"), dict) or set(r["per_vector"]) != set(cases)):
            fail("%s returned a malformed cell" % label, result)
            continue
        if not isinstance(result, dict) and rep:
            fail("%s reproduced cases from an output that is not an object" % label, result)
        try:
            json.dumps(rb.clean(r), ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, RecursionError) as e:
            fail("%s returned a cell the board cannot write (%s)" % (label, type(e).__name__), result)


def correct(label, cases):
    """A correct answer to every case, in the shape each scorer reads."""
    if label == "receipt":
        return {k: {"accepted": w, "why": []} for k, w in cases.items()}
    if label in ("lostack", "aicatalog", "n3"):
        return {k: dict(w) for k, w in cases.items()}
    if label == "payment":
        return {k: {"settled": w[0], "reviewed": w[1], "why": []} for k, w in cases.items()}
    if label in ("cll", "trace"):
        return {k: {"value": w} for k, w in cases.items()}
    if label == "v4lab":
        return {k: dict(w) for k, w in cases.items()}
    if label == "receiptos":
        return {k: {"files": w["files"], "checks": w["checks"], "outcome": w["outcome"], "reasonCode": w["reasonCode"],
                    "selectorInvoked": w["selectorInvoked"], "audit": {"outcome": w["outcome"], "result_digest_matches": True},
                    "audit_summary": w["audit_summary"]} for k, w in cases.items()}
    if label == "avow":
        return {k: {"inputs": {"matched": w["inputs"], "failed": 0}, "signature": dict(w["signature"]),
                    "artifact_correspondence": dict(w["artifact_correspondence"]),
                    "claims": {x["claim_id"]: {"outcome": x["outcome"], "reason_codes": x["reason_codes"]} for x in w["claims"]},
                    "own_comparison": {"pass": 2 + len(w["claims"]), "fail": 0}, "commitment": w["commitment"],
                    "result": w["result_line"], "exits": {"verify.mjs": 0}} for k, w in cases.items()}
    if label == "kvrmref":
        return {k: {"run_id": w["run_id"], "status": w["status"], "checks": [list(x) for x in w["checks"]],
                    "not_run": list(w.get("not_run", [])), "four_column_checks": dict(w["four_column_checks"]),
                    "receipt_sha256": w["receipt_sha256"], "registry_recomputed_digest": w["registry_recomputed_digest"],
                    "registry_file": w["registry_file"], "runtime_supplied": w["runtime_supplied"],
                    "receipt_id": w["receipt_id"], "exit": 0} for k, w in cases.items()}
    if label == "approval":
        return {k: {"result": w["result"], "reason": w["reason"]} for k, w in cases.items()}
    return {k: ({"rejected": True, "why": "x"} if "rejected" in w else {"canonical_hex": w["canonical_hex"]}) for k, w in cases.items()}


SCORED = 0
for label, mod in (("receipt", rb.RECEIPT), ("lostack", rb.LOSTACK), ("payment", rb.PAYMENT), ("cll", rb.CLL),
                   ("trace", rb.TRACE), ("v4lab", rb.V4LAB), ("receiptos", rb.RECEIPTOS),
                   ("avow", rb.AVOW), ("kvrmref", rb.KVRMREF), ("aicatalog", rb.AICATALOG), ("n3", rb.N3)):
    for name in list(mod.CORPORA)[:3 if label == "aicatalog" else 2]:
        cases = mod.load(name)[0]
        check_score("%s.score(%s)" % (label, name), lambda res, m=mod, n=name, c=cases: m.score(n, c, res, len(c)), cases,
                    correct(label, cases))
        SCORED += 1
for name in list(rb.APPROVAL_CORPORA)[:1]:
    cases = rb.load_approval_corpus(name)[0]
    check_score("score_approval(%s)" % name, lambda res, c=cases: rb.score_approval(c, res, len(c)), cases, correct("approval", cases))
    SCORED += 1
for name in list(rb.CANONICAL_CORPORA)[:1]:
    cases = rb.load_canonical_corpus(name)[0]
    check_score("score_canonical(%s)" % name, lambda res, c=cases: rb.score_canonical(c, res, len(c)), cases, correct("canonical", cases))
    SCORED += 1
if SCORED < 12:
    fail("fewer scorers fuzzed than expected", SCORED)

if FAILS:
    print("%d failed" % len(FAILS))
    sys.exit(1)
print("fuzz_untrusted: all checks passed (%d rounds per target, %d scorers)" % (ROUNDS, SCORED))
