"""Self-test for order-record-holder-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/order_record_holder/selftest.py
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_corpus  # noqa: E402
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-record-holder-v0.json")
FAILS = 0
BEST = 'copy = next((c for c in ("valid", "other", "invalid") if c in copies), "none")'
HOLDER = 'holder = next((h for h in REPLIES if h in said), "no_answer")'
CHECK = "        raw = unpack(r.get(\"bytes_base64\"))\n"
# a plausible mistake: what it does, and the line of reader.py it changes
WRONG = (
    ("a holder who does not answer makes the record invalid", BEST, 'copy = next((c for c in ("valid", "other", "invalid") if c in copies), "invalid")'),
    ("no such record and no answer are the same", HOLDER, 'holder = "returned" if "returned" in said else "no_answer"'),
    ("nothing came back, so the record never existed", '"record": "shown" if shown else "unknown"',
     '"record": "shown" if shown else "unknown" if "returned" in said else "none"'),
    ("a changed copy settles the dispute", '"next": "use_it" if shown else "ask_again"', '"next": "use_it" if shown or copy == "invalid" else "ask_again"'),
    ("the last reply counts, not the best copy", "    for r in replies:\n", "    for r in replies[-1:]:\n"),
    ("the first reply counts, not the best copy", "    for r in replies:\n", "    for r in replies[:1]:\n"),
    ("any changed copy spoils the good one", BEST, 'copy = next((c for c in ("invalid", "other", "valid") if c in copies), "none")'),
    ("any record of the signer will do", "elif named is not None and hashlib.sha256(raw).hexdigest() != named:", "elif False:"),
    ("a signature is not needed when the digest fits", "if not signed(key, raw, r.get(\"sig_hex\")):", "if raw is None or (hashlib.sha256(raw).hexdigest() != named and not signed(key, raw, r.get(\"sig_hex\"))):"),
    ("two signed records without a digest: take either", "if len(proper) > 1:", "if False:"),
    ("two copies of one record without a digest are two records", "proper.add(raw)", "proper.add((len(proper), raw))"),
    ("a byte order mark is dropped before the check", CHECK, CHECK + "        raw = raw[3:] if raw and raw[:3] == b'\\xef\\xbb\\xbf' else raw\n"),
    ("UTF-16 is written as UTF-8 before the check", CHECK, CHECK + "        raw = raw.decode('utf-16').encode() if raw and raw[:2] == b'\\xff\\xfe' else raw\n"),
    ("a record nobody asked for is a record the holder lacks", 'if h in said), "no_answer")', 'if h in said), "not_found")'),
)


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(old, new):
    """reader.py's read with one place changed."""
    src = open(os.path.join(HERE, "reader.py"), encoding="utf-8").read()
    if src.count(old) != 1:
        raise ValueError("reader.py does not hold this once: " + old)
    space = {"__name__": "wrong"}
    exec(compile(src.replace(old, new), "wrong reader", "exec"), space)   # our own file, one place changed
    return space["read"]


def answer(read, case):
    try:
        return read(copy.deepcopy(case))
    except Exception:
        return "error"


def javascript(batch):
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            json.dump(batch, f)
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            return {}
        with open(dst, encoding="utf-8") as f:
            return {k: ("error" if "error" in v else v) for k, v in json.load(f).items()}


def damaged(cases, rnd):
    """A case with its replies mixed with another's, and one or two members replaced or dropped."""
    c = copy.deepcopy(rnd.choice(cases))
    other = copy.deepcopy(rnd.choice(cases))
    c["replies"] = rnd.sample(c["replies"] + other["replies"], rnd.randint(0, len(c["replies"] + other["replies"])))
    b64 = build_corpus.returned(build_corpus.RECORD)["bytes_base64"]
    junk = (None, True, 0, "", "x", [], {}, "returned", "not_found", "no_answer", b64, b64 + "\n", b64[:-1], b64.replace("/", "_"), "QQ==", "QR==",
            "QQ", build_corpus.THEIR_PUBLIC, build_corpus.THEIR_PUBLIC.upper(), build_corpus.THEIR_PUBLIC + "\n", build_corpus.THEIR_SIGNATURE,
            build_corpus.THEIR_SIGNATURE.upper(), "0" * 64, "f" * 64, "0" * 128, build_corpus.sha(build_corpus.RECORD), other["named_sha256"])
    for _ in range(rnd.randint(0, 2)):
        spots = [(c, "named_sha256")] * 2 + [(c["signer"], "ed25519_public_hex")] + [(r, k) for r in c["replies"] for k in list(r)] * 2
        where, k = rnd.choice(spots)
        if rnd.random() < 0.1 and where is not c and where is not c["signer"]:
            where.pop(k, None)
        else:
            where[k] = rnd.choice(junk)
    return c


def main():
    with open(CORPUS, encoding="utf-8") as f:
        C = json.load(f)
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 22 cases", len(C["cases"]) == len(want) == 22)
    t("python reader: every case", all(answer(reader.read, c["case"]) == c["want"] for c in C["cases"]))
    t("javascript reader: every case", javascript([{"name": c["name"], "case": c["case"]} for c in C["cases"]]) == want)
    t("only a valid copy shows the record", all((w["record"] == "shown") == (w["copy"] == "valid") for w in want.values()))
    for what, old, new in WRONG:
        read = wrong(old, new)
        caught = [c["name"][:5] for c in C["cases"] if answer(read, c["case"]) != c["want"]]
        t("wrong reader, '%s', is caught (%s)" % (what, ", ".join(caught) or "by no case"), bool(caught))
    rnd = random.Random(20261227)
    batch = [{"name": "d%d" % i, "case": damaged([c["case"] for c in C["cases"]], rnd)} for i in range(4000)]
    py = {b["name"]: answer(reader.read, b["case"]) for b in batch}
    js = javascript(batch)
    apart = [n for n in py if py[n] != js.get(n)]
    kinds = {json.dumps(v, sort_keys=True) for v in py.values()}
    t("both readers give the same answers on 4000 damaged cases (%d apart, %d kinds of answer)" % (len(apart), len(kinds)),
      not apart and len(kinds) == 6)
    for n in apart[:4]:
        print("     ", n, py[n], js.get(n), json.dumps(next(b["case"] for b in batch if b["name"] == n))[:1200])
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
