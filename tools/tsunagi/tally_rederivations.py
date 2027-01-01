#!/usr/bin/env python3
"""Tally outside re-derivations of the board under the dispute rules (spec: REDERIVATION_RULES.md).

Input rows are re-derivations whose signing certificate has already been checked by the
keep job. This module only applies the counting rules, so that one person, on one night,
cannot move the board. Standard library only; no network.

Usage: tally_rederivations.py input.json > tally.json
"""
import datetime
import json
import sys

SELF_OWNER = "ogasurfproject-jpg"
ESTABLISH_NIGHTS = 3      # distinct nights agreeing with the board before a hand is "established"
WINDOW_NIGHTS = 7         # a discrepancy must be seen again within this many nights to count
CAP_PER_HAND_NIGHT = 5    # cells one hand can move to disputed on one night
KEEP_RESOLVED_NIGHTS = 7  # a resolved dispute stays on the board this many nights
RULES_VERSION = "rederivation-rules-v0"


def day(s):
    return datetime.date.fromisoformat(s)


def gap(a, b):
    return abs((day(a) - day(b)).days)


def group(mism):
    """Mismatch lines of one row, one entry per cell. A cell can come with several lines (one per path, a second run
    of the same implementation and corpus has a path starting with "#2 "). The discrepancy is the sorted list of
    (path, re-derived value), so two hands report the same discrepancy only when every line of the cell agrees."""
    by = {}
    for m in mism or []:
        v = m.get("rederived", m.get("got"))
        by.setdefault(m["cell"], []).append((m.get("path") or "", json.dumps(v, sort_keys=True), json.dumps(m.get("board"), sort_keys=True)))
    out = []
    for c in sorted(by):
        lines = sorted(by[c])
        out.append({"cell": c, "got": json.dumps([[p, v] for p, v, _ in lines]),
                    "board": json.dumps([[p, b] for p, _, b in lines]), "lines": len(lines)})
    return out


def tally(inp):
    # Each row is compared with the core of the board it re-derived: its night_core, recomputed by the keep job from
    # the row's board_commit. A UTC day can have more than one board, so the day alone does not name a board.
    # nights ({"YYYY-MM-DD": {"board_core_sha256": "..."}}) is only a fallback for rows without night_core.
    nights = inp.get("nights") or {}
    today = inp["today"]
    rows = sorted(inp["rows"], key=lambda r: (r["night"], r["run"]))
    shown, dropped = [], []
    agree = {}                        # hand -> set of nights agreeing with the board
    obs = []                          # (cell, got, hand, night)
    cells = {}                        # cell -> state record
    history = []
    cap = {}

    def status(hand, night):
        n = len([x for x in agree.get(hand, ()) if x < night])
        return "established" if n >= ESTABLISH_NIGHTS else "new"

    for r in rows:
        if not r.get("named"):
            dropped.append({"run": r.get("run"), "why": "no verified signing certificate"})
            continue
        board = r.get("night_core") or (nights.get(r["night"]) or {}).get("board_core_sha256")
        if not board:
            dropped.append({"run": r["run"], "why": "the board it re-derived is not known"})
            continue
        self_row = bool(r.get("self")) or str(r.get("hand", "")).lower() == SELF_OWNER
        mism = group(r.get("mismatches"))
        if r.get("verdict") == "not_re_derivable":
            verdict = "not re-derivable"
        elif r["core"] == board and not mism and r.get("verdict", "same") == "same":
            verdict = "agrees"
        elif mism:
            verdict = "disagrees"
        else:
            verdict = "disagrees (no cell list)"
        row = {"run": r["run"], "night": r["night"], "night_core": board, "hand": r["hand"], "verdict": verdict,
               "clock": "public" if r.get("public_tlog") else "named, no public clock"}
        if self_row:
            row["hand_status"] = "self"
            row["note"] = "same organization as the board; not counted"
            shown.append(row)
            continue
        hand = r["hand"]
        if verdict == "not re-derivable":
            row["hand_status"] = status(hand, r["night"])
            row["why"] = r.get("why") or r.get("not_re_derivable")
            shown.append(row)
            continue
        row["hand_status"] = status(hand, r["night"])
        shown.append(row)
        if verdict == "agrees":
            agree.setdefault(hand, set()).add(r["night"])
            for c, st in cells.items():
                if st["state"] == "disputed" and r["night"] > st["since"]:
                    st.update(state="resolved", resolved=r["night"], resolved_by=r["run"])
                    history.append({"cell": c, "event": "resolved", "night": r["night"], "run": r["run"]})
            continue
        for m in mism:
            c, got = m["cell"], m.get("got")
            obs.append((c, got, hand, r["night"]))
            st = cells.get(c)
            if st and st["state"] == "disputed":
                st["seen_by"] = sorted(set(st["seen_by"]) | {hand})
                continue
            near = [o for o in obs if o[0] == c and o[1] == got and gap(o[3], r["night"]) <= WINDOW_NIGHTS]
            others = {o[2] for o in near if o[2] != hand}
            again = {o[3] for o in near if o[2] == hand and o[3] != r["night"]}
            why = None
            if row["hand_status"] == "established":
                why = "an established hand"
            elif others:
                why = "a second independent hand"
            elif again:
                why = "the same hand on another night"
            rec = {"state": "unconfirmed", "board": m.get("board"), "got": got, "since": r["night"],
                   "seen_by": sorted({o[2] for o in near}), "reason": "one new hand, one night"}
            if why:
                k = (hand, r["night"])
                if cap.get(k, 0) < CAP_PER_HAND_NIGHT:
                    cap[k] = cap.get(k, 0) + 1
                    rec.update(state="disputed", reason=why, by=r["run"])
                    history.append({"cell": c, "event": "disputed", "night": r["night"], "run": r["run"], "reason": why})
                else:
                    rec["reason"] = "over the cap of %d cells for one hand on one night" % CAP_PER_HAND_NIGHT
            if st and st["state"] == "resolved":
                history.append({"cell": c, "event": "reopened", "night": r["night"], "run": r["run"]})
            cells[c] = rec

    board_cells = {}
    for c, st in sorted(cells.items()):
        if st["state"] == "resolved" and gap(st["resolved"], today) > KEEP_RESOLVED_NIGHTS:
            continue          # off the board view; still in history
        if st["state"] == "unconfirmed" and gap(st["since"], today) > WINDOW_NIGHTS:
            continue          # expired unconfirmed; still in history via obs
        board_cells[c] = st
    hands = {h: {"agreeing_nights": sorted(v), "status": status(h, "9999-12-31")} for h, v in sorted(agree.items())}
    return {"rules": RULES_VERSION, "today": today, "rows": shown, "dropped": dropped,
            "hands": hands, "cells": board_cells, "history": history,
            "counted_outside_rows": len([x for x in shown if x["hand_status"] != "self"])}


if __name__ == "__main__":
    print(json.dumps(tally(json.load(open(sys.argv[1], encoding="utf-8"))), indent=1, sort_keys=True))
