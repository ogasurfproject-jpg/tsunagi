#!/usr/bin/env python3
"""The GitHub Action beside this file (action.yml), in Python: is each card in common form? action_check.mjs is the same
in JavaScript, for a runner without Python 3.9.

Reads the environment, not arguments: CF_CARDS, one path a line; CF_GUARD, true or false. Writes one line a reason
(an error annotation with the card and the place), the job summary, a JSON report in RUNNER_TEMP and the outputs result
and report. Exit 0 when every card is in common form, 1 when one is not or cannot be read, 2 when the inputs are wrong.

What a card holds is not trusted: every piece of it that is printed has its line breaks, its % and its :: made harmless
first, so that no text in a card can become a workflow command. The words are common_form.py's own (because).
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SHOWN = 100   # reasons printed per card; the report holds them all


def _load():
    spec = importlib.util.spec_from_file_location("common_form", os.path.join(HERE, "common_form.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cf = _load()


def data(s):
    """Text after the :: of a workflow command."""
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A").replace("::", ": :")


def prop(s):
    """A value inside the command, such as file=."""
    return data(s).replace(":", "%3A").replace(",", "%2C")


def md(s):
    """Text inside a cell of the summary's table."""
    for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "&#124;"), ("`", "&#96;"), ("[", "&#91;"),
                 ("]", "&#93;"), ("\r", " "), ("\n", " ")):
        s = s.replace(a, b)
    return s


def place(path):
    return json.dumps(path or "/", ensure_ascii=False)


def check(name, guard):
    try:
        with open(name, "rb") as f:
            raw = f.read(cf.MAX_BYTES + 1)
        bad = cf.findings(raw, guard=guard)
    except (OSError, cf.Unreadable) as e:
        return {"card": name, "result": "unreadable", "findings": [], "unreadable": str(e) or type(e).__name__}
    return {"card": name, "result": "not-common-form" if bad else "common-form", "findings": [list(x) for x in bad]}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    names = [x.strip() for x in os.environ.get("CF_CARDS", "").splitlines() if x.strip()]
    guard = os.environ.get("CF_GUARD", "false").strip()
    if guard not in ("true", "false"):
        print("::error title=A2A common form::guard is true or false, not %s" % data(guard))
        return 2
    if not names:
        print("::error title=A2A common form::no card was given: card takes one path a line")
        return 2
    cards = [check(x, guard == "true") for x in names]
    count = {k: sum(c["result"] == k for c in cards) for k in ("common-form", "not-common-form", "unreadable")}
    result = ("unreadable" if count["unreadable"] else "not-common-form" if count["not-common-form"] else "common-form")
    rows = []
    for c in cards:
        if c["result"] == "unreadable":
            print("::error file=%s,title=A2A card unreadable::unreadable: %s" % (prop(c["card"]), data(c["unreadable"])))
            rows.append("| <code>%s</code> | unreadable | | %s |" % (md(c["card"]), md(c["unreadable"])))
        elif c["result"] == "common-form":
            print("common form: %s" % data(c["card"]))
            rows.append("| <code>%s</code> | common form | | |" % md(c["card"]))
        for path, why in c["findings"][:SHOWN]:
            text = "%s %s: %s" % (place(path), why, cf.because(path, why))
            print("::error file=%s,title=Not in A2A common form::%s" % (prop(c["card"]), data(text)))
            rows.append("| <code>%s</code> | not common form | <code>%s</code> | %s: %s |" % (md(c["card"]), md(place(path)),
                                                                                         why, md(cf.because(path, why))))
        if len(c["findings"]) > SHOWN:
            more = len(c["findings"]) - SHOWN
            print("::error file=%s,title=Not in A2A common form::and %d more reasons, all in the report" % (prop(c["card"]), more))
            rows.append("| <code>%s</code> | | | and %d more reasons, all in the report |" % (md(c["card"]), more))
    line = "%d cards: %d in common form, %d not, %d unreadable%s" % (
        len(cards), count["common-form"], count["not-common-form"], count["unreadable"], " (guard)" if guard == "true" else "")
    print(line)
    fd, report = tempfile.mkstemp(prefix="common-form-", suffix=".json", dir=os.environ.get("RUNNER_TEMP") or None)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"guard": guard == "true", "result": result, "cards": cards}, f, ensure_ascii=False, indent=1)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8", newline="\n") as f:
            f.write("## A2A common form\n\n%s\n\n| card | result | place | reason |\n|---|---|---|---|\n%s\n\n" % (line, "\n".join(rows)))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8", newline="\n") as f:
            f.write("result=%s\nreport=%s\n" % (result, report.replace("\r", "").replace("\n", "")))
    return 0 if result == "common-form" else 1


if __name__ == "__main__":
    sys.exit(main())
