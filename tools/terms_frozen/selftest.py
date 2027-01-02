#!/usr/bin/env python3
"""Self-test for tools/terms_frozen, offline, without the other fixture. Run from anywhere:

    python3 -I tools/terms_frozen/selftest.py

It checks that terms-frozen-4.cjs is the file compared on 2026-12-27 and passes its 33 cases, that each of the 28
wrong readers in wrong_readers.py fails a case, and that cross.py maps both ways and counts the bytes as it should.
For the last part it uses a stand-in written here, with the names cross.py reads from the other file (verify, digest,
cases, base); the other file itself is not in this repository and is not needed. Python 3 standard library and Node.js.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cross  # noqa: E402
import wrong_readers  # noqa: E402

READER_SHA256 = "cbb281a52e4d6c90bab0a2671505a96006f2962ea56e4356b8bc46a1d6b3a1bf"   # the reader compared on 2026-12-27
ENC_INPUTS_SHA256 = "756a893aa2b4389ed97c03137763a9c4953d26e440988bdd66093f72a7804ae8"   # cross.py's made-up inputs that day
FAILS = 0


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


# A stand-in for the other fixture, written for this test: terms have revision, mode, actor, amount, network, token and
# cancel_scope; a proof is a transfer or a cancel. It is not their code and need not agree with it.
def _digest(t):
    return hashlib.sha256(json.dumps(t, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _verify(approved, observed, proof):
    if approved is None or observed is None or _digest(approved) != _digest(observed):
        return "HOLD_TERMS_DRIFT"
    if proof is None:
        return "UNKNOWN"
    if proof["kind"] == "cancel":
        return "CANCELLED" if proof["scope"] == approved["cancel_scope"] else "UNKNOWN"
    if proof.get("scope") == "void":      # a transfer it counts as cancelled: our reader settles it, so they come out apart
        return "CANCELLED"
    if any(proof[k] != approved[k] for k in ("actor", "network", "token")):
        return "UNKNOWN"
    a, p = approved["amount"], proof["amount"]
    if type(a) is not int or type(p) is not int:
        return "UNKNOWN"
    if approved["mode"] == "exact":
        return "MATCH" if p == a else "UNKNOWN"
    if approved["mode"] == "minimum":
        return "MATCH" if p >= a else "UNKNOWN"
    if approved["mode"] == "any":         # a mode our reader does not know: here, the two must come out apart
        return "MATCH"
    return "UNKNOWN"


_BASE = dict(revision=1, mode="exact", actor="buyer", amount=100, network="net", token="tok", cancel_scope="order-A")
_MIN = dict(_BASE, mode="minimum")


def _pay(**k):
    return dict(dict(kind="transfer", actor="buyer", amount=100, network="net", token="tok", scope="order-A"), **k)


_CASES = [
    ("exact_paid", _BASE, _BASE, _pay(), "MATCH"),
    ("exact_paid_more", _BASE, _BASE, _pay(amount=101), "UNKNOWN"),
    ("minimum_paid_more", _MIN, _MIN, _pay(amount=101), "MATCH"),
    ("cancel_in_scope", _BASE, _BASE, _pay(kind="cancel"), "CANCELLED"),
    ("amount_drift", _BASE, dict(_BASE, amount=101), _pay(), "HOLD_TERMS_DRIFT"),
    ("no_proof", _BASE, _BASE, None, "UNKNOWN"),
    ("other_actor", _BASE, _BASE, _pay(actor="x"), "UNKNOWN"),
    ("any_mode", dict(_BASE, mode="any"), dict(_BASE, mode="any"), _pay(), "MATCH"),
    ("drift_paid_to_the_copy", _BASE, dict(_BASE, amount=101), _pay(amount=101), "HOLD_TERMS_DRIFT"),
    ("void_transfer", _BASE, _BASE, _pay(scope="void"), "CANCELLED"),
]
STAND_IN = {"verify": _verify, "digest": _digest, "cases": _CASES, "base": _BASE}


def main():
    path = os.path.join(HERE, "terms-frozen-4.cjs")
    with open(path, "rb") as f:
        src = f.read()
    t("terms-frozen-4.cjs is the reader compared on 2026-12-27 (sha256 cbb281a5...)", hashlib.sha256(src).hexdigest() == READER_SHA256)
    r = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    t("terms-frozen-4.cjs passes its own 33 cases", r.returncode == 0 and r.stdout.strip() == "33/33 passed")

    dump = cross.node("terms-frozen-4.cjs", "dump")
    cs = dump["cases"]
    t("mine.cjs dump: 33 cases, each answered as the case wants, each digest that went out traced to its terms",
      dump["own_run"] == ["33/33 passed"] and len(cs) == 33 and all(c["ours"] == c["want"] for c in cs)
      and all(c["sent_terms"] != "NO_PREIMAGE" for c in cs) and sum(c["sent_terms"] is None for c in cs) == 1)

    text = src.decode("utf-8")
    names = [n for n, _ in wrong_readers.readers(text)]
    t("28 wrong readers, each a different change", len(names) == len(set(names)) == 28)
    with tempfile.TemporaryDirectory() as work:
        rc, case = wrong_readers.run(text, work, "unchanged")
        t("the unchanged reader, run the way the wrong ones are, passes", rc == 0 and case == "")
        rc, case = wrong_readers.run(text.replace("const PAID", "const PAID PAID", 1), work, "broken")
        t("a reader that does not load is not counted as caught", rc != 0 and not wrong_readers.caught(text, rc, case))
        for name, bad in wrong_readers.readers(text):
            rc, case = wrong_readers.run(bad, work, name)
            t("wrong reader, '%s', is caught (%s)" % (name, case or "by no case"), wrong_readers.caught(text, rc, case))

    with tempfile.TemporaryDirectory() as work:
        R = cross.cross(STAND_IN, work)
    t("cross: our reader named with its sha256", R["our_reader"] == "terms-frozen-4.cjs" and R["our_reader_sha256"] == READER_SHA256)
    t("cross: the stand-in's 10 cases through our reader, apart on the mode ours does not know and the void transfer,"
      " only the cancel ours says unknown to listed as such",
      R["their_cases"] == 10 and R["their_cases_same_on_paid"] == 8 and R["their_cases_differ"] == ["any_mode", "void_transfer"]
      and R["their_cancelled_where_ours_says_unknown"] == ["cancel_in_scope"]
      and [x["ours"] for x in R["their_cases_through_ours"]] == ["settled", "unknown", "settled"] + ["unknown"] * 6 + ["settled"]
      and [x["theirs"] for x in R["their_cases_through_ours"]] == [c[4] for c in _CASES])
    t("cross: our 33 cases through the stand-in, apart where it has no place for destination, attempt and finality, and"
      " where ours refuses an amount of zero or less or an unpaired surrogate",
      R["our_cases"] == 33 and R["our_cases_same_on_paid"] == 24 and R["our_cases_differ"] == [
          "payment fits only the new destination", "record of another attempt", "not final yet",
          "exact, amount zero on both sides", "exact, amount below zero on both sides", "minimum of zero, nothing paid",
          "minimum below zero, a real payment", "unpaired surrogate in a value of the terms",
          "unpaired surrogate in a key of the terms"])
    t("cross: the terms objects digest the same in Node", R["their_terms_objects"] == 4
      and R["their_terms_objects_same_digest_in_node"] == 4 and R["their_base_digest"] == R["their_base_digest_in_node"] == _digest(_BASE))
    sets, n, odd, lines = cross.encoding_inputs()
    t("cross: the 8007 made-up inputs are the ones of 2026-12-27 (sha256 756a893a...)", len(lines) == 8007 and hashlib.sha256(
        ("\n".join(lines) + "\n").encode("utf-8")).hexdigest() == ENC_INPUTS_SHA256)
    want = {"printable ASCII text, integers within 2^53": (2000, 2000), "plus one control character below U+0020": (2000, 2000),
            "plus U+007F": (0, 2000), "plus one character outside ASCII": (0, 2000)}
    got = {k: (v["same_bytes_as_posted"], v["same_bytes_with_ensure_ascii_false"]) for k, v in R["encoding_sets"].items()}
    t("cross: 8000 made-up terms, the bytes as on 2026-12-27 %s" % json.dumps(got), got == want)
    odd = {k: v["same"] for k, v in R["encoding_odd"].items()}
    t("cross: of the seven odd inputs, five come out apart in Node, as on 2026-12-27 (100.0, 1e-7, above 2^53, and two"
      " pairs of keys sorted by UTF-16 units there and by code points in Python), and names that look like numbers come out"
      " the same, at the top and one level down", odd == {
        "amount written 100.0": False, "amount 1e-7": False, "integer above 2^53": False, "two keys, one above U+FFFF": False,
        "names that look like numbers": True, "the same, one level down": True, "one name above U+FFFF, one at U+E000": False}
      and R["encoding_odd"]["two keys, one above U+FFFF"]["node"] == "{\"\U0001f600\":1,\"\uff5e\":2}"
      and R["encoding_odd"]["names that look like numbers"]["node"] == '{"10":"ten","2":"two","actor":"a"}'
      and R["encoding_odd"]["the same, one level down"]["node"] == '{"actor":"a","lines":{"100":1,"20":2,"3":3}}'
      and R["encoding_odd"]["one name above U+FFFF, one at U+E000"]["node"] == "{\"actor\":\"a\",\"\U0001f600\":2,\"\ue000\":1}")

    real_node = cross.node

    def no_preimage(*a):
        d = real_node(*a)
        if a[1:] == ("dump",):
            d["cases"][0]["sent_terms"] = "NO_PREIMAGE"
        return d
    cross.node = no_preimage
    try:
        with tempfile.TemporaryDirectory() as work:
            cross.cross(STAND_IN, work)
        stopped = False
    except RuntimeError:
        stopped = True
    finally:
        cross.node = real_node
    t("cross: a case of ours whose digest leads to no terms stops the run", stopped)
    t("cross.py wants the posted report hash as the last word their file prints", cross.report_ok(["x", cross.THEIRS_REPORT_SHA256])
      and not cross.report_ok([]) and not cross.report_ok([cross.THEIRS_REPORT_SHA256, "x"]))
    with tempfile.TemporaryDirectory() as work:
        out = os.path.join(work, "r.json")
        status = cross.report(STAND_IN, "0" * 64, "1" * 64, out)
        with open(out, encoding="utf-8") as f:
            w = json.load(f)
    t("cross.py with another fixture writes its result and exits 1 (not the result of 2026-12-27)", status == 1
      and w["their_code_sha256"] == "0" * 64 and w["their_report_sha256"] == "1" * 64 and w["their_cases"] == 10)
    line, status = cross.verdict(cross.canonical({"our_cases": 30}))
    t("cross.py says a result that is not the one of 2026-12-27 differs, and exits 1", status == 1 and "differs" in line)
    with tempfile.TemporaryDirectory() as work:
        mark = os.path.join(work, "ran")
        other = os.path.join(work, "other.py")
        with open(other, "w", encoding="utf-8", newline="\n") as f:
            f.write("open(%r, 'w').write('ran')\n" % mark)
        t("cross.py stops when there is no file", cross.main(["--theirs", os.path.join(work, "missing.py")]) == 2)
        t("cross.py stops on a file that is not the posted block, and runs nothing of it",
          cross.main(["--theirs", other]) == 3 and not os.path.exists(mark))
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
