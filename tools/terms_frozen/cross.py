#!/usr/bin/env python3
"""Two small fixtures about terms that change after dispatch, run against each other.

    ours:   terms-frozen-4.cjs in this folder (33 cases), unchanged.
    theirs: the Python block fed8eb-arch posted on aaif/wg-agentic-commerce#17 on 2026-12-26 at 16:30:57Z (17 cases).
            It carries no licence, so it is not in this repository. Save it yourself, unchanged, and name its path:

    python3 -I cross.py --theirs PATH [--out FILE]

Before anything of theirs runs, the file's sha256 must be 2af7f300...bb50 (THEIRS_SHA256 below). If it is not, the
harness stops and runs nothing. It is code this project did not write: run the harness with the network cut, for
example on macOS `sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 -I cross.py --theirs PATH`.
Python 3 standard library and Node.js only. Exit status: 0 the result is the one of 2026-12-27, 1 it differs,
2 no file, 3 the file is not the posted block, 4 the file did not print the report hash it posted.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import random
import runpy
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
READER = "terms-frozen-4.cjs"
THEIRS_SHA256 = "2af7f300adf80a9a1d132224428252d02c06e70d847523f78cfde4aee892bb50"
THEIRS_REPORT_SHA256 = "46ad245d722e42f76f4efcf4ab9eaf9df8be794b960d4a8b0a9364903aadd59a"   # the last word it prints
RESULT_SHA256_20261227 = "be1e4229972b9db04a399cdf038a7a8176f4835f26ee14cfb424e6a1b0ca050e"


def node(*a):
    r = subprocess.run(["node", os.path.join(HERE, "mine.cjs"), *a], check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout)


def encoding_inputs():
    """The made-up terms: 2000 of each class in SETS, then the odd inputs, as JSON lines. The same on every run."""
    rnd = random.Random(20261227)
    PRINTABLE = [chr(i) for i in range(0x20, 0x7f)]
    CONTROL = [chr(i) for i in range(0x00, 0x20)]
    OUTSIDE = [chr(i) for i in list(range(0xa0, 0x180)) + list(range(0x391, 0x3ca)) + list(range(0x3041, 0x3097))
               + list(range(0x4e00, 0x4e80)) + [0x1f600, 0x1f680, 0x20000]]

    def rint():
        return rnd.choice([0, 1, -1, 100, 2**53 - 1, -(2**53 - 1), rnd.randint(-10**6, 10**6), rnd.randint(-(2**53 - 1), 2**53 - 1)])

    def term(extra):
        t = {k: (rint() if k in ("revision", "amount") else "".join(rnd.choice(PRINTABLE) for _ in range(rnd.randint(0, 24))))
             for k in ["revision", "mode", "actor", "amount", "network", "token", "cancel_scope"]}
        if extra:                       # one value gets a character of the class
            k = rnd.choice(["mode", "actor", "network", "token", "cancel_scope"])
            v = list(t[k])
            v.insert(rnd.randint(0, len(v)), rnd.choice(extra))
            t[k] = "".join(v)
        items = list(t.items())
        rnd.shuffle(items)
        return json.dumps(dict(items))
    SETS = [("printable ASCII text, integers within 2^53", None), ("plus one control character below U+0020", CONTROL),
            ("plus U+007F", ["\x7f"]), ("plus one character outside ASCII", OUTSIDE)]
    N = 2000
    ODD = {"amount written 100.0": '{"actor":"a","amount":100.0}', "amount 1e-7": '{"actor":"a","amount":1e-7}',
           "integer above 2^53": '{"actor":"a","amount":9007199254740993}', "two keys, one above U+FFFF": '{"\\ud83d\\ude00":1,"\\uff5e":2}',
           "names that look like numbers": '{"actor":"a","2":"two","10":"ten"}',
           "the same, one level down": '{"actor":"a","lines":{"3":3,"20":2,"100":1}}',
           "one name above U+FFFF, one at U+E000": '{"actor":"a","\\ue000":1,"\\ud83d\\ude00":2}'}
    lines = [term(extra) for name, extra in SETS for _ in range(N)] + list(ODD.values())
    return SETS, N, ODD, lines


def cross(ns, work):
    """The result, from the names their file defines (verify, digest, cases, base). work: a directory for scratch files."""
    def tmp(name, obj):
        p = os.path.join(work, "_" + name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return p

    with open(os.path.join(HERE, READER), "rb") as f:
        R = {"our_reader": READER, "our_reader_sha256": hashlib.sha256(f.read()).hexdigest()}
    verify, digest, tcases = ns["verify"], ns["digest"], ns["cases"]

    # 1. their cases through our reader. actor, network -> payer, chain. Their terms carry no destination, attempt or
    #    finality, so both sides get the same constant.
    def ours_terms(t):
        return {"payer": t["actor"], "amount": t["amount"], "chain": t["network"], "token": t["token"], "destination": "D",
                "revision": t["revision"], "mode": t["mode"], "cancel_scope": t["cancel_scope"]}

    def ours_evidence(p):
        if p is None:
            return None
        e = {"payer": p["actor"], "chain": p["network"], "token": p["token"], "attempt": "A", "finality": "finalized"}
        e.update({"amount": p["amount"], "destination": "D"} if p["kind"] == "transfer" else {"kind": p["kind"], "scope": p["scope"]})
        return e

    mapped = [{"name": n, "approved_terms": ours_terms(a), "observed_terms": ours_terms(b), "evidence": ours_evidence(r)}
              for n, a, b, r, e in tcases]
    got = {x["name"]: x["ours"] for x in node(READER, "assess", tmp("theirs_for_ours.json", mapped))}
    t1 = [{"case": n, "theirs": verify(a, b, r), "ours": got[n]} for n, a, b, r, e in tcases]
    for x in t1:
        x["same_on_paid"] = (x["theirs"] == "MATCH") == (x["ours"] == "settled")
    R["their_cases_through_ours"] = t1
    R["their_cases"] = len(t1)
    R["their_cases_same_on_paid"] = sum(x["same_on_paid"] for x in t1)
    R["their_cases_differ"] = [x["case"] for x in t1 if not x["same_on_paid"]]
    R["their_cancelled_where_ours_says_unknown"] = [x["case"] for x in t1 if x["theirs"] == "CANCELLED" and x["ours"] == "unknown"]

    # 2. our cases through their verify. approved := the terms whose digest left with the request, observed := the
    #    buyer's own copy, proof := the evidence. Their proof has no place for destination, attempt or finality.
    mine = node(READER, "dump")
    R["our_own_run"] = mine["own_run"]

    def their_terms(t):
        return None if t is None else dict(revision=t.get("revision", 1), mode=t.get("mode"), actor=t["payer"],
                                           amount=t["amount"], network=t["chain"], token=t["token"], cancel_scope="order-A")

    def their_proof(e):
        return None if e is None else dict(kind="transfer", actor=e["payer"], amount=e["amount"], network=e["chain"],
                                           token=e["token"], scope="order-A")
    t2 = []
    for c in mine["cases"]:
        if c["sent_terms"] == "NO_PREIMAGE" or c["ours"] != c["want"]:
            raise RuntimeError("our case does not map: " + c["name"])
        th = verify(their_terms(c["sent_terms"]), their_terms(c["record"]["terms"]), their_proof(c["evidence"]))
        t2.append({"case": c["name"], "ours": c["ours"], "theirs": th, "same_on_paid": (th == "MATCH") == (c["ours"] == "settled")})
    R["our_cases_through_theirs"] = t2
    R["our_cases"] = len(t2)
    R["our_cases_same_on_paid"] = sum(x["same_on_paid"] for x in t2)
    R["our_cases_differ"] = [x["case"] for x in t2 if not x["same_on_paid"]]

    # 3. the bytes. Their digest is SHA-256 over json.dumps(sort_keys, no spaces, ensure_ascii=True). Does another
    #    language that writes RFC 8785 get the same 64 hex digits? Both sides parse the same input text.
    def posted(x):
        return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    def variant(x):
        return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    objs = []
    for n, a, b, r, e in tcases:
        for t in (a, b):
            if t not in objs:
                objs.append(t)
    js = node("-", "jcs", tmp("their_terms.jsonl", "\n".join(json.dumps(t) for t in objs) + "\n"))
    R["their_terms_objects"] = len(objs)
    R["their_terms_objects_same_digest_in_node"] = sum(digest(t) == js[i]["d"] for i, t in enumerate(objs))
    R["their_base_digest"] = digest(ns["base"])
    R["their_base_digest_in_node"] = js[objs.index(ns["base"])]["d"]

    SETS, N, ODD, lines = encoding_inputs()
    js = node("-", "jcs", tmp("enc_inputs.jsonl", "\n".join(lines) + "\n"))
    enc = {}
    for si, (name, extra) in enumerate(SETS):
        a = b = 0
        for i in range(si * N, (si + 1) * N):
            x = json.loads(lines[i])
            if hashlib.sha256(posted(x).encode()).hexdigest() != digest(x):
                raise RuntimeError("their digest is not sha256 over the posted form")
            a += digest(x) == js[i]["d"]
            b += hashlib.sha256(variant(x).encode("utf-8")).hexdigest() == js[i]["d"]
        enc[name] = {"terms": N, "same_bytes_as_posted": a, "same_bytes_with_ensure_ascii_false": b}
    R["encoding_sets"] = enc
    R["encoding_odd"] = {}
    for j, (name, line) in enumerate(ODD.items()):
        x = json.loads(line)
        nd = bytes.fromhex(js[len(SETS) * N + j]["s"]).decode("utf-8")
        R["encoding_odd"][name] = {"python_as_posted": posted(x), "python_ensure_ascii_false": variant(x), "node": nd,
                                   "same": posted(x) == nd or variant(x) == nd}
    return R


def canonical(R):
    return json.dumps(R, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def verdict(raw):
    """What to print and the exit status, for the canonical text of a result."""
    got = hashlib.sha256(raw.encode()).hexdigest()
    if got == RESULT_SHA256_20261227:
        return "result sha256 %s\nthe same result as on 2026-12-27" % got, 0
    return "result sha256 %s\ndiffers from the result of 2026-12-27 (%s)" % (got, RESULT_SHA256_20261227), 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--theirs", required=True, help="the posted Python block, saved unchanged")
    ap.add_argument("--out", help="write the whole result here as JSON")
    args = ap.parse_args(argv)
    if not os.path.isfile(args.theirs):
        print("no file at " + args.theirs)
        return 2
    with open(args.theirs, "rb") as f:
        have = hashlib.sha256(f.read()).hexdigest()
    if have != THEIRS_SHA256:     # checked before anything of theirs runs
        print("not the posted block: sha256 %s, want %s. Nothing was run." % (have, THEIRS_SHA256))
        return 3
    out = subprocess.run([sys.executable, "-I", args.theirs], check=True, capture_output=True, text=True, encoding="utf-8").stdout.split()
    if not report_ok(out):
        print("their file did not print the report hash it posted (%s)" % (out[-1] if out else "nothing"))
        return 4
    with contextlib.redirect_stdout(io.StringIO()):
        ns = runpy.run_path(args.theirs)
    return report(ns, have, out[-1], args.out)


def report_ok(words):
    """Their file, run, printed the report hash they posted as its last word."""
    return bool(words) and words[-1] == THEIRS_REPORT_SHA256


def report(ns, have, their_report, out_path):
    """Run both ways, write and print the result, and give the exit status."""
    with tempfile.TemporaryDirectory() as work:
        R = cross(ns, work)
    R["their_code_sha256"] = have
    R["their_report_sha256"] = their_report
    raw = canonical(R)
    if out_path:
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(raw + "\n")
    print(json.dumps({k: v for k, v in R.items() if not k.endswith(("_through_ours", "_through_theirs"))}, indent=1, ensure_ascii=True))
    for x in R["their_cases_through_ours"]:
        print("theirs>ours", x["case"].ljust(22), x["theirs"].ljust(17), x["ours"].ljust(8), "" if x["same_on_paid"] else "DIFFER")
    for x in R["our_cases_through_theirs"]:
        print("ours>theirs", x["case"].ljust(52), x["ours"].ljust(8), x["theirs"].ljust(17), "" if x["same_on_paid"] else "DIFFER")
    line, status = verdict(raw)
    print(line)
    return status


if __name__ == "__main__":
    sys.exit(main())
