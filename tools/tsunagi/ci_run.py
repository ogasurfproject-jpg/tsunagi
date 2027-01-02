#!/usr/bin/env python3
"""TSUNAGI in your own CI: run your implementation, scored by the nightly board's own code.

Your repository already has a row on the board. Its commands, corpora and readings are then written down already:

    python3 tools/tsunagi/ci_run.py --impl-dir /path/to/your/checkout
    python3 tools/tsunagi/ci_run.py --impl-dir /path/to/your/checkout --row <the id of one row>
    python3 tools/tsunagi/ci_run.py rows
    python3 tools/tsunagi/ci_run.py workflow

This runs every cell of your rows on your checkout, with what implementations.json states for them at the commit of
this repository you run: the commands, setups, corpora, readings and scoring of the nightly board, which runs the
commit of your repository it fetched instead. Without --row the rows are those that name your repository (--repo, else
the origin of the checkout). A row that is pinned to one commit is left to the board, unless you name it or your
repository has no other; it then runs on your checkout too, because the checkout is what is under test. Each row
runs in its own copy of the checkout, as each has its own clone on the board. A row that names a control row is read only
when the control passed, so the control runs too, on a clone at the commit pinned for it. rows lists the rows of the
board, and workflow prints the file that does this on every push and pull request of your repository, with nothing in it
to fill in.

One corpus and your own command, with no row on the board:

    python3 tools/tsunagi/ci_run.py list
    python3 tools/tsunagi/ci_run.py --corpus erc8404-rvr-canonical-json-v0 \
        --command "python3 conformance/reader.py {in} {out}" --impl-dir /path/to/your/checkout
    python3 tools/tsunagi/ci_run.py --corpus a2a-card-sign-v01/s0-control \
        --command "python3 verify_cards.py {vectors} {key}" --impl-dir /path/to/your/checkout
    python3 tools/tsunagi/ci_run.py --corpus vate-nenrin-s3-crosswalk-v0 --mode saved \
        --records reference/third_party/nenrin/records --command "python3 crosswalk.py --out {out}" --impl-dir ...

Both write an implementations file for your checkout and run run_board.py on it (--only, --local,
--no-differential, --implementations). The corpus, the referee, the guard that restores the corpora if a run changes
them, and the scoring are therefore the board's own, at the commit of this repository you run. Your command gets the
cases in {in} without their answers and writes its answers to {out}, in the shape the corpus's contract states
(tools/tsunagi/README.md). It runs in --impl-dir, or in --cwd inside it, after --setup if you give one.

A2A Agent Card signatures (a2a-card-sign-v01/...): your command reads the group's cards from {vectors} and the test key
from {key} (this repository's pinned copies) and prints one JSON report on standard output, {"results": [{"id": ...,
"admitted": true|false}]} for a run under one reading, or {"id": ..., "readings": {reading: {"admitted": ...}}} under
several, as tools/tsunagi/README.md states. --readings names the readings your code follows; a group whose verdicts do
not depend on a reading (s0-control) and a group named with its reading take theirs by themselves. --upstream names your
own frozen copy of the group, if you keep one: it is checked byte for byte against this repository's.

The VATE and NENRIN S3 crosswalk (vate-nenrin-s3-crosswalk-v0): your command writes its comparison report to {out};
--mode is saved or rerun, and --records is where your checkout keeps the NENRIN records it compared. Every finding is
compared with this repository's pinned expectations; as agreed in VATE #84, the tool's exit code is recorded but is not
the result, for this corpus and for the A2A groups alike, as on the board.

Exit 0 only when every case reproduces and the command exits 0 (for the two kinds above: when every case reproduces;
for your rows: when every cell passes, as the board says it); 1 when it does not; 2 when the request is wrong or the
board itself could not run. In GitHub Actions it also writes the result to the job summary and to the step outputs
passed, reproduced, of and board_sha256. The reusable workflow .github/workflows/tsunagi-conformance.yml runs it for you.

New questions. The corpora are public, answers included, so a program can be right on them because it knows them. For the
corpora whose cases can be made and not only looked up (fresh_cases.py), every run here also draws a seed, makes cases
from it that did not exist before, and asks your program those too, with the command it has for the corpus:

    --fresh report   (the default) the summary says how many were right and what each wrong one was; the result above and the
                     exit code are what they would be without them
    --fresh fail     a wrong answer, an answer to a case that was not asked, or new cases your program did not read: exit 1.
                     The output passed stays what the corpora say; the new cases have their own, fresh_passed
    --fresh none     none are made
    --fresh-seed HEX the same cases again, from the seed a summary names

They catch a program that holds the published answers and nothing more. They do not catch one that looks around: the seed is
on the command line of run_board.py, which starts your program, and the maker of the cases and this project's readers lie
beside it. So they tell you something about your program, and are no proof to somebody else.

What a pass establishes and what it does not are the same as for a cell of the board: this code, at this commit,
reproduced these cases on this run. Not that the cases cover the specification, nor that the code is correct elsewhere.
Nothing is sent anywhere; the result stays in your CI unless you publish it.
"""
import argparse, hashlib, json, os, re, secrets, shlex, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROW_ID = "under-test"


