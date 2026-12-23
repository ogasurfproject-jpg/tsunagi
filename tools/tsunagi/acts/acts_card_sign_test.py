#!/usr/bin/env python3
"""Offline tests of acts_card_sign.py: how it judges made-up runner reports, how it makes a mutant agent, and that the
two files it runs are the pinned bytes. Nothing is fetched or run."""
import asyncio
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts_card_sign as A  # noqa: E402

FAILS = []
N = [0]


def ok(cond, what):
    N[0] += 1
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


DECLARE = "SUT does not declare behavior(s) tck-card-verify; the test cannot be satisfied without them"


def report(binding, results, version="1.0", messages=None):
    tests = []
    for tid, r in zip(A.TESTS, results):
        t = {"id": tid, "name": tid, "level": "may", "result": r, "duration_ms": 1}
        if r != "pass":
            t["failure"] = {"message": (messages or {}).get(tid, "assertion failed")}
        tests.append(t)
    return {"acts_version": "1.0", "spec_version": version, "transport": binding,
            "sdk": {"name": "a2a-python", "version": "unknown", "language": "python"},
            "summary": {}, "suites": [{"id": "card-signing", "name": "x", "tests": tests}]}


def write_run(root, name, results, version="1.0", code=0, bindings=None, messages=None, console="", extra=None):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "exit_code"), "w") as f:
        f.write("%d\n" % code)
    with open(os.path.join(d, "console.txt"), "w") as f:
        f.write(console)
    for b in (A.BINDINGS if bindings is None else bindings):
        rep = report(b, results, version, messages)
        if extra:
            extra(rep)
        with open(os.path.join(d, "acts-report-a2a-python-%s-20261224T000000Z.json" % b), "w") as f:
            json.dump(rep, f)


def good_world(root, side="pass"):
    write_run(root, "patched-1.0", ["pass"] * 5)
    write_run(root, "always-true-1.0", ["pass"] * 4 + ["fail"])
    write_run(root, "always-false-1.0", ["fail"] * 4 + ["pass"])
    write_run(root, "bare-1.0", ["fail"] * 5, code=0, messages={t: DECLARE for t in A.TESTS})
    if side == "pass":
        write_run(root, "patched-1.1", ["pass"] * 5, version="1.1")
    elif side == "not run":
        write_run(root, "patched-1.1", [], version="1.1", code=2, bindings=[],
                  console="INFO x\nerror (jsonrpc): the agent card has no interface for A2A 1.1\n")


def run_judge(mk):
    root = tempfile.mkdtemp()
    try:
        mk(root)
        return A.judge(root)
    finally:
        shutil.rmtree(root)


# 1. the world the proposal expects
code, lines, res = run_judge(lambda r: good_world(r))
ok(code == 0 and res["verdict"] == "shown", "all four agents as expected, 1.1 passing: shown, exit 0")
ok(any("| patched | 1.0 | grpc | pass | pass | pass | pass | pass |" == l for l in lines), "the table has a row per agent and binding")
ok(any("patched-1.1" in l and "**passed**" in l for l in lines), "the 1.1 run is reported as passed")

# 2. 1.1 does not run: still shown, with the reason
code, lines, res = run_judge(lambda r: good_world(r, side="not run"))
ok(code == 0, "1.1 not run does not decide the exit code")
ok(any("**not run**" in l and "no interface for A2A 1.1" in l for l in lines), "the reason 1.1 did not run is printed")

# 3. 1.1 missing altogether
code, lines, res = run_judge(lambda r: good_world(r, side="absent"))
ok(code == 0 and any("**not run**" in l for l in lines), "no 1.1 directory at all: not run, exit 0")


def broken(change):
    def mk(root):
        good_world(root)
        change(root)
    return run_judge(mk)


