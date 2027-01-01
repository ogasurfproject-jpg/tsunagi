#!/usr/bin/env python3
"""The 14 cases of NFAI Engineering's review handoff fixture beside the readers of order-withdrawn-v0 and order-late-arrival-v0.

The fixture is by NFAI Engineering (Mayak, GitHub fed8eb-arch), who posted it on 2026-12-28 in aaif/wg-agentic-commerce#17 and
agreed to this comparison there. Neither their file nor any of its code is in this repository. ROWS and rule() are our own
writing of it, made after we had read their code, so a match with their 14 results is no independent confirmation of them.

    python3 tools/order_late_arrival/compare_nfai_handoff.py           print the comparison
    python3 tools/order_late_arrival/compare_nfai_handoff.py --check   and exit 1 unless compare_nfai_handoff.md holds its table

What the comparison says, and what it does not, stands in compare_nfai_handoff.md.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_corpus as B  # noqa: E402
import reader  # noqa: E402

# Minutes are relative. ack: the handover the new holder has acknowledged. matching: the attempt and its terms are the original
# ones. read: the right to read. A grant names a subject and an end.
BASE = {"at": 31, "due": 15, "next_due": 40, "current": "B-2", "ack": "B-2", "matching": True, "subject": "B", "read": True,
        "grant": None, "outcome": "UNKNOWN", "action": "read"}


def send(outcome="UNKNOWN", subject="B", end=45):
    return {"action": "send", "outcome": outcome, "grant": {"subject": subject, "end": end}}


HANDOVER, READING, GRANT = "handover or binding", "right to read", "the grant itself"
# their name for the row, what differs from BASE, their two answers, why it has no place in our readers (None: it has one)
ROWS = (
    ("pending handoff", {"ack": None}, "HOLD", True, HANDOVER),
    ("accepted review", {}, "READ_ONLY", True, READING),
    ("expired old grant", send(subject="A", end=20), "HOLD", True, GRANT),
    ("new grant nonfinal none", send("NONE_NONFINAL"), "HOLD", True, None),
    ("final absence no grant", {"action": "send", "outcome": "NONE_FINAL"}, "HOLD", True, GRANT),
    ("final absence fresh grant", send("NONE_FINAL"), "NEW_ELIGIBLE", True, None),
    ("unknown fresh grant", send(), "HOLD", True, None),
    ("receipt read", {"outcome": "SETTLED"}, "READ_ONLY", True, READING),
    ("read unauthorized", {"read": False}, "HOLD", True, READING),
    ("stale assignment ACK", {"ack": "B-1"}, "HOLD", True, HANDOVER),
    ("wrong attempt", {"matching": False}, "HOLD", True, HANDOVER),
    ("not yet overdue", {"at": 14}, "READ_ONLY", False, READING),
    ("expired current subject grant", send("NONE_FINAL", end=30), "HOLD", True, GRANT),
    ("fresh wrong subject grant", send("NONE_FINAL", subject="A"), "HOLD", True, GRANT),
)
# The three rows with a good grant as cases of order-late-arrival-v0: one request that timed out and names its end.
MAPPED = {
    "new grant nonfinal none": B.agent("stands", [("timeout", B.UNTIL)], [B.lookup("none", B.EARLY)]),
    "final absence fresh grant": B.agent("stands", [("timeout", B.UNTIL)], [B.lookup("none", B.LATE)]),
    "unknown fresh grant": B.agent("stands", [("timeout", B.UNTIL)], []),
}


def rule(x):
    ok = x["ack"] == x["current"] and x["matching"]
    if x["action"] == "read":
        ok, answer = ok and x["read"], "READ_ONLY"
    else:
        g = x["grant"]
        ok = ok and g is not None and g["subject"] == x["subject"] and x["at"] < g["end"] and x["outcome"] == "NONE_FINAL"
        answer = "NEW_ELIGIBLE"
    return (answer if ok else "HOLD"), x["at"] > x["due"]


def javascript(cases):
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            json.dump([{"name": k, "case": v} for k, v in cases.items()], f)
        subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], check=True)
        with open(dst, encoding="utf-8") as f:
            return json.load(f)


def compare():
    """(the lines of the table, what is wrong)"""
    wrong, js = [], javascript(MAPPED)
    known = {json.dumps(case, sort_keys=True): cid for cid, _, case, _ in B.cases()}
    lines = ["| their row | their answer | overdue | `order-late-arrival-v0` | the same case there |", "|---|---|---|---|---|"]
    for name, change, answer, overdue, why in ROWS:
        if rule({**BASE, **change}) != (answer, overdue):
            wrong.append("our writing of the rule gives another answer: " + name)
        ours, same = "not mapped: " + why if why else None, ""
        if (why is None) != (name in MAPPED):
            wrong.append("mapped and not mapped at once: " + name)
        elif why is None:
            got = reader.read(MAPPED[name])
            if got != js[name]:
                wrong.append("the two readers of this project part: " + name)
            if (got["next"] == "new_order") != (answer == "NEW_ELIGIBLE"):
                wrong.append("a new order in one and not in the other: " + name)
            ours, same = "`%s`, `%s`" % (got["outcome"], got["next"]), known.get(json.dumps(MAPPED[name], sort_keys=True), "none")
        lines.append("| %s | `%s` | %s | %s | %s |" % (name, answer, "yes" if overdue else "no", ours, same))
    return lines, wrong


def main(argv):
    lines, wrong = compare()
    print("\n".join(lines))
    if argv == ["--check"]:
        with open(os.path.join(HERE, "compare_nfai_handoff.md"), encoding="utf-8") as f:
            if "\n".join(lines) + "\n" not in f.read():
                wrong.append("compare_nfai_handoff.md does not hold this table")
    elif argv:
        print("usage: compare_nfai_handoff.py [--check]", file=sys.stderr)
        return 2
    for w in wrong:
        print("WRONG " + w, file=sys.stderr)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