def board_module():
    """run_board.py beside this file, imported only to read which corpora exist and how each is scored."""
    sys.path.insert(0, HERE)
    import run_board
    return run_board


def corpora(rb):
    """{name: (parse, number of cases)} for every corpus a single row can be scored on, the A2A Agent Card groups and
    the crosswalk included."""
    out = {}
    for name in rb.A2A_CARD_CORPORA:
        cases, _ = rb.load_a2a_card_corpus(name)
        out[name] = ("a2a_card_readings", len(cases))
    for name in rb.CROSSWALK_CORPORA:
        E, _ = rb.load_crosswalk_expected(name)
        out[name] = ("crosswalk_findings", len(E["cases"]))
    for name in rb.REFEREE.CORPORA:
        cases, _ = rb.REFEREE.load_corpus(name, rb.NENRIN)
        out[name] = ("batch_referee", len(cases))
    for name in rb.CANONICAL_CORPORA:
        cases, _ = rb.load_canonical_corpus(name)
        out[name] = ("batch_canonical_referee", len(cases))
    for name in rb.APPROVAL_CORPORA:
        cases, _ = rb.load_approval_corpus(name)
        out[name] = ("batch_approval_referee", len(cases))
    for name in rb.RECEIPT.CORPORA:
        cases, _ = rb.RECEIPT.load(name)
        out[name] = ("batch_receipt_referee", len(cases))
    for name in rb.LOSTACK.CORPORA:
        cases, _ = rb.LOSTACK.load(name)
        out[name] = ("batch_lostack_referee", len(cases))
    for name in rb.PAYMENT.CORPORA:
        cases, _ = rb.PAYMENT.load(name)
        out[name] = ("batch_payment_referee", len(cases))
    for name in rb.V4LAB.CORPORA:
        cases, _ = rb.V4LAB.load(name)
        out[name] = ("batch_v4lab_referee", len(cases))
    for name in rb.TRACE.CORPORA:
        cases, _ = rb.TRACE.load(name)
        out[name] = ("batch_trace_referee", len(cases))
    for name in rb.CLL.CORPORA:
        cases, _ = rb.CLL.load(name)
        out[name] = ("batch_cll_referee", len(cases))
    for name in rb.RECEIPTOS.CORPORA:
        cases, _ = rb.RECEIPTOS.load(name)
        out[name] = ("batch_receiptos_referee", len(cases))
    for name in rb.N3.CORPORA:
        cases, _ = rb.N3.load(name)
        out[name] = ("batch_n3_referee", len(cases))
    for name in rb.AVOW.CORPORA:
        cases, _ = rb.AVOW.load(name)
        out[name] = ("batch_avow_referee", len(cases))
    for name in rb.KVRMREF.CORPORA:
        cases, _ = rb.KVRMREF.load(name)
        out[name] = ("batch_kvrm_reference_referee", len(cases))
    for name in rb.AICATALOG.CORPORA:
        cases, _ = rb.AICATALOG.load(name)
        out[name] = ("batch_ai_catalog_referee", len(cases))
    for name in rb.MHW.CORPORA:   # counted from the pin: the corpus is built from the author's repository only in a run
        out[name] = ("batch_mhw_referee", rb.MHW.CORPORA[name])
    for name in rb.VR.CORPORA:   # counted from the pin, as MHW-0
        out[name] = ("batch_vr_referee", rb.VR.CORPORA[name])
    return out


def card_readings(rb, name, asked):
    """The readings a run on an A2A group is scored under: the one in the group's name, "*" for a group whose verdicts do
    not depend on a reading, else those the caller names, each one the group's copy states. ValueError otherwise."""
    cases, _ = rb.load_a2a_card_corpus(name)
    named = name[name.index("(") + 1:name.rindex(")")] if name.endswith(")") and "(" in name else None
    known = sorted({r for c in cases.values() for r in c["accept_under"] + c["reject_under"]})
    single = all(rb.a2a_card_want(c, "*") is not None for c in cases.values())
    if named:
        if asked and asked != [named]:
            raise ValueError("%s is scored under %s only" % (name, named))
        return [named]
    if not asked:
        if single:
            return ["*"]
        raise ValueError("%s needs --readings: the readings your code follows, among %s" % (name, ", ".join(known)))
    bad = [r for r in asked if r not in known]
    if bad:
        raise ValueError("%s states no reading %s; it states %s" % (name, ", ".join(bad), ", ".join(known)))
    return asked


