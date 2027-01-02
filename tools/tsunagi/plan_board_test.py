#!/usr/bin/env python3
"""Offline: what the plan job hands every job of a nightly run (plan_board.py), and how a later job reads it back."""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_board as pb  # noqa: E402

FAILS = []


def t(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


rb = pb._run_board()
raw = b'[{"name": "b1", "bundle": {}}]'
text, sha = pb.pack(raw)
t("pack: one line of base64, and the sha256 of the bytes themselves", "\n" not in text and pb.unpack(text, sha) == raw)
t("pack: the same bytes pack the same (no time in the gzip header)", pb.pack(raw) == (text, sha))
t("unpack: bytes that do not match the sha256 they came with are refused", pb.unpack(text, "0" * 64) is None)
t("unpack: not base64, an empty output, or a short sha are refused",
  pb.unpack("@@@", sha) is None and pb.unpack("", sha) is None and pb.unpack(text, sha[:63]) is None)

spec = {"implementations": [{"id": "ours", "repo": None, "runs": []},
                            {"id": "pinned", "repo": "https://github.com/a/b", "pin": "a" * 40, "runs": []},
                            {"id": "head", "repo": "https://github.com/c/d", "runs": []},
                            {"id": "gone", "repo": "https://github.com/e/f", "runs": []}]}
asked = []


def resolve(repo):
    asked.append(repo)
    return ("b" * 40, None) if repo.endswith("/d") else (None, "repository not found")


heads = pb.heads_of(spec, resolve)
t("heads: a pin is the commit, and the remote is not asked", heads["pinned"] == "a" * 40 and "https://github.com/a/b" not in asked)
t("heads: an unpinned row runs its default branch head as the plan read it", heads["head"] == "b" * 40)
t("heads: a head that could not be read is written as an error, not guessed", heads["gone"] == {"error": "repository not found"})
t("heads: a row with no repository has no head here (it is this checkout)", "ours" not in heads)
t("ls-remote: only a github.com repository URL is asked", pb.ls_remote("--upload-pack=x")[1] == "not a github.com repository URL"
  and pb.ls_remote("file:///etc")[1] == "not a github.com repository URL")

with tempfile.TemporaryDirectory(prefix="tsunagi-plan-") as td:
    gen = os.path.join(td, "gen.py")
    with open(gen, "w", encoding="utf-8", newline="\n") as f:
        f.write("import json, sys\njson.dump([{'name': 'b1', 'bundle': {}}], open(sys.argv[1], 'w'))\n")
    out = pb.generate({"differential": {"generator": {"cwd": td, "cmd": [sys.executable, gen, "@gen"]}}}, rb)
    t("generate: the generator's bundles, as it wrote them", json.loads(out) == [{"name": "b1", "bundle": {}}])
    bad = os.path.join(td, "bad.py")
    with open(bad, "w", encoding="utf-8", newline="\n") as f:
        f.write("import sys\nsys.stderr.write('boom|`x`')\nsys.exit(3)\n")
    out = json.loads(pb.generate({"differential": {"generator": {"cwd": td, "cmd": [sys.executable, bad, "@gen"]}}}, rb))
    t("generate: a generator that fails is an error the board shows, plain", out == {"error": "the generator failed (exit 3): boom??x?"})
    notlist = os.path.join(td, "notlist.py")
    with open(notlist, "w", encoding="utf-8", newline="\n") as f:
        f.write("import json, sys\njson.dump({'b1': 1}, open(sys.argv[1], 'w'))\n")
    out = json.loads(pb.generate({"differential": {"generator": {"cwd": td, "cmd": [sys.executable, notlist, "@gen"]}}}, rb))
    t("generate: output that is not a list of named cases is an error, not bundles", "not a list of named cases" in out["error"])
    try:
        pb.plan({"implementations": [{"id": "a b", "runs": []}]}, rb, resolve)
        t("plan: an id that is not [A-Za-z0-9._-] stops the plan", False)
    except SystemExit:
        t("plan: an id that is not [A-Za-z0-9._-] stops the plan", True)
    try:
        pb.plan({"implementations": [{"id": "a", "runs": []}, {"id": "a", "runs": []}]}, rb, resolve)
        t("plan: two rows with one id stop the plan", False)
    except SystemExit:
        t("plan: two rows with one id stop the plan", True)

    gtext, gsha = pb.pack(b'[{"name": "b1", "bundle": {}}]')
    row = b'{"schema": "hs-tsunagi-ledger-vlc-v1", "status": "ran"}\n'
    rtext, rsha = pb.pack(row)
    env = dict(os.environ, PLAN_IDS='["a","b"]', PLAN_HEADS='{"a": "' + "c" * 40 + '"}', PLAN_GEN=gtext, PLAN_GEN_SHA256=gsha,
               LEDGER_ROW=rtext, LEDGER_ROW_SHA256=rsha)
    d = os.path.join(td, "unpacked")
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack", d], env=env, capture_output=True, text=True, encoding="utf-8")
    t("unpack: ids, heads, the fresh bundles and the ledger's row come back as files",
      p.returncode == 0 and json.load(open(os.path.join(d, "ids.json"), encoding="utf-8")) == ["a", "b"]
      and json.load(open(os.path.join(d, "heads.json"), encoding="utf-8")) == {"a": "c" * 40}
      and open(os.path.join(d, "gen.json"), "rb").read() == b'[{"name": "b1", "bundle": {}}]'
      and open(os.path.join(d, "ledger-row.json"), "rb").read() == row)
    orow = b'{"schema": "hs-tsunagi-octa-vlc-v1", "status": "ran"}\n'
    otext, osha = pb.pack(orow)
    do = os.path.join(td, "unpacked_octa")
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack", do], env=dict(env, OCTA_ROW=otext, OCTA_ROW_SHA256=osha),
                       capture_output=True, text=True, encoding="utf-8")
    t("unpack: the OCTA row comes back as octa-row.json beside the ledger's", p.returncode == 0
      and open(os.path.join(do, "octa-row.json"), "rb").read() == orow and open(os.path.join(do, "ledger-row.json"), "rb").read() == row)
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack", os.path.join(td, "unpacked_octa2")],
                       env=dict(env, OCTA_ROW=otext, OCTA_ROW_SHA256="0" * 64), capture_output=True, text=True, encoding="utf-8")
    t("unpack: an OCTA row that does not match its sha256 is not written, and is not an error of its own",
      p.returncode == 0 and not os.path.exists(os.path.join(td, "unpacked_octa2", "octa-row.json")) and "no OCTA row" in p.stdout)
    d2 = os.path.join(td, "unpacked2")
    env2 = dict(env, PLAN_GEN_SHA256="0" * 64, LEDGER_ROW="", LEDGER_ROW_SHA256="")
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack", d2], env=env2, capture_output=True, text=True, encoding="utf-8")
    t("unpack: bundles that do not match their sha256 end the step red, and are not written",
      p.returncode == 1 and not os.path.exists(os.path.join(d2, "gen.json")))
    t("unpack: no ledger row (the ledger's job failed) is written as none, and is not an error of its own",
      not os.path.exists(os.path.join(d2, "ledger-row.json")) and "no ledger row" in p.stdout)
    env3 = dict(env, PLAN_IDS='["../x"]')
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack", os.path.join(td, "u3")], env=env3,
                       capture_output=True, text=True, encoding="utf-8")
    t("unpack: ids that are not implementation ids are refused", p.returncode == 1)
    rowfile = os.path.join(td, "row.json")
    with open(rowfile, "wb") as f:
        f.write(row)
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--pack", "row", rowfile], capture_output=True, text=True, encoding="utf-8")
    t("pack: --pack prints the output lines a later job unpacks", p.stdout == "row=%s\nrow_sha256=%s\n" % (rtext, rsha))
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--pack", "row", os.path.join(td, "none.json")],
                       capture_output=True, text=True, encoding="utf-8")
    t("pack: a file that is not there packs as empty outputs", p.stdout == "row=\nrow_sha256=\n")

    # The night's fresh cases: the seed goes to one output, the cases to a file, and nothing prints the seed.
    F = rb.FRESH
    seen = []
    for k in (1, 2):
        xz, gho = os.path.join(td, "fresh%d.xz" % k), os.path.join(td, "gho%d" % k)
        p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--fresh", xz, "--github-output", gho], capture_output=True, text=True)
        line = open(gho).read()
        seed = line[len("fresh_seed="):-1]
        raw = open(xz, "rb").read()
        t("fresh: the seed is the only output, 64 hex digits (run %d)" % k, p.returncode == 0 and line.startswith("fresh_seed=") and bool(F.SEED.fullmatch(seed)))
        t("fresh: it is printed nowhere and is not in the file", seed not in p.stdout + p.stderr and seed.encode() not in raw and seed not in json.dumps(F.read_batches(raw)))
        t("fresh: the file holds the cases that seed gives, without the answers",
          F.read_batches(raw) == json.loads(json.dumps({c: F.make(c, seed)[1] for c in F.CORPORA})))
        seen.append(seed)
        values, sha = pb.pack_parts(raw, 5)
        # 1,000 nights were 283,000 to 320,000 of the 400,000 characters. What a seed draws moves it by about 4,000 (one standard deviation), so
        # a night trips this only when a maker or a corpus was added. Then the hand-over needs more outputs, or a second job to hold them.
        t("fresh: the file fits in five outputs, and a seventh of them stays free", sha and sum(map(len, values)) * 7 < 6 * 5 * pb.PART_CHARS and pb.unpack_parts(values, sha) == raw)
    t("fresh: another run draws another seed", seen[0] != seen[1])

    # The board, from the score job to the keep job, in parts: one environment variable holds at most 128 KiB on Linux.
    big = os.urandom(150000)   # does not compress: about 200000 characters of base64, three parts of 100000 at most
    values, bsha = pb.pack_parts(big, 4)
    t("parts: bytes are cut into parts of at most PART_CHARS characters, in order, the unused ones empty",
      len(values) == 4 and all(len(v) <= pb.PART_CHARS for v in values) and values[-1] == "" and all(values[:2])
      and "".join(values) == pb.pack(big)[0] and bsha == pb.pack(big)[1])
    t("parts: one environment variable can hold every part (128 KiB, with its name)",
      all(len("BOARD_JSON_16=" + v) < 131072 for v in values))
    t("parts: they join back to the same bytes", pb.unpack_parts(values, bsha) == big)
    t("parts: bytes that need more parts than there are go in none of them, with no sha256",
      pb.pack_parts(big, 1) == ([""], ""))
    gap = list(values)
    gap[0] = ""
    t("parts: a part that went missing before one that is set is refused, never joined around",
      pb.unpack_parts(gap, bsha) is None)
    swapped = [values[1], values[0]] + values[2:]
    t("parts: parts out of order are refused (the sha256 of the bytes)", pb.unpack_parts(swapped, bsha) is None)
    t("parts: no parts at all, or a sha256 that is not the bytes', are refused",
      pb.unpack_parts(["", "", "", ""], bsha) is None and pb.unpack_parts(values, "0" * 64) is None)
    bigfile = os.path.join(td, "board.json")
    with open(bigfile, "wb") as f:
        f.write(big)
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--pack", "board_json", bigfile, "--parts", "4"],
                       capture_output=True, text=True, encoding="utf-8")
    outs = dict(line.split("=", 1) for line in p.stdout.splitlines())
    t("pack --parts: prints NAME_1 ... NAME_K and NAME_sha256, one line each",
      p.returncode == 0 and sorted(outs) == ["board_json_1", "board_json_2", "board_json_3", "board_json_4", "board_json_sha256"]
      and [outs["board_json_%d" % i] for i in range(1, 5)] == values and outs["board_json_sha256"] == bsha)
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--pack", "board_json", bigfile, "--parts", "1"],
                       capture_output=True, text=True, encoding="utf-8")
    t("pack --parts: bytes too large for the parts print every part empty, and say so on stderr",
      p.returncode == 0 and p.stdout == "board_json_1=\nboard_json_sha256=\n" and "not in the outputs" in p.stderr)
    kenv = dict(os.environ, **{"BOARD_JSON_%d" % (i + 1): v for i, v in enumerate(values)}, BOARD_JSON_SHA256=bsha)
    back = os.path.join(td, "back.json")
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack-parts", "board_json", back, "--parts", "4"],
                       env=kenv, capture_output=True, text=True, encoding="utf-8")
    t("unpack-parts: the keep job rebuilds the board's bytes from the parts in its environment",
      p.returncode == 0 and open(back, "rb").read() == big)
    back2 = os.path.join(td, "back2.json")
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack-parts", "board_json", back2, "--parts", "4"],
                       env=dict(kenv, BOARD_JSON_SHA256="0" * 64), capture_output=True, text=True, encoding="utf-8")
    t("unpack-parts: parts that do not match their sha256 end with 1 and write nothing",
      p.returncode == 1 and not os.path.exists(back2))
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack-parts", "board_json", back2, "--parts", "4"],
                       env=dict(os.environ, BOARD_JSON_SHA256=""), capture_output=True, text=True, encoding="utf-8")
    t("unpack-parts: no parts (the board was too large for them) end with 3, so the keep job reads the artifact",
      p.returncode == 3 and not os.path.exists(back2))
    p = subprocess.run([sys.executable, os.path.join(HERE, "plan_board.py"), "--unpack-parts", "board_json", back2],
                       env=kenv, capture_output=True, text=True, encoding="utf-8")
    t("unpack-parts: without --parts it is refused", p.returncode == 2 and not os.path.exists(back2))

