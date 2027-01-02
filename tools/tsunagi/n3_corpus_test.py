#!/usr/bin/env python3
"""How the board referees ReceiptOS N3, rule 5, draft 2 (n3_corpus.py), offline.

    python3 -I tools/tsunagi/n3_corpus_test.py                 the checks
    python3 -I tools/tsunagi/n3_corpus_test.py --batch FILE    write the six cases without their answers
    python3 -I tools/tsunagi/n3_corpus_test.py --score FILE    score the answers of a reader, as the board does
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WHERE = os.path.join(ROOT, "tools", "n3_rule5_draft2")
ADAPTER = os.path.join(HERE, "adapters", "record_files_batch.py")
NAME = "nosai-kvrm-n3-rule5-draft2-5e3d8de1"
# as the packet's SHA256SUMS lists them at 5e3d8de1
SAME = {"read_draft2.py": "80f0060ba1d58d019726a182df1fa56c928e4e0242eb0e88894dbc5cfcf4fe7f", "read_draft2.mjs": "4a2ce22005064ccecd27c62b69cec97ca4b6d3a6b60cb391101e30b719e62ec0", "KVRM-MIT.txt": "711e2f0c937cb6d2fe0a18a680e37ebc39653bec3e667d75e9f58c2b0cdd6e8f"}
MADE = {"C": "NOT_DECIDED/DRAFT_SCOPE_ENDED/true/true", "D": "REFUTED/CONFIG_BINDING_MISMATCH/false/true",
        "E": "REFUTED/CONFIG_BINDING_MISMATCH/false/false", "F": "REFUTED/CONFIG_BINDING_MISMATCH/true/false",
        "G": "REFUTED/CONFIG_BINDING_MISMATCH/false/false", "H": "REFUTED/CONFIG_BINDING_MISMATCH/false/true"}
COUNT, FAILS, NOT_RUN = [0], [], []


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def not_run(what, why):
    """Windows only: a case that cannot run there is said, counted, and never counted as passed (exit 77)."""
    print("NOT RUN (Windows) %s: %s" % (what, why), flush=True)
    NOT_RUN.append(what)


def check(what, ok, detail=None):
    COUNT[0] += 1
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)
        if detail is not None:
            print("      " + str(detail)[:600])


def answers(command, batch, extra=()):
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8") as f:
            json.dump(batch, f)
        p = subprocess.run([sys.executable, "-I", "-B", ADAPTER, *extra, src, out, "--", *command], cwd=WHERE, capture_output=True, text=True)
        if p.returncode != 0:
            return None
        with open(out, encoding="utf-8") as f:
            return json.load(f)


# Readers that do less than rule 5 asks, or say it in another form: (what it does, the line in read_draft2.py, what stands
# there instead, the cases it gets wrong).
LESS = (
    ("compares only the values with the pinned ones", "    if not (equal and own):", "    if not equal:", "F"),
    ("compares only the stored digest with the recomputed one", "    if not (equal and own):", "    if not own:", "DH"),
    ("compares the stored digest with that of the pinned configuration", 'own = block.get("config_digest") == sha(encode(rest))',
     'own = block.get("config_digest") == sha(encode(load(config_raw)))', "DEGH"),
    ("reads the three named members only", 'if k != "config_digest"}', 'if k in ("calibrator", "fallback_action_id", "threshold")}', "G"),
    ("stops at the first comparison that fails", '    own = block.get("config_digest") == sha(encode(rest))',
     '    own = block.get("config_digest") == sha(encode(rest)) if equal else None', "DEGH"),
    ("swaps the two booleans", '{"embeddedEqualsPinned": equal, "storedDigestEqualsRecomputed": own}',
     '{"embeddedEqualsPinned": own, "storedDigestEqualsRecomputed": equal}', "DFH"),
    ("gives VERIFIED where the draft ends", 'stop("NOT_DECIDED", "DRAFT_SCOPE_ENDED")', 'stop("VERIFIED", "DRAFT_SCOPE_ENDED")', "C"),
    ("ends its record with a line feed", 'sys.stdout.write(encode(out).decode("ascii"))', 'print(encode(out).decode("ascii"))', "CDEFGH"),
    ("writes the record with spaces", 'sys.stdout.write(encode(out).decode("ascii"))', "sys.stdout.write(json.dumps(out, sort_keys=True))", "CDEFGH"),
    ("gives every record with exit 1", "    return code\n", "    return code or 1\n", "CDEFGH"),
)


def main():
    n3 = module("n3_corpus", os.path.join(HERE, "n3_corpus.py"))
    cases, batch = n3.load(NAME)
    check("the corpus loads with the cases C to H and a batch without answers",
          "".join(sorted(cases)) == "CDEFGH" and all(set(b) == {"name", "files"} and tuple(sorted(b["files"])) == n3.INPUTS for b in batch)
          and "want" not in json.dumps(batch) and "DRAFT_SCOPE_ENDED" not in json.dumps(batch))
    check("each expected record says what the packet's table says", {k: n3.word(w["record"]) for k, w in cases.items()} == MADE)
    for f, h in SAME.items():
        with open(os.path.join(WHERE, f), "rb") as fh:
            check("%s is the file of the packet" % f, hashlib.sha256(fh.read()).hexdigest() == h)
    with open(os.path.join(HERE, "expected", NAME + ".json"), "rb") as f:
        raw = f.read()
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(os.path.join(HERE, "n3_corpus.py"), d)
        os.mkdir(os.path.join(d, "expected"))
        with open(os.path.join(d, "expected", NAME + ".json"), "wb") as f:
            f.write(raw.replace(b'"byteLength', b'"bytelength', 1) if b'"byteLength' in raw else raw + b" ")
        try:
            module("n3_changed", os.path.join(d, "n3_corpus.py")).load(NAME)
            check("a changed corpus is refused", False)
        except ValueError as e:
            check("a changed corpus is refused", "does not match its pinned sha256" in str(e), e)

    right = answers([sys.executable, "-I", "read_draft2.py"], batch)
    for label, command in (("Python", [sys.executable, "-I", "read_draft2.py"]), ("JavaScript", ["node", "read_draft2.mjs"])):
        s = n3.score(NAME, cases, answers(command, batch), 6)
        check("the %s reader reproduces 6 of 6, and the cells show the booleans" % label,
              s["reproduced"] == s["of"] == 6 and {k: v["result"] for k, v in s["per_vector"].items()} == MADE, s)

    with open(os.path.join(WHERE, "read_draft2.py"), encoding="utf-8") as f:
        source = f.read()
    for what, line, instead, wrong in LESS:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "less.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(source.replace(line, instead))
            got = answers([sys.executable, "-I", path], batch)
        s = n3.score(NAME, cases, got, 6)
        missed = "".join(k for k in sorted(cases) if not s["per_vector"][k]["ok"])
        check("a reader that %s misses %s" % (what, ", ".join(wrong)),
              source.count(line) == 1 and got is not None and missed == wrong, (missed, s))

    c = right["C"]["record"]
    for what, change, problem in (
            ("no answer for a case", None, "missing"),
            ("an answer that is a text", c, "not an answer object"),
            ("an error", {"error": "x" * 500}, "error: " + "x" * 10),
            ("a member more", {"exit": 0, "record": c, "note": ""}, "not {exit, record}"),
            ("no exit", {"record": c}, "not {exit, record}"),
            ("an exit of true", {"exit": True, "record": c}, "exit is not a whole number"),
            ("an exit of 0.0", {"exit": 0.0, "record": c}, "exit is not a whole number"),
            ("an exit of 256", {"exit": 256, "record": c}, "exit is not a whole number"),
            ("a record that is an object and not its text", {"exit": 0, "record": json.loads(c)}, "record is not a text"),
            ("the right record with exit 3", {"exit": 3, "record": c}, "exit 3"),
            ("the record of another case", dict(right["D"]), "the bytes of the record"),
            ("the same record with another receiptId", {"exit": 0, "record": c.replace('"receiptId":"kvrx-f', '"receiptId":"kvrx-e')}, "the bytes of the record"),
            ("an empty record", {"exit": 0, "record": ""}, "the bytes of the record"),
            ("a record nested ten thousand times", {"exit": 0, "record": "[" * 10000}, "the bytes of the record"),
            ("a record whose outcome is a list", {"exit": 0, "record": c.replace('"NOT_DECIDED"', '["NOT_DECIDED"]')}, "the bytes of the record")):
        given = {k: v for k, v in right.items() if k != "C"}
        if change is not None:
            given["C"] = change
        s = n3.score(NAME, cases, given, 6)
        e = s["per_vector"]["C"]
        check("a miss: " + what, s["reproduced"] == 5 and not e["ok"] and e["problem"].startswith(problem), e)
    s = n3.score(NAME, cases, dict(right, I=right["C"]), 6)
    check("a case that the corpus does not hold is named", s["reproduced"] == 6 and s["extra_cases"] == ["I"])
    check("no output file, and an output that is a list, are said as that",
          n3.score(NAME, cases, None, 6)["problem"].startswith("the implementation wrote no") and n3.score(NAME, cases, [], 6)["problem"].startswith("the output file is not"))

    odd = json.loads(c)
    odd["outcome"], odd["reasonCode"] = "NOT_DECIDED/DRAFT_SCOPE_ENDED/true/true/", ""
    check("a slash in a member does not make the cell read as another record's", n3.word(json.dumps(odd)).count("/") == 3)

    one = batch[:1]
    for what, command, extra, want in (
            ("a command that is not there", ["./no-such-reader"], (), "the command could not be started"),
            ("no exit within the timeout", [sys.executable, "-c", "import time; time.sleep(9)"], ("--timeout", "1"), "no exit within the timeout"),
            ("too much output", [sys.executable, "-c", "print('x' * 70000)"], (), "over 64 KiB of output"),
            ("output that is not UTF-8", [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\xff')"], (), "the output is not UTF-8"),
            ("a reader that is killed", [sys.executable, "-c", "import os; os.kill(os.getpid(), 9)"], (), "the reader was stopped by signal 9")):
        if os.name == "nt" and what == "a reader that is killed":
            not_run("the adapter says it: " + what, "Windows has no signals: a process that is ended gives an exit code like any other")
            continue
        got = answers(command, one, extra)
        check("the adapter says it: " + what, got is not None and got["C"].get("error", "").startswith(want), got)
    got = answers([sys.executable, "-c", "import sys,time\nwhile True: sys.stderr.write('x' * 1000000)"], one, ("--timeout", "60"))
    check("a flood on standard error is stopped, and said", got == {"C": {"error": "over 16 MiB on standard error"}}, got)
    got = answers([sys.executable, "-c", "import sys; sys.stderr.write('x' * 1000000); print('r')"], one)
    check("a megabyte on standard error is no error", got == {"C": {"exit": 0, "record": "r" + os.linesep}}, got)
    got = answers([sys.executable, "-c", "import os,sys; os.write(2, b'x' * 18000000) if os.name != 'nt' else sys.stderr.write('x' * 18000000); print('r')"], one)
    check("a flood in the last moments is said too, every time", got == {"C": {"error": "over 16 MiB on standard error"}}, got)
    if hasattr(os, "killpg") and os.getuid() != 0:
        with tempfile.TemporaryDirectory() as d:
            was = os.environ.get("TMPDIR")
            os.environ["TMPDIR"] = d
            got = answers([sys.executable, "-c", "import os,sys\nd = os.path.dirname(sys.argv[1])\nos.mkdir(d + '/x')\nos.mkdir(d + '/x/y')\nos.chmod(d + '/x', 0)\nos.chmod(d, 0o500)\nprint('r')"], one)
            os.environ.pop("TMPDIR") if was is None else os.environ.update(TMPDIR=was)
            check("a directory that the reader closed is deleted all the same", got == {"C": {"exit": 0, "record": "r\n"}} and not [n for n in os.listdir(d) if n.startswith("tsunagi-record-")], got)
    if hasattr(os, "killpg"):
        two = [dict(one[0], name=n) for n in ("C", "D")]
        child = ("import os,sys,time\nd = os.path.dirname(sys.argv[1])\nif os.fork() == 0:\n    t = time.time()\n    i = 0\n    while time.time() - t < 20:\n"
                 "        i += 1\n        try: open(os.path.join(d, 'f%d' % i), 'w').close()\n        except OSError: os._exit(0)\n    os._exit(0)\nprint('r')")
        began = time.monotonic()
        got = answers([sys.executable, "-c", child], two)
        check("a reader that leaves a child behind, with its output open and writing files, gets its answer, and so does the next case",
              got == {n: {"exit": 0, "record": "r\n"} for n in ("C", "D")} and time.monotonic() - began < 15, got)
    got = answers([sys.executable, "-c", "import sys; print([p.replace('\\\\', '/').split('/')[-1] for p in sys.argv[1:]]); sys.exit(3)"], one)
    check("the adapter hands over the five paths in their order and gives back the exit as it is",
          got == {"C": {"exit": 3, "record": str(list(n3.INPUTS)) + os.linesep}}, got)
    got = answers([sys.executable, "-c", ""], [{"name": "C", "files": {"../claim.json": "{}"}}])
    check("the adapter refuses a file name with a path in it", got["C"].get("error", "").startswith("a case file name with a path"), got)

    sys.path.insert(0, HERE)
    rb = module("run_board", os.path.join(HERE, "run_board.py"))
    check("run_board scores the corpus itself", "batch_n3_referee" in rb.BOARD_SCORED and NAME in rb.N3.CORPORA)
    with open(os.path.join(HERE, "implementations.json"), encoding="utf-8") as f:
        spec = json.load(f)
    rows = [(i, r) for i in spec["implementations"] for r in i["runs"] if r["corpus"] == NAME]
    check("the registry holds a row for each of the two readers, both marked as this project's",
          [i["id"] for i, _ in rows][:2] == ["hs-n3-rule5-draft2-python", "hs-n3-rule5-draft2-js"] and all(i["ours"] for i, _ in rows[:2])
          and all(r["parse"] == "batch_n3_referee" and r["total"] == 6 for _, r in rows))
    v1 = [r["corpus"] for i in spec["implementations"] if i["id"].startswith("pipavlo82-receiptos-v1-") for r in i["runs"]]
    check("the two rows of the v1 cases are still there", v1 == ["nosai-kvrm-receiptos-v1-1691f0d0"] * 2)
    print("%d checks, %d failed%s" % (COUNT[0], len(FAILS), ", %d not run on Windows" % len(NOT_RUN) if NOT_RUN else ""))
    return 1 if FAILS else 77 if NOT_RUN else 0


def tool(what, path):
    n3 = module("n3_corpus", os.path.join(HERE, "n3_corpus.py"))
    cases, batch = n3.load(NAME)
    if what == "--batch":
        with open(path, "w", encoding="utf-8") as f:
            json.dump(batch, f, indent=1)
        return 0
    with open(path, encoding="utf-8") as f:
        s = n3.score(NAME, cases, json.load(f), len(cases))
    for k, e in s["per_vector"].items():
        print("%s  %s  %s%s" % ("ok  " if e["ok"] else "MISS", k, e["result"], "" if e["ok"] else "  (%s; expected %s)" % (e.get("problem"), e["want"])))
    print("%d of %d" % (s["reproduced"], s["of"]))
    return 0 if s["reproduced"] == s["of"] and not s.get("extra_cases") else 1


if __name__ == "__main__":
    sys.exit(tool(*sys.argv[1:]) if len(sys.argv) == 3 and sys.argv[1] in ("--batch", "--score") else main())
