#!/usr/bin/env python3
"""TSUNAGI night alarms: what the nightly keep job reads after it has kept and attested the board, so that an outside
service being down is never a silent green (2026-12-22). Neither alarm can cost the board: the board is kept first.

  1. The anchor. The seal job stamps the night's board with OpenTimestamps; one calendar that answers is enough
     (ots stamp -m 1). When none answers, or the seal job did not run to its end, the board has no anchor, and that
     night can never get one: a stamp made on a later night proves only that later time, and nothing stamps an earlier
     board again. So one night without an anchor is red.
  2. The rows that could not fetch. A row whose setup could not fetch over the network (run_board.is_fetch_failure)
     is not run, and its history cell keeps the previous night's result and counts the UTC days in a row. One such day
     is a registry's or the runner's bad night and stays green (BOARD.md shows the previous night's result); the same
     cell on run_board.FETCH_RED_NIGHTS (2) days in a row is red, because a person has to look at it.

  night_alarm.py --board ops/tsunagi/board.json --history ops/tsunagi/history.json [--anchors ops/tsunagi/anchors]

Exit 0 when neither alarm is raised, 1 when one is (each is printed), 2 when the board or history cannot be read.
Without --anchors the anchor is not checked. Standard library only; no implementation's code runs here.
"""
import argparse, importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location("tsunagi_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def alarms(board, board_raw, hist, anchors_dir=None):
    """Every alarm for this board, as lines of text; empty when there is none."""
    RB = _load("run_board")
    out = []
    if anchors_dir is not None:
        BA = _load("board_anchor")
        if BA.anchored(board, board_raw, anchors_dir) is None:
            out.append("anchor: the board measured %s has no OpenTimestamps anchor in %s (no calendar stamped it, or the "
                       "seal job did not finish); that night cannot be stamped later" % (board.get("measured_at"), anchors_dir))
    for key, nights, since in RB.fetch_alarm(hist, board):
        out.append("fetch: %s could not fetch over the network on %d UTC days in a row (since %s)" % (key, nights, since))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--board", required=True)
    ap.add_argument("--history", required=True)
    ap.add_argument("--anchors")
    a = ap.parse_args(argv)
    try:
        raw = open(a.board, "rb").read()
        board = json.loads(raw)
        hist = json.load(open(a.history, encoding="utf-8"))
    except (OSError, ValueError) as x:
        print("night alarm: the board or history could not be read (%s)" % type(x).__name__)
        return 2
    if not isinstance(board, dict) or not isinstance(board.get("measured_at"), str):
        print("night alarm: not a board")
        return 2
    lines = alarms(board, raw, hist, a.anchors)
    for line in lines:
        print("RED " + line)
    if not lines:
        print("night alarm: none (the board has its anchor%s, and no row has failed to fetch on %d days in a row)"
              % ("" if a.anchors else " unchecked", _load("run_board").FETCH_RED_NIGHTS))
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
