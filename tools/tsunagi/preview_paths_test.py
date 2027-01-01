"""Every folder of tools/ that the preview's steps open is among the paths that start the preview.

On 30 December 2026 a change to tools/approved_completion made one of our own checks false. The check is a step of
tsunagi-preview.yml, the folder was not among its paths, so nothing ran and main stayed that way for a day. The next pull
request, about something else, would have been red. This reads the workflow and the programs it starts, and names the
folders that are missing.

    python3 -I tools/tsunagi/preview_paths_test.py
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def missing(workflow, folders, read):
    """The folders that a step, or a program a step starts, names and that `on.pull_request.paths` does not."""
    head, _, jobs = workflow.partition("\njobs:")
    listed = {m for m in re.findall(r"""^ {6}- ["']?tools/([^/"'\s]+)/\*\*["']?\s*$""", head, re.M)}
    named = {}
    for d in re.findall(r"\btools/([A-Za-z0-9_-]+)/", jobs):
        named.setdefault(d, set()).add("the workflow")
    for f in sorted(set(re.findall(r"\btools/[A-Za-z0-9_/.-]+\.(?:py|mjs)\b", jobs))):
        text = read(f)
        for d in folders if text else ():
            if re.search(r"""["'/]%s["'/]""" % re.escape(d), text):
                named.setdefault(d, set()).add(f)
    return {d: sorted(w) for d, w in named.items() if d in folders and d not in listed}


def main():
    def read(f):
        p = os.path.join(ROOT, f)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""
    # the folders of this repository only: fetch_hs.py puts others beside them, and a new pin starts the preview by itself
    listed = subprocess.run(["git", "ls-files", "-z", "tools"], cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8").stdout
    folders = sorted({f.split("/")[1] for f in listed.split("\0") if f.count("/") > 1})
    with open(os.path.join(ROOT, ".github", "workflows", "tsunagi-preview.yml"), encoding="utf-8") as f:
        workflow = f.read()
    fails = 0

    def check(name, ok, why=""):
        nonlocal fails
        fails += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(why)))

    gone = missing(workflow, folders, read)
    check("every folder the preview opens starts the preview", not gone, gone)
    check("the reader finds the folders at all", len(folders) > 15, folders)
    for d in ("approved_completion", "order_one_night"):
        line = '      - "tools/%s/**"\n' % d
        check("without the path of %s it is named" % d, workflow.count(line) == 1 and d in missing(workflow.replace(line, ""), folders, read))
        check("a path that is only a comment does not count (%s)" % d,
              d in missing(workflow.replace(line, "      # " + line.strip() + "\n"), folders, read))
    check("a folder named only by a program of a step counts", missing(
        'on:\n  pull_request:\n    paths:\n      - "tools/a/**"\njobs:\n  - run: python3 tools/a/t.py\n', ["a", "b"],
        lambda f: 'os.path.join(ROOT, "tools", "b")') == {"b": ["tools/a/t.py"]})
    print("%d failed" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
