#!/usr/bin/env python3
"""Offline tests of acts_card_sign.py: how it judges made-up runner reports, how it makes a mutant agent of each SDK, and
that the suite and the three patches are the pinned bytes. Nothing is fetched or run."""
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
    write_run(root, "patched-1.0", ["pass"] * 6)
    write_run(root, "always-true-1.0", ["pass"] * 4 + ["fail"] * 2)
    write_run(root, "always-false-1.0", ["fail"] * 4 + ["pass", "fail"])
    write_run(root, "no-key-1.0", ["pass"] * 5 + ["fail"])
    write_run(root, "bare-1.0", ["fail"] * 6, code=0, messages={t: DECLARE for t in A.TESTS})
    if side == "pass":
        write_run(root, "patched-1.1", ["pass"] * 6, version="1.1")
    elif side == "not run":
        write_run(root, "patched-1.1", [], version="1.1", code=2, bindings=[],
                  console="INFO x\nerror (jsonrpc): the agent card has no interface for A2A 1.1\n")


def run_judge(mk, sdk="python"):
    root = tempfile.mkdtemp()
    try:
        mk(root)
        return A.judge(sdk, root)
    finally:
        shutil.rmtree(root)


# 1. the world the proposal expects
code, lines, res = run_judge(lambda r: good_world(r))
ok(code == 0 and res["verdict"] == "shown", "all five agents as expected, 1.1 passing: shown, exit 0")
ok(any("| patched | 1.0 | grpc | pass | pass | pass | pass | pass | pass |" == l for l in lines), "the table has a row per agent and binding")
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


# the other two SDKs are judged by the same rules, under their own names and commits
for sdk in ("js", "go"):
    code, lines, res = run_judge(lambda r: good_world(r), sdk)
    ok(code == 0 and res["sdk"] == A.SDKS[sdk]["repo"] and res["sdk_commit"] == A.SDKS[sdk]["sha"]
       and A.SDKS[sdk]["name"] in lines[0] and list(res["files"]) == [A.SUITE, A.SDKS[sdk]["patch"]],
       "%s: shown, and the result names its repository, commit and patch" % sdk)
    code, lines, res = run_judge(lambda r: (good_world(r), write_run(r, "patched-1.0", ["pass", "fail"] + ["pass"] * 4)), sdk)
    ok(code == 1, "%s: not shown when its verifier refuses 002" % sdk)

# 4. each way the evidence can be wrong makes the exit code 1
cases = [
    ("the SDK's verifier refuses 003", lambda r: write_run(r, "patched-1.0", ["pass", "pass", "fail"] + ["pass"] * 3)),
    ("an always-true agent passes 005 (the test does not catch a verifier that accepts everything)",
     lambda r: write_run(r, "always-true-1.0", ["pass"] * 5 + ["fail"])),
    ("an always-false agent passes 001 (the test does not catch a verifier that refuses everything)",
     lambda r: write_run(r, "always-false-1.0", ["pass"] + ["fail"] * 3 + ["pass", "fail"])),
    ("the SDK's agent answers a missing key as a refusal", lambda r: write_run(r, "patched-1.0", ["pass"] * 5 + ["fail"])),
    ("a no-key agent passes 006 (the test does not catch an agent that takes a missing key for a refusal)",
     lambda r: write_run(r, "no-key-1.0", ["pass"] * 6)),
    ("the no-key agent fails more than 006", lambda r: write_run(r, "no-key-1.0", ["pass"] * 4 + ["fail"] * 2)),
    ("the no-key run is missing", lambda r: shutil.rmtree(os.path.join(r, "no-key-1.0"))),
    ("the bare agent fails for another reason than the undeclared behavior",
     lambda r: write_run(r, "bare-1.0", ["fail"] * 6, messages={t: "timeout" for t in A.TESTS})),
    ("the bare agent is skipped, not failed",
     lambda r: write_run(r, "bare-1.0", ["skip"] * 6, messages={t: DECLARE for t in A.TESTS})),
    ("a binding has no report", lambda r: os.remove(sorted(
        os.path.join(r, "patched-1.0", n) for n in os.listdir(os.path.join(r, "patched-1.0")) if "-grpc-" in n)[0])),
    ("the runner exited 2 (it did not run)", lambda r: write_run(r, "always-true-1.0", ["pass"] * 4 + ["fail"] * 2, code=2)),
    ("a report at A2A 1.1 where 1.0 was asked", lambda r: write_run(r, "patched-1.0", ["pass"] * 6, version="1.1")),
    ("a test is missing from a report", lambda r: write_run(r, "patched-1.0", ["pass"] * 5)),
    ("a test appears twice", lambda r: write_run(r, "patched-1.0", ["pass"] * 6,
                                                   extra=lambda rep: rep["suites"][0]["tests"].append(dict(rep["suites"][0]["tests"][0])))),
    ("a test that is not one of the six", lambda r: write_run(r, "patched-1.0", ["pass"] * 6,
                                                              extra=lambda rep: rep["suites"][0]["tests"].append({"id": "CORE-SEND-001", "result": "pass"}))),
    ("a run directory is missing", lambda r: shutil.rmtree(os.path.join(r, "always-false-1.0"))),
    ("a report is not JSON", lambda r: open(os.path.join(r, "patched-1.0", "acts-report-a2a-python-rest-x.json"), "w").write("{")),
]
for what, change in cases:
    code, lines, res = broken(change)
    ok(code == 1 and res["verdict"] == "not shown", "not shown when " + what)

