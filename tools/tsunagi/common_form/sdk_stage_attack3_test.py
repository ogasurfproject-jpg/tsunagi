#!/usr/bin/env python3
"""Two holes that our reviewers found in the third version of sdk_stage.sh on 30 December 2026, before it was used on a card,
and one attempt that found none. The script runs with stand-ins: no other user, no unit, no SDK.

    python3 sdk_stage_attack3_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import itertools
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import traceback

RUN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
STAGE = os.path.join(RUN, "tools", "tsunagi", "common_form", "sdk_stage.sh")
YML = os.path.join(RUN, ".github", "workflows", "tsunagi-card-census.yml")
RESULTS = []
NAME = "Bob Sample bob at example org"          # what a card says, as the SDK's code would put it in a file name


class Setup(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Setup(what)


def test(fn):
    t0 = time.time()
    try:
        closed, note = fn()
        mark = "ok   " if closed else "NG   "
    except Setup as e:
        mark, note = "SETUP", str(e)
    except Exception:
        mark, note = "NG   ", "exception: " + traceback.format_exc().strip().splitlines()[-1]
    RESULTS.append(mark.strip())
    print("%s %s  [%s] (%.1fs)" % (mark, fn.__name__, note, time.time() - t0))
    sys.stdout.flush()


def write_exe(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(path, stat.S_IRWXU)


def stand_ins(unit_body, find_out=""):
    """a folder of stand-ins. unit_body: the shell text the stand-in systemd-run runs in place of the unit. find_out: what
    the stand-in for `sudo find /tmp ...` prints (the files of the SDKs' user that it found)."""
    d = tempfile.mkdtemp(prefix="n4-stage-")
    b = os.path.join(d, "bin")
    os.makedirs(b)
    with open(os.path.join(d, "find.out"), "w", encoding="utf-8", newline="\n") as f:
        f.write(find_out)
    write_exe(os.path.join(b, "sudo"), '#!/bin/bash\n'
              'if [ "$1" = systemd-run ]; then shift; exec "%s/systemd-run" "$@"; fi\n'
              'if [ "$1" = find ]; then if [ "$2" = /tmp ]; then cat "%s/find.out"; fi; exit 0; fi\n'
              'echo "sudo $*" >> "%s/sudo.log"\nexit 0\n' % (b, d, d))
    write_exe(os.path.join(b, "systemd-run"), '#!/bin/bash\n%s\n' % unit_body)      # the arguments are not kept
    write_exe(os.path.join(b, "pgrep"), "#!/bin/bash\nexit 1\n")
    write_exe(os.path.join(b, "pkill"), "#!/bin/bash\nexit 1\n")
    census = os.path.join(d, "census")
    os.makedirs(os.path.join(census, "cards"))
    with open(os.path.join(census, "foreseen.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"N00001-0": {}}, f)
    return d, b, census


def stage(b, *args):
    env = dict(os.environ, PATH=b + ":" + os.environ.get("PATH", "/usr/bin:/bin"), GITHUB_WORKSPACE=RUN)
    t0 = time.time()
    p = subprocess.run(["bash", STAGE] + list(args), env=env, capture_output=True, timeout=300)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"), time.time() - t0


# ---- 4: sdk_stage.sh -----------------------------------------------------------------------------------------------------
def test_what_end_shows_holds_no_name_the_sdk_chose():
    """end, when a file of the SDKs' user is left outside its folders, prints `files_left | head -20 | shown`: the paths of up
    to 20 such files, in the public log. The names are the SDK's code's to choose, and it chose them after it read the
    cards (ask). The way a file stays: unit b's PrivateTmp is /tmp/systemd-private-...-<unit>/tmp on the host, and systemd
    removes it when the unit stops with a process of its own that it does not wait for (asynchronous_rm_rf in systemd's
    execute.c, read, not run here); a unit that leaves a million files there is still being removed when the next step's
    `find / /tmp -user census-sdk` runs. Here the stand-in for find answers with 20 such paths, each a folder chain of 16
    names of 250 bytes made of what a card says. end should say how many files are left, not their names."""
    seg = (NAME + " ") * 8
    seg = seg[:250]
    paths = ["/tmp/systemd-private-0f0f-run-u42.service-Ab12Cd/tmp/" + "/".join("%02d %s" % (i, seg[3:]) for _ in range(16)) for i in range(20)]
    d, b, census = stand_ins("exit 0", "\n".join(paths) + "\n")
    code, out, err, _ = stage(b, "end")
    shown = out + err
    chosen = sum(x.count(NAME) * len(NAME) for x in shown.split("\n"))
    return NAME not in shown, "exit %s; the card's words shown %d times, %d bytes of the SDK's choosing in the log from one end" % (code, shown.count(NAME), chosen)


def test_how_long_the_sdk_takes_in_ask_is_not_in_the_log():
    """ask no longer shows what the SDK printed, its size or the unit's exit value. But the line that answers_in.py (or
    die) prints comes right after the unit ends, and every line of an Actions log carries the time it was written: the
    SDK's code, which has the cards, chooses how long the unit runs (RuntimeMaxSec=2400) and so writes a number into the
    public log through the clock, about 11 bits at one second's grain per SDK per week, besides the one bit of red or green.
    Here the stand-in unit sleeps 0.2 s and then 2.2 s; if the script's first line comes as much later, the time is shown."""
    times = []
    for secs in ("0.2", "2.2"):
        d, b, census = stand_ins("sleep %s\nexit 0" % secs)
        env = dict(os.environ, PATH=b + ":" + os.environ.get("PATH", "/usr/bin:/bin"), GITHUB_WORKSPACE=RUN, SDK_ASK_GRID="4")
        t0 = time.time()
        p = subprocess.Popen(["bash", STAGE, "ask", "python", census], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        first = p.stdout.readline()
        t1 = time.time() - t0
        p.communicate(timeout=120)
        need(first, "ask printed nothing")
        times.append(t1)
    gap = times[1] - times[0]
    return abs(gap) < 1.0, "first line after %.2f s (unit 0.2 s) and %.2f s (unit 2.2 s): %.2f s of the SDK's choosing shows in the log's times" % (times[0], times[1], gap)


# ---- 4: the ask loop of the yml, run with bash as the runner runs a step ---------------------------------------------------
def step_run(name_start):
    steps = open(YML, encoding="utf-8").read().split("\n      - ")
    for s in steps:
        if s.startswith("name: " + name_start):
            need(s.count("\n        run: |\n") == 1, "the step has no block of commands")
            return "".join(x[10:] + "\n" for x in s.split("\n        run: |\n")[1].split("\n") if x[:10].isspace() or not x)
    raise Setup("no step " + name_start)


def run_step(text, codes):
    """the step's text with bash -e -o pipefail (as GitHub runs `run:`), sdk_stage.sh replaced by a stand-in whose exit
    values come from codes {case pattern on "COMMAND ARG": value}; returns (exit, [calls])"""
    d = tempfile.mkdtemp(prefix="n4-yml-")
    calls = os.path.join(d, "calls")
    fake = os.path.join(d, "fake_stage.sh")
    write_exe(fake, "#!/bin/bash\necho \"$1 ${2:-}\" >> %s\ncase \"$1 ${2:-}\" in\n%s\nesac\nexit 0\n" % (
        shlex.quote(calls), "\n".join("  %s) exit %d;;" % (k, v) for k, v in codes.items())))
    script = text.replace("bash tools/tsunagi/common_form/sdk_stage.sh", "bash " + shlex.quote(fake))
    need(script != text, "the step does not call sdk_stage.sh as expected")
    p = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script], env=dict(os.environ, RUNNER_TEMP=d), capture_output=True, timeout=60)
    got = open(calls, encoding="utf-8").read().split("\n")[:-1] if os.path.exists(calls) else []
    return p.returncode, got


def test_the_ask_loop_asks_every_sdk_and_is_red_when_one_failed():
    """(expected closed) The step that hands the cards over and asks the four SDKs, run with bash -e -o pipefail as GitHub
    runs it, for the 32 cases of cards (ends well or not) x each of the four asks (ends well or not): when cards fails, no
    SDK is asked and the step is red; otherwise all four are asked in order and the step is red exactly when one ask failed.
    The prepare loop is run the same way (16 cases) and what it does is written down: it stops at the first SDK whose
    prepare fails, and then the ask step does not run (its if has no always())."""
    text = step_run("What each SDK answers")
    sdks = ["python", "js", "go", "dotnet"]
    wrong, n = [], 0
    for cards in (0, 1):
        for outs in itertools.product((0, 1), repeat=4):
            codes = {"cards\\ *": cards}
            codes.update({"ask\\ " + s: o for s, o in zip(sdks, outs)})
            code, calls = run_step(text, codes)
            n += 1
            asked = [c.split()[1] for c in calls if c.startswith("ask ")]
            if cards:
                ok = code != 0 and not asked
            else:
                ok = asked == sdks and ((code != 0) == any(outs))
            if not ok:
                wrong.append((cards, outs, code, calls))
    ptext = step_run("Each SDK fetched and set up")
    stops = 0
    for outs in itertools.product((0, 1), repeat=4):
        code, calls = run_step(ptext, {"prepare\\ " + s: o for s, o in zip(sdks, outs)})
        prepared = [c.split()[1] for c in calls if c.startswith("prepare ")]
        if any(outs):
            first = outs.index(1)
            stops += prepared == sdks[:first + 1] and code != 0
        else:
            stops += prepared == sdks and code == 0
    return not wrong, "ask step: %d cases, %d not as they should be %s; prepare step: %d of 16 cases stop at the first failure (or run all four when none fails)" % (n, len(wrong), wrong[:2], stops)


def main():
    if os.name == "nt":   # said, counted as not run (exit 77), never as ok
        print("NOT RUN (Windows) sdk_stage_attack3_test.py: sdk_stage.sh is a bash script for the Linux runner (sudo, systemd-run); there is no bash of its own on Windows (bash.exe is WSL's)")
        return 77
    print("bash -n sdk_stage.sh: exit %d" % subprocess.run(["bash", "-n", STAGE], capture_output=True).returncode)
    for fn in (test_what_end_shows_holds_no_name_the_sdk_chose,
               test_how_long_the_sdk_takes_in_ask_is_not_in_the_log,
               test_the_ask_loop_asks_every_sdk_and_is_red_when_one_failed):
        test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP")))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 0


if __name__ == "__main__":
    sys.exit(main())
