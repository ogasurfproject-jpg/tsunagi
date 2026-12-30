#!/usr/bin/env python3
"""Take one SDK's answers from the folder that the SDKs' own user wrote, and keep them only when they have the form.

    answers_in.py FROM VERSION FORESEEN OUT --uid UID

FROM is the folder census.py ask wrote in as the SDKs' user (the workflow's /srv/census-sdk/ask); VERSION one of the
four SDKs; FORESEEN the census's own foreseen.json (the runner's copy, not the one the SDKs' user could change); OUT
where the answers are written for census.py report (DIR/answers_VERSION.json). UID: the SDKs' user.

The file answers_VERSION.json in FROM is read only when it is a regular file of that user with one link, opened without
following a link and without waiting on a pipe, and no larger than a file of that form can be. It is then read as JSON
with no name twice and no NaN or Infinity, and kept only when it has exactly the members census.py ask writes: version,
the SDK's repository (the board's, as measure.py reads it) and commit (the one in measure.py) and the time when it was set
up, and an answer y, n, ? or - for every copy in FORESEEN and for nothing else. Without a repository, a commit and a time
nothing was asked, and every answer has to be -. What is kept is written again from the values read, never copied as bytes.
Anything else: one line on why (never a byte of the file), nothing written, exit 2. Run it after the SDKs' user has no
process left, so nothing can change the folder while it is read.
"""
import argparse
import json
import os
import re
import stat
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import measure   # noqa: E402

SDKS = ("python", "js", "go", "dotnet")
ANSWERS = frozenset("yn?-")
NAME = re.compile(r"N[0-9]{5}-[0-9]{1,3}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
HARD_CAP = 16 << 20


class Refused(Exception):
    pass


def cap(names):
    """The most bytes a file of census.py ask's form can have for these names (indent 1, ensure_ascii, one line each)."""
    return min(HARD_CAP, 4096 + sum(len(n) + 16 for n in names))


def _pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Refused("a name is there twice")
        d[k] = v
    return d


def _constant(x):
    raise Refused("NaN or Infinity")


def read_bytes(folder, version, uid, limit):
    """The bytes of FROM/answers_VERSION.json, under the rules in the docstring above."""
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    try:
        dfd = os.open(folder, flags | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as e:
        raise Refused("the folder could not be opened as a folder (%s)" % type(e).__name__)
    try:
        try:
            fd = os.open("answers_%s.json" % version, flags | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0), dir_fd=dfd)
        except OSError as e:
            raise Refused("the file could not be opened without following a link (%s)" % type(e).__name__)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise Refused("not a regular file")
            if st.st_uid != uid:
                raise Refused("not a file of the SDKs' user")
            if st.st_nlink != 1:
                raise Refused("a file with %d links" % st.st_nlink)
            if st.st_size > limit:
                raise Refused("larger than a file of this form can be (%d > %d bytes)" % (st.st_size, limit))
            chunks, left = [], limit + 1
            while left > 0:
                b = os.read(fd, min(left, 1 << 20))
                if not b:
                    break
                chunks.append(b)
                left -= len(b)
            raw = b"".join(chunks)
            if len(raw) > limit:
                raise Refused("it grew past %d bytes while it was read" % limit)
            return raw
        finally:
            os.close(fd)
    finally:
        os.close(dfd)


def check(raw, version, names):
    """The answers as census.py report reads them, or Refused."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("not UTF-8")
    if not text.isascii():
        raise Refused("not ASCII (census.py writes with ensure_ascii)")
    try:
        doc = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except Refused:
        raise
    except (ValueError, RecursionError):
        raise Refused("not one JSON value")
    if not isinstance(doc, dict):
        raise Refused("not a JSON object")
    keys = set(doc)
    if keys not in ({"version", "answers"}, {"version", "repo", "commit", "measured_at", "answers"}):
        raise Refused("not the members census.py ask writes")
    if doc["version"] != version:
        raise Refused("the answers of another SDK")
    out = {"version": version}
    if "repo" in doc:
        pinned, commit = measure.VERSIONS[version][1], doc["commit"]
        if doc["repo"] != measure.plan(version, "/nowhere")[0]:
            raise Refused("the repository is not the one of the board")
        if commit is not None and commit != pinned:
            raise Refused("the commit is not the one in measure.py")
        if not (isinstance(doc["measured_at"], str) and AT.match(doc["measured_at"])):
            raise Refused("the time is not of the form")
        try:
            time.strptime(doc["measured_at"], "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise Refused("the time is not one of the calendar")
        out.update(repo=doc["repo"], commit=commit, measured_at=doc["measured_at"])
    a = doc["answers"]
    if not isinstance(a, dict):
        raise Refused("the answers are not an object")
    if set(a) != set(names):
        raise Refused("the answers are not for exactly the copies foreseen (%d there, %d foreseen, %d in common)"
                      % (len(a), len(names), len(set(a) & set(names))))
    if not all(isinstance(v, str) and v in ANSWERS for v in a.values()):
        raise Refused("an answer is not y, n, ? or -")
    if "repo" not in doc and set(a.values()) - {"-"}:
        raise Refused("answers, and nothing on what gave them")
    out["answers"] = {n: a[n] for n in names}
    return out


def take(folder, version, foreseen, out, uid):
    """Read, check, write; the answers kept. Refused when anything is off, and then nothing is written."""
    if version not in SDKS:
        raise Refused("not one of the four SDKs")
    with open(foreseen, encoding="utf-8") as f:
        names = list(json.load(f))
    if not all(isinstance(n, str) and NAME.match(n) for n in names):
        raise Refused("foreseen.json does not hold copy names")
    doc = check(read_bytes(folder, version, uid, cap(names)), version, names)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(out, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=True, indent=1)
        f.write("\n")
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder")
    ap.add_argument("version")
    ap.add_argument("foreseen")
    ap.add_argument("out")
    ap.add_argument("--uid", type=int, required=True)
    a = ap.parse_args(argv)
    try:
        doc = take(a.folder, a.version, a.foreseen, a.out, a.uid)
    except Refused as e:
        print("%s: the answers were not taken: %s" % (a.version, e))
        return 2
    except OSError as e:
        print("%s: the answers were not taken: %s" % (a.version, type(e).__name__))
        return 2
    said = list(doc["answers"].values())
    print("%s: answers taken for %d copies: %d admitted, %d refused, %d the SDK could not read, %d without an answer"
          % ((a.version, len(said)) + tuple(said.count(x) for x in "yn?-")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