def command_argv(command, kind="batch"):
    """The command as an argument list for the board: {in} and {out} (or the board's own @in and @out) where the files
    go, and {board} for the board's tools/tsunagi directory at the pinned commit, where its adapters are (for example
    {board}/adapters/receipt_dir_batch.py), and {impl} for your checkout's root. For an A2A group (kind "card:<group dir>"), {vectors} and {key} are this
    repository's copy of the group and its test key, and the report goes to standard output; for the crosswalk
    ("crosswalk"), {out} is where the comparison report goes. No shell is involved; the string is split the way a POSIX
    shell would split it, without expanding anything."""
    argv = shlex.split(command)
    if not argv:
        raise ValueError("the command is empty")
    if kind.startswith("card:"):
        d = "@hs/workers/a2a-card-sign/interop-matrix/vectors/a2a-card-sign-v01"
        argv = [a.replace("{vectors}", d + "/" + kind[5:]).replace("{key}", d + "/testkey_jwks.json").replace("{board}", "@board")
                .replace("{impl}", "@impl") for a in argv]
        if any("{in}" in a or "{out}" in a for a in argv):
            raise ValueError("an A2A group's command reads {vectors} and {key} and prints its report; it takes no {in} or {out}")
        return argv
    argv = [a.replace("{in}", "@in").replace("{out}", "@out").replace("{board}", "@board").replace("{impl}", "@impl") for a in argv]
    if kind == "crosswalk":
        if not any("@out" in a for a in argv):
            raise ValueError("the crosswalk's command must name its comparison report with {out}")
        return argv
    if not any("@in" in a for a in argv) or not any("@out" in a for a in argv):
        raise ValueError("the command must name the input file with {in} and the output file with {out}")
    return argv


def _inside(rel):
    """A path under the checkout, as the board writes it (@impl/...); ValueError for one that leaves it."""
    rel = (rel or "").strip("/")
    if rel in ("", "."):
        return "@impl"
    if os.path.isabs(rel) or ".." in rel.split("/"):
        raise ValueError("%s is not a path inside your checkout" % rel)
    return "@impl/" + rel


def build_row(corpus, kind, total, argv, setup=None, cwd=None, author=None, repo=None, language=None,
              readings=None, upstream=None, mode=None, records=None):
    run = {"corpus": corpus, "cwd": _inside(cwd), "cmd": argv, "parse": kind, "total": total}
    if kind == "a2a_card_readings":
        run["readings"] = list(readings)
        if upstream:
            run["upstream"] = _inside(upstream)
    if kind == "crosswalk_findings":
        run["mode"] = mode
        if records:
            run["records"] = _inside(records)
    if setup:
        run["setup"] = [x.replace("{board}", "@board").replace("{impl}", "@impl") for x in shlex.split(setup)]   # as in the command
    return {"id": ROW_ID, "ours": False, "author": author or "the repository under test", "repo": repo or None,
            "language": language or None, "license": None, "runs": [run]}


def _summary_lines(corpus, row, impl, board):
    res = ("**pass**" if row.get("passed") else "**not a pass**")
    lines = ["### TSUNAGI: %s" % corpus, "",
             "| | |", "|---|---|",
             "| result | %s: %s of %s cases reproduced, scored by the board's referee |" % (res, row.get("reproduced", 0), row.get("expected_total")),
             "| your command exited | %s |" % row.get("exit", "did not run"),
             "| your commit | `%s` |" % (impl.get("commit") or "not recorded"),
             "| corpus and referee | %s |" % _board_commit(board),
             "| board.json sha256 | `%s` |" % board.get("board_sha256"), ""]
    return lines + _what_went_wrong(row) + ["", LIMITS]


LIMITS = ("A pass shows that this code, at this commit, reproduced these cases on this run. It does not show that the "
          "cases cover the specification, or that the code is correct beyond them.")


def _board_commit(board):
    """Whose corpora and referee these were: this repository's commit, and the commit that HORIZON SHIELD's own vectors
    were fetched at (hs_pin.json)."""
    pin = json.load(open(os.path.join(HERE, "hs_pin.json"), encoding="utf-8"))["commit"]
    return "ogasurfproject-jpg/tsunagi at `%s`, with the vectors of ogasurfproject-jpg/horizon-shield at `%s`" % (
        board.get("repository_commit") or "not a git checkout", pin)