# ---- the night's last job runs the plan job's offline tests again, with the board just kept -------------------------
with open(os.path.join(HERE, "..", "..", ".github", "workflows", "tsunagi-board.yml"), encoding="utf-8") as f:
    wf = f.read()
jobs = dict(re.findall(r"^  ([a-z]+):\n((?:(?!  [a-z]).*\n)+)", wf[wf.index("\njobs:\n") + 7:] + "\n", re.M))


LAST = """name: Every offline test of the plan job, with the board just kept
        run: |
          red=0
          for f in %s; do
            if python3 -I "tools/tsunagi/$f.py" > "$RUNNER_TEMP/$f.log" 2>&1; then
              echo "ok  $f: $(tail -n 1 "$RUNNER_TEMP/$f.log")" | tee -a "$GITHUB_STEP_SUMMARY"
            else
              red=1
              echo "RED $f: the next night's plan would stop here" | tee -a "$GITHUB_STEP_SUMMARY"
              cat "$RUNNER_TEMP/$f.log"
            fi
          done
          exit $red"""


def steps_of(job):
    """(what stands before a job's steps, its steps), without comments and with a list that goes on over two lines on one."""
    job = "\n".join(x.split("  # ")[0].rstrip() for x in job.split("\n") if not x.lstrip().startswith("#"))
    head, steps = job.split("\n    steps:\n")
    return head, [re.sub(r" +\\\n +", " ", s).strip() for s in re.split(r"(?m)^      - ", steps)[1:]]


