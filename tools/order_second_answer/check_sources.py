"""Are the lines that rules.json cites still what it says they are? Python 3.9+, nothing to install. It reads public files
from raw.githubusercontent.com and sends nothing.

    python3 check_sources.py          the pinned commits: every cited range starts and ends with the words rules.json gives
    python3 check_sources.py --head   the newest texts: which cited lines are the same, moved, changed or gone

Exit 0: all there. 1: with --head, some cited text has changed or is gone, so a rule may have to be read again; without it,
rules.json cites something that is not there. 3: a file could not be fetched, so nothing is said about it.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = {"same": "same    ", "moved": "moved   ", "changed": "CHANGED ", "gone": "GONE    ", "unread": "unread  "}


def fetch(repo, rev, path):
    """The file's lines, or None when it is not there. Raises OSError when it cannot be read."""
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, rev, path)
    for wait in (2, 6, None):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read().decode("utf-8").split("\n")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = e
        except OSError as e:
            err = e
        if wait is None:
            raise err
        time.sleep(wait)


def pinned(src, lines):
    """The cited block, or None when the range does not start and end with the words given."""
    a, b = src["lines"]
    if lines is None or b > len(lines) or src["first"] not in lines[a - 1] or src["last"] not in lines[b - 1]:
        return None
    return lines[a - 1:b]


def compare(src, block, lines):
    """(word, line where the text is now): the cited block in the newest file."""
    if lines is None:
        return "gone", None
    n = len(block)
    at = [i + 1 for i in range(len(lines) - n + 1) if lines[i:i + n] == block]
    if src["lines"][0] in at:
        return "same", src["lines"][0]
    if at:
        return "moved", at[0]
    near = [i + 1 for i, s in enumerate(lines) if src["first"] in s]
    return ("changed", near[0]) if near else ("gone", None)


def main(argv, get=fetch):
    if argv not in ([], ["--head"]):
        print(__doc__, file=sys.stderr)
        return 2
    with open(os.path.join(HERE, "rules.json"), encoding="utf-8") as f:
        rules = json.load(f)
    files, unread, bad = {}, 0, 0

    def lines(repo, rev, path):
        if (repo, rev, path) not in files:
            try:
                files[repo, rev, path] = get(repo, rev, path)
            except OSError as e:
                files[repo, rev, path] = e
        got = files[repo, rev, path]
        if isinstance(got, Exception):
            raise OSError(str(got))
        return got

    for name, s in rules["sources"].items():
        where = "%s %s#L%d-L%d" % (s["repo"], s["path"], *s["lines"])
        try:
            block = pinned(s, lines(s["repo"], s["commit"], s["path"]))
            if block is None:
                bad += 1
                print("NOT THERE %s: %s at %s" % (name, where, s["commit"][:7]))
                continue
            if not argv:
                continue
            word, at = compare(s, block, lines(s["repo"], "HEAD", s["path"]))
        except OSError as e:
            unread += 1
            print("%s%s: %s (%s)" % (MARK["unread"], name, where, e))
            continue
        bad += word in ("changed", "gone")
        by = [r["id"] for r in rules["rules"] if name in r["sources"]] + ["keeps, " + w for w, k in rules["keeps"].items() if name in k["sources"]]
        print("%s%s: %s%s%s" % (MARK[word], name, where, "" if word in ("same", "gone") else ", now line %d" % at,
                                "" if word in ("same", "moved") else ". Rules to read again: " + ", ".join(by)))
    n = len(rules["sources"])
    print("%d cited places, %d %s, %d not read" % (n, bad, "changed or gone" if argv else "not there", unread))
    return 1 if bad else 3 if unread else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