def _what_went_wrong(row):
    """The lines that say why one cell is not a pass; none for a cell that passed without a word."""
    lines = []
    if row.get("status") == "not_run":
        lines.append("Not run: %s" % row.get("reason"))
    bad = [(k, v) for k, v in (row.get("per_vector") or {}).items() if not v.get("ok")]
    if bad:
        lines += ["Cases not reproduced (first 20):", ""]
        for k, v in bad[:20]:
            lines.append("- `%s`: want %s, got %s%s" % (k, v.get("want"), v.get("result"), (" (%s)" % v["problem"]) if v.get("problem") else ""))
    if row.get("problem"):
        lines += ["", "Problem: %s" % row["problem"]]
    if row.get("stderr_tail"):
        lines += ["", "End of your command's output (stderr, then stdout, where it wrote both):", "", "```", row["stderr_tail"],
                  "```"]
    return lines


def _rows_summary_lines(ids, board, pins, left, controls=()):
    """The summary of a run of whole rows: one line for each cell, then what went wrong in the cells that did not pass, and
    in a control row that did not. A control row's own cells are not counted: it is not what is under test."""
    cells = [r for r in board["runs"] if r.get("implementation") in ids]
    ok = [r for r in cells if r.get("passed")]
    heads = board.get("implementations") or {}
    lines = ["### TSUNAGI: every cell of %s" % ", ".join(ids), "",
             "| | |", "|---|---|",
             "| result | %s: %d of %d cells, %d of %d cases reproduced |"
             % ("**pass**" if len(ok) == len(cells) else "**not a pass**", len(ok), len(cells),
                sum(r.get("reproduced") or 0 for r in cells), sum(r.get("expected_total") or 0 for r in cells)),
             "| your commit | `%s` |" % ((heads.get(ids[0]) or {}).get("commit") or "not recorded"),
             "| commands, corpora and referee | %s |" % _board_commit(board),
             "| board.json sha256 | `%s` |" % board.get("board_sha256"), "",
             "| row | corpus | result | cases | scored by | your command exited |", "|---|---|---|---|---|---|"]
    for r in cells:
        name = r["corpus"] + (", %s" % r["mode"] if r.get("mode_declared") else "")
        if r.get("readings") and r["readings"] != ["*"]:
            name += ", under " + " and ".join(r["readings"])
        lines.append("| %s | %s | %s | %s of %s | %s | %s |" % (
            r["implementation"], name, "pass" if r.get("passed") else "**not run**" if r.get("status") == "not_run" else "**not a pass**",
            r.get("reproduced") or 0, r.get("expected_total"),
            "the board" if r.get("scored_by") == "board" else "your own run's report", r.get("exit", "did not run")))
    for i in ids:
        if pins.get(i):
            lines += ["", "The nightly board runs %s at the commit `%s` pinned in the row; this run is your checkout." % (i, pins[i])]
    ctl = [r for r in board["runs"] if r.get("implementation") in controls]
    for c in controls:
        lines += ["", "Control row %s, the same program and inputs at the commit `%s` pinned for it, ran beside yours: %s."
                  % (c, pins.get(c), "pass" if ctl and all(r.get("passed") for r in ctl if r["implementation"] == c) else "**not a pass**")]
    if left:
        lines += ["", "Left to the nightly board, which runs them at the commit pinned in the row: %s. To run one here, name it." % ", ".join(left)]
    for r in cells + ctl:
        if not r.get("passed"):
            lines += ["", "#### %s, %s" % (r["implementation"], r["corpus"]), ""] + _what_went_wrong(r)
    return lines + ["", LIMITS]


def registry(path=""):
    return json.load(open(path or os.path.join(HERE, "implementations.json"), encoding="utf-8"))


def repo_key(url):
    """owner/name in lower case, as GitHub compares them, from the address of a repository there; None for another."""
    m = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", (url or "").strip())
    return m.group(1).lower() if m else None


def rows_of(spec, repo):
    """(the ids of the rows that name this repository, those left to the board). A row pinned to one commit is left to
    the board, unless the repository has no other."""
    key = repo_key(repo)
    mine = [i for i in spec["implementations"] if key and repo_key(i.get("repo")) == key]
    free = [i["id"] for i in mine if not i.get("pin")]
    return (free, [i["id"] for i in mine if i.get("pin")]) if free else ([i["id"] for i in mine], [])


def controls_of(spec, ids):
    """The control rows these rows name ("control" in the registry) and are not themselves. The board reads such a row only
    when its control passed (run_board.py, control_gate), so a run of the row without the control would say nothing."""
    known = {i["id"]: i for i in spec["implementations"]}
    return sorted({known[i]["control"] for i in ids if known[i].get("control")} - set(ids))


