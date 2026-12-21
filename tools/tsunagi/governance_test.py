#!/usr/bin/env python3
"""Offline checks that GOVERNANCE.md and the files it names agree with this repository.

What a file can show is checked here: the reviewers GOVERNANCE.md and REVIEWERS.md count, the scoring rule files it
names, the workflows that can write to the repository and where they write, that no workflow merges pull requests,
CODEOWNERS if there is one, and the links to it from README.md and BOARD.md. How a maintainer uses rights GitHub gives
the account cannot be checked from files; GOVERNANCE.md says so.

Run: python3 -I tools/tsunagi/governance_test.py   (exit 0 when every check holds)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
WF = os.path.join(ROOT, ".github", "workflows")
# The one workflow GOVERNANCE.md allows to write to the repository, and where its commit may add files.
WRITER = "tsunagi-board.yml"
WRITER_PATH = "ops/tsunagi/"

fail = 0


def t(name, ok):
    global fail
    print(("ok   " if ok else "NG   ") + name)
    fail += (not ok)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def table_rows(md, header_first_cell):
    """Data rows of the markdown table whose header row starts with | header_first_cell |."""
    lines = md.splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"^\|\s*%s\s*\|" % re.escape(header_first_cell), ln):
            rows = []
            for x in lines[i + 2:]:
                if not x.startswith("|"):
                    break
                rows.append([c.strip() for c in x.strip().strip("|").split("|")])
            return rows
    return None


def reviewers_said(gov):
    """How many reviewers the 'Where things stand' section says there are, or None if it does not say."""
    m = re.search(r"## Where things stand.*?(?=\n## )", gov, re.S)
    if not m:
        return None
    s = m.group(0)
    if re.search(r"There are no outside\s+reviewers yet", s):
        return 0
    m2 = re.search(r"There (?:is|are) (\d+) outside reviewers?", s)
    return int(m2.group(1)) if m2 else None


def check(root_files=None):
    gov = read("GOVERNANCE.md")
    rev = read("REVIEWERS.md")
    rows = table_rows(rev, "Name")
    t("REVIEWERS.md has its table", rows is not None)
    rows = rows or []
    said = reviewers_said(gov)
    t("GOVERNANCE.md says how many outside reviewers there are", said is not None)
    t("GOVERNANCE.md and REVIEWERS.md count the same reviewers (%s, %d)" % (said, len(rows)), said == len(rows))
    t("REVIEWERS.md says 'no reviewers yet' exactly when its table is empty",
      ("There are no reviewers yet." in rev) == (len(rows) == 0))
    t("the 14 day exception for the maintainers' own rows is stated exactly while there are no reviewers",
      ("This exception ends when the first\n  reviewer joins." in gov) == (len(rows) == 0))
    for r in rows:
        t("reviewer row has a name, a GitHub name and a date: %s" % r, len(r) >= 4 and r[0] and r[1].startswith("@") and re.match(r"^\d{4}-\d\d-\d\d$", r[3] or ""))

    maint = table_rows(read("MAINTAINERS.md"), "Name") or []
    t("MAINTAINERS.md has at least one maintainer", len(maint) >= 1)
    handles = {r[1].lower() for r in maint if len(r) > 1} | {r[1].lower() for r in rows if len(r) > 1}
    t("no one is both a maintainer and a reviewer", not ({r[1].lower() for r in maint if len(r) > 1} & {r[1].lower() for r in rows if len(r) > 1}))

    for p in sorted(set(re.findall(r"`(tools/tsunagi/[A-Za-z0-9_./-]+)`", gov) + re.findall(r"\]\(([A-Za-z0-9_./-]+\.md)\)", gov))):
        t("GOVERNANCE.md names a file that exists: %s" % p, os.path.exists(os.path.join(ROOT, p)))
    for p in ("tools/tsunagi/board_core.py", "tools/tsunagi/REDERIVATION_RULES.md", "tools/tsunagi/tally_rederivations.py"):
        t("the scoring rule file %s is named in GOVERNANCE.md" % p, p in gov)

    writers, mergers = [], []
    for f in sorted(os.listdir(WF)):
        if not f.endswith((".yml", ".yaml")):
            continue
        y = read(".github", "workflows", f)
        if re.search(r"^\s*contents:\s*write\b", y, re.M) or re.search(r"^permissions:\s*write-all", y, re.M):
            writers.append(f)
        if re.search(r"\bgh\s+pr\s+merge\b|enable-pull-request-automerge|auto-merge|/merge[\"' ]|pulls/[^ ]*/merge", y):
            mergers.append(f)
    t("the only workflow that can write to the repository is %s (found %s)" % (WRITER, writers), writers == [WRITER])
    t("no workflow merges pull requests (found %s)" % mergers, mergers == [])
    y = read(".github", "workflows", WRITER)
    adds = re.findall(r"^\s*git add (.+)$", y, re.M)
    t("%s adds only under %s (git add %s)" % (WRITER, WRITER_PATH, adds), bool(adds) and all(a.strip() == WRITER_PATH for a in adds))
    t("GOVERNANCE.md says the board workflow commits only under %s" % WRITER_PATH, "only under `%s`" % WRITER_PATH in gov)

    for co in (os.path.join(ROOT, ".github", "CODEOWNERS"), os.path.join(ROOT, "CODEOWNERS"), os.path.join(ROOT, "docs", "CODEOWNERS")):
        if os.path.exists(co):
            owners = set(x.lower() for x in re.findall(r"@[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?", open(co, encoding="utf-8").read()))
            t("CODEOWNERS names only maintainers and reviewers (%s)" % sorted(owners - handles), owners <= handles)

    t("README.md links GOVERNANCE.md and REVIEWERS.md", "(GOVERNANCE.md)" in read("README.md") and "(REVIEWERS.md)" in read("README.md"))
    t("MAINTAINERS.md points to REVIEWERS.md", "(REVIEWERS.md)" in read("MAINTAINERS.md"))
    t("OWNER_STATEMENTS.md exists and has its table", table_rows(read("OWNER_STATEMENTS.md"), "Row") is not None)
    rb = read("tools", "tsunagi", "run_board.py")
    t("BOARD.md (run_board.py) links GOVERNANCE.md and OWNER_STATEMENTS.md",
      "[GOVERNANCE.md](../../GOVERNANCE.md)" in rb and "[OWNER_STATEMENTS.md](../../OWNER_STATEMENTS.md)" in rb)


if __name__ == "__main__":
    check()
    print("governance: %s" % ("ok" if not fail else "%d NG" % fail))
    sys.exit(1 if fail else 0)