# 5. the mutants. The agent files come out of the patches, so what is mutated here is what the workflow mutates.
def added_file(sdk):
    """The text of the file the SDK's patch adds."""
    want, out, on = "+++ b/" + A.SDKS[sdk]["file"], [], False
    for line in open(os.path.join(HERE, A.SDKS[sdk]["patch"]), encoding="utf-8").read().split("\n"):
        if line.startswith("diff --git "):
            on = False
        elif line == want:
            on = True
        elif on and line.startswith("+"):
            out.append(line[1:])
    return "\n".join(out) + "\n"


def agent_dir(root, name, sdk, text):
    path = os.path.join(root, name, *A.SDKS[sdk]["file"].split("/"))
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return os.path.join(root, name), path


tmp = tempfile.mkdtemp()
try:
    small = "BEHAVIOR = 'tck-card-verify'\n\nasync def verify(card, keys):\n    return {'verified': 'real'}\n"
    for verdict, want in (("true", True), ("false", False)):
        d, src = agent_dir(tmp, "py-" + verdict, "python", small)
        A.mutate("python", d, verdict)
        spec = importlib.util.spec_from_file_location("m_" + verdict, src)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        ok(asyncio.run(m.verify({}, [])) == {"verified": want}, "python: the always-%s mutant answers verified %s" % (verdict, verdict))
    for sdk in sorted(A.SDKS):
        real = added_file(sdk)
        ok(A.BEHAVIOR in real, "%s: the patch adds %s, which names %s" % (sdk, A.SDKS[sdk]["file"], A.BEHAVIOR))
        for verdict in ("true", "false"):
            d, src = agent_dir(tmp, sdk + "-real-" + verdict, sdk, real)
            ok(A.mutate(sdk, d, verdict) == src, "%s: the file of the patch can be made always-%s" % (sdk, verdict))
            got = open(src, encoding="utf-8").read()
            ok(got != real and len(got.split("\n")) > len(real.split("\n")), "%s: only lines were added (%s)" % (sdk, verdict))
            if A.SDKS[sdk]["entry"]:
                after = got.split(A.SDKS[sdk]["entry"], 1)[1].split("\n", 1)[0]
                ok("return" in after and verdict in after, "%s: the fixed answer %s is the first line of the function" % (sdk, verdict))
            try:
                A.mutate(sdk, d, "false")
                ok(False, "%s: a mutant is not mutated twice" % sdk)
            except ValueError:
                ok(True, "%s: a mutant is not mutated twice" % sdk)
        d, src = agent_dir(tmp, sdk + "-real-no-key", sdk, real)
        A.mutate(sdk, d, "no-key")
        got = open(src, encoding="utf-8").read()
        changed = [(a, b) for a, b in zip(real.split("\n"), got.split("\n")) if a != b]
        ok(len(got.split("\n")) == len(real.split("\n")) and changed == [tuple(x[:-1] for x in A.SDKS[sdk]["no_key"])],
           "%s: the no-key mutant differs from the patch's file in one line" % sdk)
        d, src = agent_dir(tmp, sdk + "-other", sdk, "x = 1\n")
        for what, args in (("another file", (sdk, d, "true")), ("a missing file", (sdk, d + ".none", "true")),
                           ("a verdict that is neither", (sdk, d, "maybe"))):
            try:
                A.mutate(*args)
                ok(False, "%s: mutate refuses %s" % (sdk, what))
            except (ValueError, OSError):
                ok(True, "%s: mutate refuses %s" % (sdk, what))