def rows_spec(spec, ids):
    """What run_board.py needs to run these rows of the registry on a checkout. A row keeps its id, runs and readings and
    loses its pin: the checkout is what is under test. Its control row comes along with its pin, to be cloned at that
    commit and run, and a row whose vectors one of these reads (@vectors:<corpus>) comes along to be cloned for its files.
    KeyError, with the id, when the registry has no such row."""
    known = {i["id"]: i for i in spec["implementations"]}
    rows = [{k: v for k, v in known[i].items() if k != "pin"} for i in ids] + [known[c] for c in controls_of(spec, ids)]
    said = json.dumps([r["runs"] for r in rows])
    more = [i for i in spec["implementations"]
            if i not in rows and i["id"] not in ids and any(r.get("vectors") and "@vectors:" + r["corpus"] in said for r in i["runs"])]
    return {"schema": spec["schema"], "implementations": rows + more, "pairs": []}


WORKFLOW = """\
# The cells of our row on the TSUNAGI board, on every push and pull request here, with the board's own commands, corpora
# and scoring: https://github.com/ogasurfproject-jpg/tsunagi/blob/main/ops/tsunagi/BOARD.md
# The job fails when one of them no longer passes. It reads no secret and sends nothing anywhere; the result is in the
# job summary. What it runs is what tools/tsunagi/implementations.json states for %s at the commit below.
name: tsunagi
on: [push, pull_request, workflow_dispatch]
permissions:
  contents: read
jobs:
  tsunagi:
    uses: ogasurfproject-jpg/tsunagi/.github/workflows/tsunagi-conformance.yml@%s
"""


def workflow_file(commit, rid=""):
    """The file that runs a repository's rows in its own CI, pinned to one commit of this repository. Nothing is left to
    fill in: without a row it runs the rows that name the repository it is in."""
    return WORKFLOW % (rid or "this repository", commit) + ("    with:\n      row: %s\n" % rid if rid else "")


def print_setup_log(path):
    """All that a failed setup printed (run_board.py --setup-log), in the job's log, where the summary keeps only its end
    and its first error line. Its lines are in plain() form already; in GitHub Actions they are printed between
    stop-commands markers with a token made here, so no line of it is read as a workflow command."""
    if not os.path.exists(path):
        return
    text = open(path, encoding="utf-8", errors="replace").read()
    token = secrets.token_hex(16) if os.environ.get("GITHUB_ACTIONS") == "true" else None
    if token:
        print("::stop-commands::%s" % token)
    print(text, end="" if text.endswith("\n") else "\n")
    if token:
        print("::%s::" % token)
    sys.stdout.flush()


def _outputs(passed, reproduced, of, board, lines, new=(0, 0, "", True)):
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8", newline="\n") as f:
            f.write("passed=%s\nreproduced=%s\nof=%s\nboard_sha256=%s\n"
                    % ("true" if passed else "false", reproduced, of, board.get("board_sha256")))
            f.write("fresh_right=%s\nfresh_of=%s\nfresh_seed=%s\nfresh_passed=%s\n"
                    % (new[:3] + ("true" if new[3] else "false",) if new[2] else ("", "", "", "")))


def _in_ticks(s):
    """Text between backticks in the summary: on one line, and with no backtick of its own."""
    return " ".join(str(s).replace("`", "'").split())


def _shell_word(s):
    """One argument as a shell reads it back, on one line: a control character is written out, as bash's $'...' has it."""
    if s.isprintable():
        return shlex.quote(s)
    return "$'%s'" % "".join("\\" + c if c in "\\'" else c if c.isprintable() else ("\\x%02x" if ord(c) < 128 else "\\U%08x") % ord(c) for c in s)


