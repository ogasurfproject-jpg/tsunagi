#!/usr/bin/env python3
"""For .github/workflows/tsunagi-acts-card-signing.yml, a proposal: run a client-side Agent Card signature test
(card-signing.acts.yaml, seven tests) with the official ACTS runner (a2aproject/a2a-itk) against the ITK agents of four
official SDKs (a2aproject/a2a-python, a2a-js, a2a-go, a2a-dotnet), one SDK at a time, and show in the same run that the
seven tests tell a working verifier from a broken one. SDK below is python, js, go or dotnet.

    acts_card_sign.py pins SDK ITK_DIR SDK_DIR         the two checkouts are at the pinned commits, the suite and the
                                                       SDK's patch are the pinned bytes; prints them
    acts_card_sign.py mutate SDK AGENT_DIR KIND        make a broken agent out of a patched one: true or false answers one
                                                       fixed verdict, no-key takes a missing key for a refusal,
                                                       no-alg an algorithm the SDK does not have for one
    acts_card_sign.py judge SDK RUNS_DIR [--json OUT] [--itk-dir ITK_DIR]
                                                       read the runner's reports, print the table, exit 0 only when
                                                       every expectation below held

RUNS_DIR holds one directory per run, named <agent>-<A2A version> (patched-1.0, always-true-1.0, ...), each with the
runner's report files (acts-report-*.json, one per binding), console.txt and exit_code. The expectations, all at A2A
1.0 and on each of the three bindings (jsonrpc, grpc, rest):

    patched       the SDK's own resolver and verifier       CLIENT-SIGN-001 to 007 pass
    always-true   tck-card-verify always says verified      001 to 004 pass, 005 to 007 fail
    always-false  tck-card-verify always says not verified  005 passes, the other six fail
    no-key        a missing key is answered as a refusal    006 fails, the other six pass
    no-alg        an unknown algorithm, answered likewise   001 to 006 pass, 007 fails
    bare          the SDK as it is, no tck-card-verify      all seven fail because the behavior is not declared

A run at A2A 1.1 (patched-1.1) is reported beside them and does not decide the exit code: whether the agent serves
1.1 is the agent's question, not the tests'. The runner's own exit code says nothing here (all seven tests are `may`,
and the runner's verdict counts `must` only), so this script reads every test result itself. Nothing is sent anywhere.
"""
import glob
import hashlib
import json
import os
import subprocess
import sys