def same_tests(plan, ahead):
    """(whether the last job runs the plan job's offline tests, in order, and nothing of it is written another way; those
    tests, or the first step of the plan job that is none of the forms known here, which no list could be checked against).
    The plan job's other steps are its checkout, the files and tools both jobs need, and the plan itself, which is the last."""
    steps, need, tests = steps_of(plan)[1], [], []
    for n, s in enumerate(steps):
        one = re.fullmatch(r"name: .+\n        run: python3 -I tools/tsunagi/([a-z0-9_]+)\.py", s)
        if one and "test" in one[1]:
            tests.append(one[1])
        elif n == len(steps) - 1 and "python3 tools/tsunagi/plan_board.py" in s and "test" not in s:
            pass
        elif "test" not in re.sub(r"(?m)^name: .+$", "", s) and not tests:
            need.append(s)
        else:
            return None, s
    head, again = steps_of(ahead)
    return again[1:] == need[1:] + [LAST % " ".join(tests)] and re.match(r"uses: actions/checkout@[0-9a-f]{40} # v[0-9.]+\n", again[0]) is not None and re.search(
        r"(?m)^    (?:env|defaults|container|continue-on-error|strategy|services):", head) is None, tests


got = same_tests(jobs["plan"], jobs["ahead"])
t("every offline test of the plan job is run again the same night, the same way, with the board just kept", got[0] is True and len(got[1]) > 5)
line = "        run: python3 -I tools/tsunagi/tape_gate_test.py\n"
more = "      - name: one more\n"
t("and a test that the plan job runs and the last job does not is seen, however its step is written", jobs["plan"].count(line) == 1 and not any(
  same_tests(jobs["plan"].replace(line, x), jobs["ahead"])[0] for x in (
      line + more + "        run: python3 -I tools/tsunagi/new_test.py\n", line + more + "        run: python3 -I tools/tsunagi/new_test.py --offline\n",
      line + more + "        run: python tools/tsunagi/new_test.py\n", line + more + "        run: python3 -X utf8 tools/tsunagi/new_test.py\n",
      line + more + "        run: |\n          python3 -I tools/tsunagi/new_test.py\n", line + more + "        run: python3 -I tools/ci/new_test.py\n",
      line + more + "        run: python3 -I tools/tsunagi/n3_corpus_test.py\n", line + more + "        run: node tools/tsunagi/new.test.mjs\n",
      "        env:\n          A: b\n" + line, "        if: false\n" + line, line.replace(" -I", ""), "        run: python3 -I tools/tsunagi/other.py\n", "")))