def _again(o, ids, seed):
    """The lines that make this run's new cases again and ask them: every argument that says what runs, and which maker of
    cases it was. The command is one line in a block of its own, so nothing in it ends the block."""
    words = ["python3", "tools/tsunagi/ci_run.py", "--impl-dir", "<your checkout>"]
    for k, v in ((("row", ",".join(ids)), ("implementations", o.implementations)) if ids else
                 [(k, getattr(o, k)) for k in ("corpus", "command", "setup", "cwd", "readings", "upstream", "mode", "records")]):
        if v and (k, v) != ("cwd", "."):
            words += ["--" + k, _shell_word(v)]
    cmd = " ".join(words + ["--fresh-seed", seed])
    with open(os.path.join(HERE, "fresh_cases.py"), "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    return ["", "The same cases again, with the same maker of cases (`tools/tsunagi/fresh_cases.py`, sha256 `%s`):" % sha, "", "```", cmd, "```"]


def new_questions(board, ids, seed, how, again):
    """(the summary's lines, answers right, answers asked for, seed or "", all well): what the rows under test answered on the cases
    made from this run's seed. No lines when none of their corpora has such cases."""
    asked = [(c, r, i) for i in ids for c in (((board.get("differential") or {}).get("fresh")) or {"corpora": []})["corpora"]
             for r in [r for r in c["rows"] if r["implementation"] == i] + ([None] if i in c["skipped"] else [])]
    if not asked:
        return [], 0, 0, "", True
    right, of = sum(r["right"] for _, r, _ in asked if r), sum(c["cases"] for c, _, _ in asked)
    lines = ["", "### New questions", "",
             "%d cases that did not exist before this run, made for it from a seed drawn here: **%d of %d answers right**." % (
                 sum(c["cases"] for c in {c["corpus"]: c for c, _, _ in asked}.values()), right, of)]
    if len(asked) > 1 or not asked[0][1]:
        lines += ["", "| row | corpus | new cases | right |", "|---|---|---|---|"]
    for c, r, i in asked if lines[-1].startswith("|") else []:
        lines.append("| %s | %s | %d | %s |" % (i, c["corpus"], c["cases"], "%d%s" % (
            r["right"], ", and %d answers to cases not asked" % r["extra"] if r.get("extra") else "") if r
            else "not read: %s" % _in_ticks(c["skipped"][i]).replace("|", "/")))
    for c, r, i in asked:
        if r and r["wrong"]:
            lines += ["", "Wrong on %s (%s):" % (c["corpus"], i) if len(ids) > 1 else "Wrong on %s:" % c["corpus"], ""]
            lines += ["- `%s`, %s: want `%s`, got `%s`" % (
                _in_ticks(w["case"]), _in_ticks(w["what"]), _in_ticks(w["want"]), _in_ticks(w["got"])) for w in r["wrong"]]
            more = r["of"] - r["right"] - len(r["wrong"])
            if more:
                lines.append("- and %d more" % more)
    lines += again
    well = right == of and not any(r.get("extra") for _, r, _ in asked if r)
    if not well:
        lines += ["", "A wrong answer means that your program and this project's maker of the case read a rule differently there. "
                  "Either can be the one that is wrong: https://github.com/ogasurfproject-jpg/tsunagi/issues. "
                  + ("This run was asked to fail on it." if how == "fail" else "It does not change the result above, and this run does not fail on it.")]
    return lines, right, of, seed, well


def run_rows(spec, dirs, out, controls=(), seed=""):
    """run_board.py on the rows of spec that dirs gives a checkout ({id: directory}), and on the control rows, which it
    clones itself: board.json, or None when the board could not run, which is then on stderr."""
    os.makedirs(out, exist_ok=True)
    spec_path = os.path.join(out, "implementations-under-test.json")
    with open(spec_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, indent=2)
    setup_log = os.path.join(out, "setup-output.txt")
    if os.path.lexists(setup_log):
        os.remove(setup_log)
    p = subprocess.run([sys.executable, os.path.join(HERE, "run_board.py"), "--out", out, "--only", ",".join(list(dirs) + list(controls))]
                       + [x for i, d in dirs.items() for x in ("--local", i + "=" + d)]
                       + ["--no-differential", "--implementations", spec_path, "--setup-log", setup_log]
                       + (["--fresh-seed", seed] if seed else []),
                       capture_output=True, text=True, encoding="utf-8")
    print_setup_log(setup_log)
    if p.returncode != 0:
        print("the board could not run (exit %d):\n%s" % (p.returncode, (p.stderr or p.stdout)[-2000:]), file=sys.stderr)
        return None
    return json.load(open(os.path.join(out, "board.json"), encoding="utf-8"))


def main_rows(o):
    """Every cell of the rows this repository has on the board, or of the row --row names, on this checkout."""
    said = [n for n in ("corpus", "command", "setup", "readings", "upstream", "mode", "records") if getattr(o, n)]
    if o.cwd.strip("/") not in ("", "."):
        said.append("cwd")
    if said:
        print("a row's commands, corpora, readings and directories are those of the board's registry; leave out --%s"
              % ", --".join(said), file=sys.stderr)
        return 2
    impl = os.path.abspath(o.impl_dir)
    if not os.path.isdir(impl):
        print("--impl-dir %s is not a directory" % impl, file=sys.stderr)
        return 2
    spec, left = registry(o.implementations), []
    known = {i["id"]: i for i in spec["implementations"]}
    if o.row:
        ids = [x.strip() for x in o.row.split(",") if x.strip()]
        no = [i for i in ids if i not in known]
        if no or not ids or len(set(ids)) != len(ids):
            print("no row %s on the board at this commit, or one named twice. The rows: %s" % (
                ", ".join(no) or repr(o.row), ", ".join(sorted(i for i in known if known[i].get("repo")))), file=sys.stderr)
            return 2
    else:
        repo = o.repo
        if not repo:
            g = subprocess.run(["git", "-C", impl, "remote", "get-url", "origin"], capture_output=True, text=True, encoding="utf-8")
            repo = g.stdout.strip() if g.returncode == 0 else ""
        ids, left = rows_of(spec, repo)
        if not ids:
            print("no row on the board names %s at this commit, so nothing ran. Name a row (--row, in the workflow row:), as a "
                  "fork must; or give a corpus and your command (--corpus and --command); or add a row: "
                  "https://github.com/ogasurfproject-jpg/tsunagi/blob/main/tools/tsunagi/README.md#join"
                  % (repo or "this checkout, whose repository is not known (--repo)"), file=sys.stderr)
            return 2
    only, controls = rows_spec(spec, ids), controls_of(spec, ids)
    print("What runs, from tools/tsunagi/implementations.json (@impl is your checkout, @board this repository's")
    print("tools/tsunagi, @hs the files fetched at the commit in hs_pin.json, @in and @out the cases and the answers):")
    for i in only["implementations"][:len(ids) + len(controls)]:
        for r in i["runs"]:
            print("  %s, %s, in %s%s" % (i["id"], r["corpus"], r["cwd"], " (the control: a clone at %s)" % i["pin"] if i["id"] in controls else ""))
            for k, name in (("setup", "setup"), ("cmd", "run")):
                if r.get(k):
                    print("    %s: %s" % (name, " ".join(shlex.quote(x) for x in r[k]).replace("\n", "\\n")))
    sys.stdout.flush()
    with tempfile.TemporaryDirectory(prefix="tsunagi-rows-") as t:
        dirs = {}
        for n, i in enumerate(ids):   # no row's setup is another's starting point, and none writes into your checkout
            dirs[i] = os.path.join(t, str(n), os.path.basename(impl) or "impl")
            shutil.copytree(impl, dirs[i], symlinks=True)
        board = run_rows(only, dirs, os.path.abspath(o.out or tempfile.mkdtemp(prefix="tsunagi-ci-")), controls, o.seed)
    if board is None:
        return 2
    cells = [r for r in board.get("runs", []) if r.get("implementation") in ids]
    want = sum(len(known[i]["runs"]) for i in ids)
    if len(cells) != want or not want:
        print("the board wrote %d cells for these rows, expected %d" % (len(cells), want), file=sys.stderr)
        return 2
    lines = _rows_summary_lines(ids, board, {i: known[i].get("pin") for i in ids + controls}, [i for i in left if i not in controls], controls)
    more, right, of, seed, well = new_questions(board, ids, o.seed, o.fresh, _again(o, ids, o.seed))
    lines += more
    print("\n".join(lines))
    passed = all(r.get("passed") for r in cells)
    _outputs(passed, sum(r.get("reproduced") or 0 for r in cells), sum(r.get("expected_total") or 0 for r in cells), board, lines, (right, of, seed, well))
    return 0 if passed and (well or o.fresh != "fail") else 1


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["rows"]:
        for i in registry()["implementations"]:
            if i.get("repo"):
                print("%-52s %2d cells  %s%s" % (i["id"], len(i["runs"]), i["repo"], "  pinned" if i.get("pin") else ""))
        return 0
    if a[:1] == ["workflow"]:
        rid = a[1] if len(a) > 1 else ""
        if len(a) > 2 or (rid and rid not in {i["id"] for i in registry()["implementations"]}):
            print("ci_run.py workflow, or ci_run.py workflow <the id of one row>; ci_run.py rows lists them", file=sys.stderr)
            return 2
        g = subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8")
        print(workflow_file(g.stdout.strip() if g.returncode == 0 else "<full commit sha>", rid), end="")
        return 0
    if a[:1] == ["list"]:
        known = corpora(board_module())
        for name in sorted(known):
            print("%-40s %3d cases  (%s)" % (name, known[name][1], known[name][0]))
        return 0
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--row", default="", help="the id of a row of the board (ci_run.py rows): run every cell of it on your checkout "
                                              "(default, without --corpus: the rows that name your repository)")
    ap.add_argument("--corpus", default="")
    ap.add_argument("--command", default="", help='your command, with {in} and {out}, for example "python3 reader.py {in} {out}"')
    ap.add_argument("--impl-dir", required=True, help="your checkout")
    ap.add_argument("--cwd", default="", help="where to run the command, relative to --impl-dir (default: --impl-dir)")
    ap.add_argument("--setup", default="", help="a command to run first in the same directory, for example to install dependencies")
    ap.add_argument("--author", default="")
    ap.add_argument("--repo", default="", help="your repository's address (default, for your rows: the origin of --impl-dir)")
    ap.add_argument("--language", default="")
    ap.add_argument("--out", default="", help="where run_board.py writes board.json and BOARD.md (default: a temporary directory)")
    ap.add_argument("--readings", default="", help="A2A groups: the readings your code follows, comma separated")
    ap.add_argument("--upstream", default="", help="A2A groups: your own frozen copy of the group, relative to --impl-dir")
    ap.add_argument("--mode", default="", help="the crosswalk: saved or rerun")
    ap.add_argument("--records", default="", help="the crosswalk: the NENRIN records your checkout compared, relative to --impl-dir")
    ap.add_argument("--fresh", default="report", choices=("report", "fail", "none"),
                    help="new cases made for this run, where the corpus allows: say how they went (default), fail on a wrong answer, or make none")
    ap.add_argument("--fresh-seed", default="", metavar="HEX", help="make the new cases from this seed, the one a summary names (default: one drawn here)")
    ap.add_argument("--implementations", default="", help="your rows: read them from this file (default: the registry beside this script)")
    o = ap.parse_args(a)
    if o.fresh_seed and (o.fresh == "none" or not re.fullmatch("[0-9a-f]{64}", o.fresh_seed)):
        print("--fresh-seed: 64 lowercase hex digits, and not with --fresh none", file=sys.stderr)
        return 2
    o.seed = "" if o.fresh == "none" else o.fresh_seed or secrets.token_hex(32)
    if o.row or not (o.corpus or o.command):
        return main_rows(o)
    if not (o.corpus and o.command):
        print("--corpus and --command go together (ci_run.py list names the corpora); without both, the rows that name your "
              "repository run", file=sys.stderr)
        return 2
    rb = board_module()
    known = corpora(rb)
    if o.corpus not in known:
        print("unknown corpus %r. Corpora a single row can be scored on: %s" % (o.corpus, ", ".join(sorted(known))), file=sys.stderr)
        return 2
    kind, total = known[o.corpus]
    readings = None
    try:
        if kind == "a2a_card_readings":
            readings = card_readings(rb, o.corpus, [r.strip() for r in o.readings.split(",") if r.strip()])
            cmd = command_argv(o.command, "card:" + rb.A2A_CARD_CORPORA[o.corpus][0])
            if "{vectors}" not in o.command and not o.upstream:
                raise ValueError("the command must read this repository's copy of the group ({vectors}), or name your own "
                                 "frozen copy with --upstream so the board can check it byte for byte")
        elif kind == "crosswalk_findings":
            if o.mode not in ("saved", "rerun"):
                raise ValueError("the crosswalk needs --mode saved or --mode rerun")
            if not o.records:
                raise ValueError("the crosswalk needs --records: where your checkout keeps the NENRIN records it compared")
            cmd = command_argv(o.command, "crosswalk")
        else:
            if o.readings or o.upstream or o.mode or o.records:
                raise ValueError("--readings, --upstream, --mode and --records are for the A2A groups and the crosswalk only")
            cmd = command_argv(o.command)
        _inside(o.cwd); _inside(o.upstream); _inside(o.records)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    impl = os.path.abspath(o.impl_dir)
    if not os.path.isdir(impl):
        print("--impl-dir %s is not a directory" % impl, file=sys.stderr)
        return 2
    row = build_row(o.corpus, kind, total, cmd, o.setup or None, o.cwd, o.author, o.repo, o.language,
                    readings, o.upstream or None, o.mode or None, o.records or None)
    board = run_rows({"schema": "hs-tsunagi-implementations-v1", "implementations": [row], "pairs": []}, {ROW_ID: impl},
                     os.path.abspath(o.out or tempfile.mkdtemp(prefix="tsunagi-ci-")), (), o.seed)
    if board is None:
        return 2
    runs = [r for r in board.get("runs", []) if r.get("implementation") == ROW_ID]
    if len(runs) != 1:
        print("the board wrote %d rows for this run, expected 1" % len(runs), file=sys.stderr)
        return 2
    r = runs[0]
    impl_head = (board.get("implementations") or {}).get(ROW_ID) or {}
    more, right, of, seed, well = new_questions(board, [ROW_ID], o.seed, o.fresh, _again(o, [], o.seed))
    lines = _summary_lines(o.corpus, r, impl_head, board) + more
    print("\n".join(lines))
    passed = bool(r.get("passed"))
    _outputs(passed, r.get("reproduced", 0), r.get("expected_total"), board, lines, (right, of, seed, well))
    return 0 if passed and (well or o.fresh != "fail") else 1


if __name__ == "__main__":
    sys.exit(main())
