#!/usr/bin/env python3
"""Put the HORIZON SHIELD reference implementations and corpora that some rows of the board use into this checkout.

    fetch_hs.py [--set NAME] [--check]

TSUNAGI was split out of ogasurfproject-jpg/horizon-shield. A number of the board's rows and corpora are that
repository's own implementations and test vectors (the NENRIN verifier SDKs, the a2a-card-sign vectors, the x402
readers, the ERC-8404 readers and so on). They stay in that repository, under its own license, and are not part of
TSUNAGI. This script fetches exactly one commit of it, the one named in hs_pin.json beside this file, and copies the
paths that hs_pin.json lists to the same paths in this checkout, so that "@hs/..." in implementations.json and the
relative paths in the adapters resolve as they did before the split. Every copied path is in .gitignore: nothing
fetched here is ever committed to this repository.

The fetch is the one run_board.py uses for a row (no branch head checked out on the way, no tag, no hook, symlinks as
plain files), and HEAD must then be the pinned commit. A path listed in hs_pin.json "exclude" is removed after the copy.
A path that already exists and is tracked by git in this checkout is never overwritten: the script stops instead.

--set NAME copies only the named list of hs_pin.json "sets" (conformance: what the reusable workflow needs to score one row
in someone else's CI) instead of every path. A path may end in a glob (*.py), matched in that one directory.

--check only says whether the copied tree is present and was fetched at the pinned commit (exit 0) or not (exit 1).
Nothing is sent anywhere.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PIN = os.path.join(HERE, "hs_pin.json")
STAMP = os.path.join(ROOT, ".hs_fetched")


def say(msg):
    print("fetch_hs: " + msg, file=sys.stderr, flush=True)


def git(*args, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", HOME=os.environ.get("HOME", "/nonexistent"))
    return subprocess.run(["git", "-c", "core.symlinks=false", "-c", "core.hooksPath=/dev/null",
                           "-c", "advice.detachedHead=false"] + list(args),
                          cwd=cwd, env=env, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def load_pin():
    pin = json.load(open(PIN, encoding="utf-8"))
    c = pin["commit"]
    if len(c) != 40 or any(ch not in "0123456789abcdef" for ch in c):
        raise SystemExit("fetch_hs: hs_pin.json commit must be a full 40-hex sha")
    for p in pin["paths"] + pin.get("exclude", []) + [q for v in pin.get("sets", {}).values() for q in v]:
        if p.startswith("/") or ".." in p.split("/") or p in ("", "."):
            raise SystemExit("fetch_hs: hs_pin.json path not allowed: %r" % p)
    return pin


def tracked(rel):
    try:
        out = git("ls-files", "--", rel, cwd=ROOT)
    except subprocess.CalledProcessError:
        return False
    return bool(out.strip())


def sparse_pattern(p):
    """hs_pin.json writes a directory with a trailing slash and a file without one."""
    return "/" + p


def main(argv):
    pin = load_pin()
    args = argv[1:]
    check = "--check" in args
    if check:
        args.remove("--check")
    which = "all"
    if args[:1] == ["--set"] and len(args) == 2:
        which = args[1]
        if which not in pin.get("sets", {}):
            raise SystemExit("fetch_hs: no set %r in hs_pin.json" % which)
        args = []
    if args:
        raise SystemExit(__doc__)
    paths = pin["paths"] if which == "all" else pin["sets"][which]
    for p in paths:
        if not any(p == q or (q.endswith("/") and p.startswith(q)) for q in pin["paths"]):
            raise SystemExit("fetch_hs: set path %s is not under any path of hs_pin.json" % p)
    stamp = "%s %s" % (pin["commit"], which)
    if check:
        ok = os.path.exists(STAMP) and open(STAMP, encoding="utf-8").read().strip() in (stamp, "%s all" % pin["commit"]) \
            and all(glob.glob(os.path.join(ROOT, p.rstrip("/"))) for p in paths)
        print("present at %s" % pin["commit"][:12] if ok else "not present at the pinned commit")
        return 0 if ok else 1
    for p in paths:
        if "*" not in p and tracked(p.rstrip("/")):
            raise SystemExit("fetch_hs: %s is tracked in this checkout; refusing to overwrite it" % p)
    with tempfile.TemporaryDirectory(prefix="tsunagi-hs-") as t:
        src = os.path.join(t, "hs")
        git("init", "-q", src)
        git("remote", "add", "origin", pin["repo"], cwd=src)
        git("sparse-checkout", "set", "--no-cone", *[sparse_pattern(p) for p in paths], cwd=src)
        # The checkout fetches the files' contents (--filter=blob:none), so it can meet the network's failures too: both
        # are tried again, and the last failure says why.
        for attempt in (1, 2, 3):
            try:
                git("fetch", "-q", "--no-tags", "--depth", "1", "--filter=blob:none", "origin", pin["commit"], cwd=src)
                git("checkout", "-q", "--detach", pin["commit"], cwd=src)
                break
            except subprocess.CalledProcessError as e:
                why = (e.stderr or "").strip()[-300:]
                if attempt == 3:
                    raise SystemExit("fetch_hs: fetch failed three times: %s" % why)
                say("fetch failed (%s); trying again in %d seconds" % (why, 15 * attempt))
                time.sleep(15 * attempt)
        head = git("rev-parse", "HEAD", cwd=src).strip()
        if head != pin["commit"]:
            raise SystemExit("fetch_hs: HEAD is %s, not the pinned %s" % (head, pin["commit"]))
        for p in paths:
            found = sorted(glob.glob(os.path.join(src, p))) if "*" in p else [os.path.join(src, p.rstrip("/"))]
            if not found or not all(os.path.lexists(s) for s in found):
                raise SystemExit("fetch_hs: %s is not in %s at %s" % (p, pin["repo"], pin["commit"][:12]))
            for s in found:
                d = os.path.join(ROOT, os.path.relpath(s, src))
                if tracked(os.path.relpath(d, ROOT)):
                    raise SystemExit("fetch_hs: %s is tracked in this checkout; refusing to overwrite it" % d)
                if os.path.isdir(d) and not os.path.islink(d):
                    shutil.rmtree(d)
                elif os.path.lexists(d):
                    os.remove(d)
                os.makedirs(os.path.dirname(d), exist_ok=True)
                if os.path.isdir(s) and not os.path.islink(s):
                    shutil.copytree(s, d, symlinks=True)
                else:
                    shutil.copy2(s, d, follow_symlinks=False)
        for p in pin.get("exclude", []):
            d = os.path.join(ROOT, p.rstrip("/"))
            if os.path.isdir(d) and not os.path.islink(d):
                shutil.rmtree(d)
            elif os.path.lexists(d):
                os.remove(d)
    with open(STAMP, "w", encoding="utf-8", newline="\n") as f:
        f.write(stamp + "\n")
    say("copied %d paths (%s) of %s at %s" % (len(paths), which, pin["repo"], pin["commit"][:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