finally:
    shutil.rmtree(tmp)

# 6. the files are the pinned bytes, and each patch adds the behavior the tests require
for name, want in A.PINNED.items():
    ok(A.sha256(os.path.join(HERE, name)) == want, "%s is the pinned bytes" % name)
suite = open(os.path.join(HERE, "card-signing.acts.yaml"), encoding="utf-8").read()
for sdk in sorted(A.SDKS):
    patch = open(os.path.join(HERE, A.SDKS[sdk]["patch"]), encoding="utf-8").read()
    ok("+  - prefix: \"tck-card-verify\"" in patch, "%s: the patch declares tck-card-verify in acts/sut-behaviors.yaml" % sdk)
ok(sorted(A.PINNED) == sorted([A.SUITE] + [v["patch"] for v in A.SDKS.values()]), "the pinned files are the suite and one patch per SDK")
ok(suite.count('requires_behaviors: ["tck-card-verify"]') == 6, "all six tests require tck-card-verify")
ok([l.split("id: ")[1] for l in suite.splitlines() if l.strip().startswith("- id: CLIENT-SIGN-")] == A.TESTS,
   "the suite holds exactly CLIENT-SIGN-001 to 006, in order")
ok(suite.count("level: may") == 6, "all six tests are `may`")
last = suite.split("- id: CLIENT-SIGN-006", 1)[1]
ok("state: TASK_STATE_FAILED" in last and "verified:" not in last.split("steps:", 1)[1] and suite.count("TASK_STATE_FAILED") == 1,
   "006, and only 006, expects the task to fail")
kids = [l.split('"')[1] for l in last.splitlines() if l.strip().startswith("kid: ")]
ok(kids == ["not-the-key-of-this-card"] and suite.count(kids[0]) == 1, "006 sends one key, under a kid no other test uses")

# 7. the workflow runs what this script judges
wf = open(os.path.join(HERE, "..", "..", "..", ".github", "workflows", "tsunagi-acts-card-signing.yml"), encoding="utf-8").read()
ok(A.ITK_SHA in wf, "the workflow fetches the pinned runner")
for sdk, v in sorted(A.SDKS.items()):
    ok("- sdk: %s\n            repository: %s\n            ref: %s\n" % (sdk, v["repo"], v["sha"]) in wf,
       "the workflow has a job for %s at the pinned commit" % sdk)
ok(wf.count("          - sdk: ") == len(A.SDKS), "and no other SDK")
for name in ["patched 1.0", "patched 1.1", "always-true 1.0", "always-false 1.0", "no-key 1.0", "bare 1.0"]:
    ok(("run_one " + name) in wf, "the workflow runs " + name)
ok("persist-credentials: false" in wf and "contents: read" in wf and "secrets." not in wf,
   "read-only token, no persisted credentials, no secrets")
ok("proposal" in wf.split("\n", 1)[0].lower() or "proposal" in wf[:400].lower(), "the workflow says it is a proposal")

print("%d checks, %d failed" % (N[0], len(FAILS)))
sys.exit(1 if FAILS else 0)