t("or if the last job runs them another way, or with other tools", not any(same_tests(jobs["plan"], x)[0] for x in (
  jobs["ahead"].replace("python3 -I \"tools", "python3 \"tools"), jobs["ahead"].replace('python-version: "3.11"', 'python-version: "3.12"'),
  jobs["ahead"].replace("requirements/checker.txt", "requirements/other.txt"), jobs["ahead"].replace(" tape_gate_test", ""),
  jobs["ahead"].replace('tsunagi/$f.py"', 'tsunagi/$f.py" --quick'))))
RUN = '            if python3 -I "tools/tsunagi/$f.py" > "$RUNNER_TEMP/$f.log" 2>&1; then\n'
t("or so that a red test would not be seen", jobs["ahead"].count(RUN) == 1 and not any(same_tests(jobs["plan"], x)[0] for x in (
  *(jobs["ahead"].replace(RUN, x) for x in (
      RUN.replace("; then", " || true; then"), RUN.replace("; then", "; true; then"), RUN.replace(" 2>&1", " 2>&1 | tail"), RUN.replace("if ", "if ! "),
      "            # " + RUN.strip() + "\n" + RUN.replace('.py"', '.py" --quick'), RUN.replace("if ", "if RECEIPTS=x "), RUN.replace("if ", "if timeout 1 "),
      RUN.replace("if ", "if PATH=/tmp/fake:$PATH "), RUN.replace('"$RUNNER_TEMP/$f.log"', "/dev/null"), "            f=plan_board_test\n" + RUN)),
  *(jobs["ahead"].replace(a, b, 1) for a, b in (
      ("              red=1\n", "              red=0\n"), ("          exit $red\n", "          exit 0\n"), ("          exit $red\n", ""), ("          red=0\n", "          red=0\n          exit 0\n"),
      ("        run: |\n", "        continue-on-error: true\n        run: |\n"), ("        run: |\n", "        if: false\n        run: |\n"),
      ("    runs-on:", "    continue-on-error: true\n    runs-on:"), ("    runs-on:", "    env:\n      PATH: /tmp/fake\n    runs-on:"))))))
t("that job can write nothing and reads main as it is then", "contents: read" in jobs["ahead"] and "write" not in re.sub(r"#.*", "", jobs["ahead"])
  and "ref: main" in jobs["ahead"] and "persist-credentials: false" in jobs["ahead"] and "needs.keep.outputs.kept == '1'" in jobs["ahead"])

print()
if FAILS:
    print("FAILED: %d" % len(FAILS))
    sys.exit(1)
print("ALL PASS (tsunagi: what the plan job hands every job of a run)")