ITK_SHA = "04aed595bbcf5eeb445507e2363a4724948b7b5f"
HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = "card-signing.acts.yaml"
PINNED = {
    SUITE: "d7feabe498bc6a3d9cbfdfa1cf941e6c83ba99c58eabdbd4e87e73774929e77e",
    "a2a-python-agent.patch": "c19b40d0234c18310b2033f643b306f817a78dea033bc6aa475e50900272a5b6",
    "a2a-js-agent.patch": "6d5df715db13521b6efc6cf62ad18e25d726ed0f3781c563ba0b742f90fb5090",
    "a2a-go-agent.patch": "d4b2d6b36580f4db0d87fd4f4aecffb215d1c7e7ba9410ada64f88c98f7ddd2f",
    "a2a-dotnet-agent.patch": "d238ad5b39473c3ab922382654cfa4857bfe97bee240d8a7172c8a9d256f5067",
}
# For each SDK: its repository and pinned commit, the patch, the file the patch adds, and how a mutant answers. "entry" is
# the first line of the function that gives the verdict; the fixed answer is put right after it. Python has no entry: a
# second definition of verify() at the end of the module replaces the first. "no_key" is the line that keeps a missing key
# apart from a refusal, "no_alg" the line that does the same for an algorithm the SDK does not have, each with what an agent
# without that care would have in its place. a2a-dotnet builds with warnings as errors, and code that can never run is a
# warning there, so its mutants hang on a condition the compiler does not see through: the card is always an object and
# the keys are always an array by then (ReadRequest in the patch lets nothing else by).
SDKS = {
    "python": {"repo": "a2aproject/a2a-python", "name": "the official Python SDK",
               "sha": "b0a9bde5d50840d72147b729830fc09628fb84a7", "patch": "a2a-python-agent.patch",
               "file": "itk/acts_card_verify.py", "entry": None,
               "no_key": ("            if missing:\n",
                          "            if False:  # tsunagi-acts-card-signing: a mutant agent, no key is a refusal\n"),
               "no_alg": ("            if unsupported:\n",
                          "            if False:  # tsunagi-acts-card-signing: a mutant agent, an unknown algorithm is a refusal\n")},
    "js": {"repo": "a2aproject/a2a-js", "name": "the official JavaScript SDK",
           "sha": "e324a1c57ebedc0eda1d66871883cb9959ed1dc4", "patch": "a2a-js-agent.patch",
           "file": "itk/acts_card_verify.ts",
           "entry": "export async function verify(card: unknown, keys: JWK[]): Promise<CardVerdict> {\n",
           "answer": "  return { verified: %s }; // tsunagi-acts-card-signing: a mutant agent, one fixed verdict\n",
           "no_key": ("    if (missing !== undefined) throw new Error(`no key '${missing}' in the test`, { cause: err });\n",
                      "    // tsunagi-acts-card-signing: a mutant agent, no key is a refusal\n"),
           "no_alg": ("    if (alg !== undefined) throw new Error(`no algorithm '${alg}'`, { cause: err });\n",
                      "    // tsunagi-acts-card-signing: a mutant agent, an unknown algorithm is a refusal\n")},
    "go": {"repo": "a2aproject/a2a-go", "name": "the official Go SDK",
           "sha": "1f826801fc882c45a65dc83cc4f0e1253dfb8206", "patch": "a2a-go-agent.patch",
           "file": "itk/acts_card_verify.go",
           "entry": "func actsVerifyCard(ctx context.Context, card, jwks []byte) (map[string]any, error) {\n",
           "answer": "\treturn map[string]any{\"verified\": %s}, nil // tsunagi-acts-card-signing: a mutant agent, one fixed verdict\n",
           "no_key": ("\tcase keys.missing != nil && err != nil:\n",
                      "\tcase false: // tsunagi-acts-card-signing: a mutant agent, no key is a refusal\n"),
           "no_alg": ("\tcase err != nil && strings.Contains(err.Error(), actsUnsupportedAlg):\n",
                      "\tcase false && strings.Contains(err.Error(), actsUnsupportedAlg): // tsunagi-acts-card-signing: a mutant agent, an unknown algorithm is a refusal\n")},
    "dotnet": {"repo": "a2aproject/a2a-dotnet", "name": "the official .NET SDK",
               "sha": "de125120119e4a2ef70a6df0f58d5f87d00e2968", "patch": "a2a-dotnet-agent.patch",
               "file": "itk/ActsCardVerify.cs",
               "entry": "    private static async Task<bool> VerifyAsync(\n"
                        "        JsonElement card, JsonElement keys, CancellationToken cancellationToken)\n    {\n",
               "answer": "        if (keys.ValueKind == JsonValueKind.Array) return %s; // tsunagi-acts-card-signing: a mutant agent, one fixed verdict\n",
               "no_key": ("        if (missingKey is not null)\n",
                          "        if (missingKey is not null && card.ValueKind != JsonValueKind.Object) // tsunagi-acts-card-signing: a mutant agent, no key is a refusal\n"),
               "no_alg": ("        if (UnsupportedAlgorithm(card) is { } algorithm)\n",
                          "        if (UnsupportedAlgorithm(card) is { } algorithm && card.ValueKind != JsonValueKind.Object) // tsunagi-acts-card-signing: a mutant agent, an unknown algorithm is a refusal\n")},
}
TESTS = ["CLIENT-SIGN-%03d" % i for i in range(1, 8)]
BINDINGS = ["jsonrpc", "grpc", "rest"]
BEHAVIOR = "tck-card-verify"
NOT_DECLARED = "does not declare behavior"
EXPECT = {
    "patched": ("the SDK's own resolver and verifier", ["pass"] * 7),
    "always-true": ("tck-card-verify always says verified", ["pass"] * 4 + ["fail"] * 3),
    "always-false": ("tck-card-verify always says not verified", ["fail"] * 4 + ["pass", "fail", "fail"]),
    "no-key": ("tck-card-verify answers a missing key as a refusal", ["pass"] * 5 + ["fail", "pass"]),
    "no-alg": ("tck-card-verify answers an algorithm the SDK does not have as a refusal", ["pass"] * 6 + ["fail"]),
    "bare": ("the SDK as it is, with no tck-card-verify", ["fail"] * 7),
}
DECIDING_VERSION = "1.0"
SIDE_RUNS = ["patched-1.1"]
MUTANT = '''

# tsunagi-acts-card-signing: a mutant agent, to show the tests tell a working verifier from a broken one.
# This definition replaces verify() above; acts_behaviors looks it up when each step arrives.
async def verify(card, keys):  # noqa: ARG001
    return {'verified': %s}
'''


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def head(repo_dir):
    return subprocess.run(["git", "-C", repo_dir, "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True, encoding="utf-8").stdout.strip()


def pins(sdk, itk_dir, sdk_dir):
    """[(what, ok, said)] for the two commits, the suite and the SDK's patch."""
    out, s = [], SDKS[sdk]
    for what, d, want in (("a2a-itk", itk_dir, ITK_SHA), (s["repo"].split("/")[1], sdk_dir, s["sha"])):
        try:
            got = head(d)
        except (OSError, subprocess.CalledProcessError) as exc:
            got = "unreadable (%s)" % exc
        out.append((what, got == want, "%s at %s" % (what, got)))
    for name in (SUITE, s["patch"]):
        want = PINNED[name]
        got = sha256(os.path.join(HERE, name))
        out.append((name, got == want, "%s sha256 %s" % (name, got)))
    return out


def mutate(sdk, agent_dir, kind):
    """Break the patched agent in agent_dir: `true` and `false` answer one fixed verdict, `no-key` takes a missing key for a
    refusal, `no-alg` an algorithm the SDK does not have. Returns the file changed."""
    if kind not in ("true", "false", "no-key", "no-alg"):
        raise ValueError("a mutant is true, false, no-key or no-alg, not %r" % kind)
    s = SDKS[sdk]
    path = os.path.join(agent_dir, *s["file"].split("/"))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if "tsunagi-acts-card-signing: a mutant" in text:
        raise ValueError("%s is a mutant already" % path)
    care = {"no-key": s["no_key"], "no-alg": s["no_alg"]}.get(kind)
    entry = care[0] if care else s["entry"] or "async def verify("
    if BEHAVIOR not in text or text.count(entry) != 1:
        raise ValueError("%s is not the patched agent's tck-card-verify module" % path)
    if care:
        text = text.replace(entry, care[1])
    elif s["entry"] is None:
        text += MUTANT % ("True" if kind == "true" else "False")
    else:
        text = text.replace(entry, entry + s["answer"] % kind)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def read_run(run_dir):
    """{"exit_code", "bindings": {binding: {test: {"result", "message"}}}, "problems": [...], "tail": [...]}."""
    run = {"exit_code": None, "bindings": {}, "problems": [], "tail": []}
    try:
        with open(os.path.join(run_dir, "exit_code"), encoding="utf-8") as f:
            run["exit_code"] = int(f.read().strip())
    except (OSError, ValueError):
        run["problems"].append("no exit code")
    try:
        with open(os.path.join(run_dir, "console.txt"), encoding="utf-8", errors="replace") as f:
            run["tail"] = [line.rstrip() for line in f.read().splitlines() if line.strip()][-8:]
    except OSError:
        pass
    for p in sorted(glob.glob(os.path.join(run_dir, "acts-report-*.json"))):
        try:
            with open(p, encoding="utf-8") as f:
                rep = json.load(f)
            binding = rep["transport"]
            tests = [t for s in rep["suites"] for t in s["tests"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            run["problems"].append("%s unreadable (%s)" % (os.path.basename(p), exc))
            continue
        if binding in run["bindings"]:
            run["problems"].append("two reports for %s" % binding)
            continue
        got = {}
        for t in tests:
            tid = t.get("id")
            if tid in got:
                run["problems"].append("%s twice on %s" % (tid, binding))
            msg = ((t.get("failure") or {}).get("message") or t.get("skip_reason") or "")
            got[tid] = {"result": t.get("result"), "message": str(msg)[:300]}
        run["bindings"][binding] = got
        run.setdefault("spec_version", {})[binding] = rep.get("spec_version")
    return run


def check(label, version, run):
    """(held, [what did not]) for one deciding run."""
    why, want = EXPECT[label]
    bad = list(run["problems"])
    if run["exit_code"] not in (0, 1):
        bad.append("the runner exited %s (0 or 1 means it ran; the verdict is read per test)" % run["exit_code"])
    for b in BINDINGS:
        got = run["bindings"].get(b)
        if got is None:
            bad.append("no report for %s" % b)
            continue
        if (run.get("spec_version") or {}).get(b) != version:
            bad.append("%s: the report says A2A %s, not %s" % (b, (run.get("spec_version") or {}).get(b), version))
        extra = sorted(set(got) - set(TESTS))
        if extra:
            bad.append("%s: tests that are not the seven: %s" % (b, ", ".join(extra)))
        for tid, w in zip(TESTS, want):
            r = got.get(tid)
            if r is None:
                bad.append("%s %s: no result" % (b, tid))
            elif r["result"] != w:
                bad.append("%s %s: %s, expected %s (%s)" % (b, tid, r["result"], w, r["message"][:120]))
            elif label == "bare" and (NOT_DECLARED not in r["message"] or BEHAVIOR not in r["message"]):
                bad.append("%s %s: failed, but not because %s is undeclared (%s)" % (b, tid, BEHAVIOR, r["message"][:120]))
    extra_b = sorted(set(run["bindings"]) - set(BINDINGS))
    if extra_b:
        bad.append("reports for bindings that were not asked for: %s" % ", ".join(extra_b))
    return not bad, bad


def side_state(run):
    """A side run in one word and a reason: passed, differs, or not run."""
    if run["bindings"] and all(b in run["bindings"] for b in BINDINGS) and all(
            run["bindings"][b].get(t, {}).get("result") == "pass" for b in BINDINGS for t in TESTS):
        return "passed", "all seven on all three bindings"
    if not run["bindings"]:
        reason = next((l for l in reversed(run["tail"]) if l.startswith(("error (", "skipped (", "nothing ran"))), None)
        return "not run", reason or ("exit code %s; see console.txt" % run["exit_code"])
    return "differs", "see the table"


def cell(run, b, t):
    r = run["bindings"].get(b, {}).get(t)
    return r["result"] if r else "-"


def judge(sdk, runs_dir, itk_dir=None):
    """(exit code, markdown lines, result object)."""
    s = SDKS[sdk]
    lines = ["## ACTS card signing (proposal): seven tests, the official runner, %s" % s["name"], ""]
    result = {"itk": ITK_SHA, "sdk": s["repo"], "sdk_commit": s["sha"], "files": {n: PINNED[n] for n in (SUITE, s["patch"])},
              "runs": {}, "checks": []}
    lines += ["| agent | A2A | binding | " + " | ".join(t[-3:] for t in TESTS) + " |",
              "|---|---|---|" + "---|" * len(TESTS)]
    ok = True
    order = ["%s-%s" % (k, DECIDING_VERSION) for k in EXPECT] + SIDE_RUNS
    for name in order:
        label, version = name.rsplit("-", 1)
        run = read_run(os.path.join(runs_dir, name))
        result["runs"][name] = run
        for b in BINDINGS:
            lines.append("| %s | %s | %s | %s |" % (label, version, b, " | ".join(cell(run, b, t) for t in TESTS)))
    lines.append("")
    for label in EXPECT:
        name = "%s-%s" % (label, DECIDING_VERSION)
        held, bad = check(label, DECIDING_VERSION, result["runs"][name])
        ok = ok and held
        why, want = EXPECT[label]
        said = "all seven %s" % want[0] if len(set(want)) == 1 else ", ".join(
            "%s %s" % (t[-3:], w) for t, w in zip(TESTS, want))
        result["checks"].append({"run": name, "expected": said, "held": held, "problems": bad})
        lines.append("- %s (%s), A2A %s: expected %s on every binding: **%s**" % (
            label, why, DECIDING_VERSION, said, "held" if held else "NOT held"))
        lines += ["  - " + x for x in bad[:12]]
    for name in SIDE_RUNS:
        st, reason = side_state(result["runs"][name])
        result["checks"].append({"run": name, "state": st, "reason": reason, "decides": False})
        lines.append("- %s, beside the others (does not decide the result): **%s** (%s)" % (name, st, reason))
    if itk_dir:
        changed = subprocess.run(["git", "-C", itk_dir, "status", "--porcelain", "--untracked-files=no"],
                                 capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
        result["itk_tracked_files_changed"] = changed
        if changed:
            ok = False
        lines.append("- a2a-itk's own files after the runs: **%s**" % (
            "unchanged" if not changed else "CHANGED: " + ", ".join(changed[:5])))
    result["verdict"] = "shown" if ok else "not shown"
    lines += ["", "**%s**: %s" % (result["verdict"].upper(), "the seven tests pass on the SDK's verifier and tell it apart from an agent that "
              "always accepts, one that always refuses, one that takes a missing key for a refusal, one that takes "
              "an algorithm it does not have for a refusal, and one that does not declare the behavior"
              if ok else "at least one expectation above did not hold; the table and the reports say which")]
    return (0 if ok else 1), lines, result


def main(argv):
    if len(argv) == 4 and argv[0] == "pins" and argv[1] in SDKS:
        rows = pins(argv[1], argv[2], argv[3])
        for what, good, said in rows:
            print("%s %s" % ("ok  " if good else "BAD ", said))
        return 0 if all(g for _, g, _ in rows) else 1
    if len(argv) == 4 and argv[0] == "mutate" and argv[1] in SDKS:
        print("mutant %s: %s" % (argv[3], mutate(argv[1], argv[2], argv[3])))
        return 0
    if len(argv) >= 3 and argv[0] == "judge" and argv[1] in SDKS:
        rest, out, itk = argv[3:], None, None
        while rest:
            if rest[0] == "--json" and len(rest) > 1:
                out, rest = rest[1], rest[2:]
            elif rest[0] == "--itk-dir" and len(rest) > 1:
                itk, rest = rest[1], rest[2:]
            else:
                print("unknown argument %r" % rest[0], file=sys.stderr)
                return 2
        code, lines, result = judge(argv[1], argv[2], itk)
        print("\n".join(lines))
        if out:
            with open(out, "w", encoding="utf-8", newline="\n") as f:
                json.dump(result, f, indent=2, sort_keys=True)
                f.write("\n")
        return code
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