# 4. each way the evidence can be wrong makes the exit code 1
cases = [
    ("the SDK's verifier refuses 003", lambda r: write_run(r, "patched-1.0", ["pass", "pass", "fail", "pass", "pass"])),
    ("an always-true agent passes 005 (the test does not catch a verifier that accepts everything)",
     lambda r: write_run(r, "always-true-1.0", ["pass"] * 5)),
    ("an always-false agent passes 001 (the test does not catch a verifier that refuses everything)",
     lambda r: write_run(r, "always-false-1.0", ["pass"] + ["fail"] * 3 + ["pass"])),
    ("the bare agent fails for another reason than the undeclared behavior",
     lambda r: write_run(r, "bare-1.0", ["fail"] * 5, messages={t: "timeout" for t in A.TESTS})),
    ("the bare agent is skipped, not failed",
     lambda r: write_run(r, "bare-1.0", ["skip"] * 5, messages={t: DECLARE for t in A.TESTS})),
    ("a binding has no report", lambda r: os.remove(sorted(
        os.path.join(r, "patched-1.0", n) for n in os.listdir(os.path.join(r, "patched-1.0")) if "-grpc-" in n)[0])),
    ("the runner exited 2 (it did not run)", lambda r: write_run(r, "always-true-1.0", ["pass"] * 4 + ["fail"], code=2)),
    ("a report at A2A 1.1 where 1.0 was asked", lambda r: write_run(r, "patched-1.0", ["pass"] * 5, version="1.1")),
    ("a test is missing from a report", lambda r: write_run(r, "patched-1.0", ["pass"] * 4)),
    ("a test appears twice", lambda r: write_run(r, "patched-1.0", ["pass"] * 5,
                                                   extra=lambda rep: rep["suites"][0]["tests"].append(dict(rep["suites"][0]["tests"][0])))),
    ("a test that is not one of the five", lambda r: write_run(r, "patched-1.0", ["pass"] * 5,
                                                              extra=lambda rep: rep["suites"][0]["tests"].append({"id": "CORE-SEND-001", "result": "pass"}))),
    ("a run directory is missing", lambda r: shutil.rmtree(os.path.join(r, "always-false-1.0"))),
    ("a report is not JSON", lambda r: open(os.path.join(r, "patched-1.0", "acts-report-a2a-python-rest-x.json"), "w").write("{")),
]
for what, change in cases:
    code, lines, res = broken(change)
    ok(code == 1 and res["verdict"] == "not shown", "not shown when " + what)

# 5. the mutant
tmp = tempfile.mkdtemp()
try:
    src = os.path.join(tmp, "acts_card_verify.py")
    with open(src, "w") as f:
        f.write("BEHAVIOR = 'tck-card-verify'\n\nasync def verify(card, keys):\n    return {'verified': 'real'}\n")
    A.mutate(src, "true")
    spec = importlib.util.spec_from_file_location("m_true", src)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ok(asyncio.run(m.verify({}, [])) == {"verified": True}, "the always-true mutant answers verified true")
    try:
        A.mutate(src, "false")
        ok(False, "a mutant is not mutated twice")
    except ValueError:
        ok(True, "a mutant is not mutated twice")
    src2 = os.path.join(tmp, "v2.py")
    with open(src2, "w") as f:
        f.write("BEHAVIOR = 'tck-card-verify'\n\nasync def verify(card, keys):\n    return {'verified': 'real'}\n")
    A.mutate(src2, "false")
    spec = importlib.util.spec_from_file_location("m_false", src2)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ok(asyncio.run(m.verify({}, [])) == {"verified": False}, "the always-false mutant answers verified false")
    other = os.path.join(tmp, "other.py")
    with open(other, "w") as f:
        f.write("x = 1\n")
    for bad, verdict in ((other, "true"), (src2 + ".none", "true"), (src, "maybe")):
        try:
            A.mutate(bad, verdict)
            ok(False, "mutate refuses %s %s" % (os.path.basename(bad), verdict))
        except (ValueError, OSError):
            ok(True, "mutate refuses %s %s" % (os.path.basename(bad), verdict))
finally:
    shutil.rmtree(tmp)

# 6. the two files are the pinned bytes, and the patch adds the behavior the tests require
for name, want in A.PINNED.items():
    ok(A.sha256(os.path.join(HERE, name)) == want, "%s is the pinned bytes" % name)
patch = open(os.path.join(HERE, "a2a-python-agent.patch"), encoding="utf-8").read()
suite = open(os.path.join(HERE, "card-signing.acts.yaml"), encoding="utf-8").read()
ok("+  - prefix: \"tck-card-verify\"" in patch, "the patch declares tck-card-verify in acts/sut-behaviors.yaml")
ok(suite.count('requires_behaviors: ["tck-card-verify"]') == 5, "all five tests require tck-card-verify")
ok([l.split("id: ")[1] for l in suite.splitlines() if l.strip().startswith("- id: CLIENT-SIGN-")] == A.TESTS,
   "the suite holds exactly CLIENT-SIGN-001 to 005, in order")
ok(suite.count("level: may") == 5, "all five tests are `may`")

# 7. the workflow runs what this script judges
wf = open(os.path.join(HERE, "..", "..", "..", ".github", "workflows", "tsunagi-acts-card-signing.yml"), encoding="utf-8").read()
ok(A.ITK_SHA in wf and A.PYTHON_SHA in wf, "the workflow fetches the two pinned commits")
for name in ["patched 1.0", "patched 1.1", "always-true 1.0", "always-false 1.0", "bare 1.0"]:
    ok(("run_one " + name) in wf, "the workflow runs " + name)
ok("persist-credentials: false" in wf and "contents: read" in wf and "secrets." not in wf,
   "read-only token, no persisted credentials, no secrets")
ok("proposal" in wf.split("\n", 1)[0].lower() or "proposal" in wf[:400].lower(), "the workflow says it is a proposal")

print("%d checks, %d failed" % (N[0], len(FAILS)))
sys.exit(1 if FAILS else 0)
