#!/usr/bin/env python3
"""TSUNAGI adapter for a reader that takes a case's files as arguments and prints one record (parse "batch_n3_referee").

    python3 -I record_files_batch.py [--timeout 60] IN OUT -- COMMAND...        (run in the reader's directory)

For each case of IN, a new temporary directory gets the case's files, and COMMAND runs with their paths behind it, in the
order of their names: claim.json, config.json, evidence.json, receipt.json, registry.json. What it prints on standard
output is its answer, {"exit": its exit code, "record": the text}, whatever the exit code is. An output that is not UTF-8,
more than 64 KiB of it, more than 16 MiB on standard error, or no exit within the timeout, is {"error": "..."}. What
COMMAND writes goes to files, so a flood does not fill the memory, and COMMAND is stopped when it is over a limit while it
runs. When it has ended, what it started and left running in its own group is stopped too (on Windows only COMMAND itself;
a process that left the group runs on, anywhere).

The answers go to OUT as one JSON object keyed by case name. The adapter decides nothing. The board compares.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

CAP, CAP_ERR = 1 << 16, 1 << 24


def stop(p):
    """Stop the reader and its group. A process that made a group of its own is out of reach."""
    if hasattr(os, "killpg"):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if p.poll() is None:
        p.kill()
    p.wait()


def clear(t):
    """Delete the directory. What a reader closed is opened first; what cannot be deleted does not end the other cases."""
    shutil.rmtree(t, ignore_errors=True)
    for d, inside, _ in os.walk(t):  # from the top: a directory is opened before the walk goes into it
        for n in inside:
            if not os.path.islink(os.path.join(d, n)):
                try:
                    os.chmod(os.path.join(d, n), 0o700)
                except OSError:
                    pass
    shutil.rmtree(t, ignore_errors=True)


def run_case(files, command, timeout):
    for name in files:
        if os.path.basename(name) != name or name in ("", ".", ".."):
            return {"error": "a case file name with a path in it: %r" % name}
    t = tempfile.mkdtemp(prefix="tsunagi-record-")
    try:
        return in_dir(t, files, command, timeout)
    finally:
        clear(t)


def in_dir(t, files, command, timeout):
    case, out, err = os.path.join(t, "case"), os.path.join(t, "out"), os.path.join(t, "err")
    os.mkdir(case)
    paths = []
    for name in sorted(files):
        paths.append(os.path.join(case, name))
        with open(paths[-1], "w", encoding="utf-8", newline="") as f:
            f.write(files[name])
    why = None
    with open(out, "wb") as o, open(err, "wb") as e:
        try:
            p = subprocess.Popen(command + paths, stdin=subprocess.DEVNULL, stdout=o, stderr=e, start_new_session=True)
        except OSError as x:
            return {"error": "the command could not be started: %s" % type(x).__name__}
        end = time.monotonic() + timeout
        try:
            while p.poll() is None and why is None:
                if os.fstat(o.fileno()).st_size > CAP:
                    why = "over 64 KiB of output"
                elif os.fstat(e.fileno()).st_size > CAP_ERR:
                    why = "over 16 MiB on standard error"
                elif time.monotonic() > end:
                    why = "no exit within the timeout"
                else:
                    time.sleep(0.01)
        finally:
            code = p.returncode
            stop(p)
    if why is None and os.path.getsize(err) > CAP_ERR:  # written in its last moments, between two looks
        why = "over 16 MiB on standard error"
    if why:
        return {"error": why}
    if code != 0:
        with open(err, "rb") as f:
            f.seek(max(0, os.path.getsize(err) - 400))
            print("exit %d: %s" % (code, f.read(400).decode("utf-8", "replace")), file=sys.stderr)
    if code < 0:
        return {"error": "the reader was stopped by signal %d" % -code}
    with open(out, "rb") as f:
        text = f.read(CAP + 1)
    if len(text) > CAP:
        return {"error": "over 64 KiB of output"}
    try:
        return {"exit": code, "record": text.decode("utf-8")}
    except UnicodeDecodeError:
        return {"error": "the output is not UTF-8"}


def main(argv):
    if "--" not in argv:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    mine, command, timeout = argv[:argv.index("--")], argv[argv.index("--") + 1:], 60
    if mine[:1] == ["--timeout"]:
        timeout, mine = int(mine[1]), mine[2:]
    if len(mine) != 2 or not command:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    with open(mine[0], encoding="utf-8") as f:
        cases = json.load(f)
    out = {c["name"]: run_case(c["files"], command, timeout) for c in cases}
    with open(mine[1], "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
