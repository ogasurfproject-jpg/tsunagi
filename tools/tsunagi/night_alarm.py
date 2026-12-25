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
  3. The re-derivation receipts (2026-12-26). rederive_receipts.py render writes how it read them into
     rederivations_read.json beside board.json. When they could not be read, BOARD.md keeps the section of the night
     before, and a person has to know: ops/tsunagi/rederivations.json that cannot be read, or has rows that are not
     read, is red on the first night (one person's typing must not hide every re-derivation); nothing readable from
     the seal job is red; GitHub's attestation API not answering is red on FETCH_RED_NIGHTS UTC days in a row, as a
     row that could not fetch. A record that is not of this board (render did not finish) is red. Without the file
     (nights before 2026-12-26) the receipts are not checked.

  night_alarm.py --board ops/tsunagi/board.json --history ops/tsunagi/history.json [--anchors ops/tsunagi/anchors]
                 [--receipts ops/tsunagi/rederivations_read.json]

Exit 0 when no alarm is raised, 1 when one is (each is printed), 2 when the board or history cannot be read.
Without --anchors the anchor is not checked. --receipts defaults to rederivations_read.json beside --board.
Standard library only; no implementation's code runs here.
"""
import argparse, importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location("tsunagi_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def receipts_alarm(st, board, nights):
    """The receipts' alarm from rederivations_read.json (st), as a line of text, or None."""
    if not isinstance(st, dict) or st.get("board_sha256") != board.get("board_sha256"):
        return ("receipts: the re-derivation receipts were not read for the board measured %s (rederive_receipts.py render "
                "did not finish); BOARD.md shows an earlier night's section" % board.get("measured_at"))
    keep = "; BOARD.md keeps the section of the night before"
    read = st.get("read")
    if read == "file":
        return "receipts: %s%s" % (st.get("why") or "ops/tsunagi/rederivations.json could not be read", keep)
    if read == "seal":
        return "receipts: nothing readable came from the seal job%s" % keep
    if read == "api":
        a = st.get("api") if isinstance(st.get("api"), dict) else {}
        n = a.get("nights") if isinstance(a.get("nights"), int) else nights
        if n >= nights:
            return ("receipts: GitHub's attestation API did not answer on %d UTC days in a row (since %s)%s"
                    % (n, str(a.get("since"))[:10], keep))
        return None
    if read != "ok":
        return "receipts: rederivations_read.json says %r, which this alarm does not know" % (read,)
    if st.get("problems"):
        return "receipts: ops/tsunagi/rederivations.json has rows that are not read: %s" % "; ".join(str(x) for x in st["problems"][:5])
    return None


def alarms(board, board_raw, hist, anchors_dir=None, receipts=False):
    """Every alarm for this board, as lines of text; empty when there is none. receipts is the content of
    rederivations_read.json, or False when it is not checked."""
    RB = _load("run_board")
    out = []
    if anchors_dir is not None:
        BA = _load("board_anchor")
        if BA.anchored(board, board_raw, anchors_dir) is None:
            out.append("anchor: the board measured %s has no OpenTimestamps anchor in %s (no calendar stamped it, or the "
                       "seal job did not finish); that night cannot be stamped later" % (board.get("measured_at"), anchors_dir))
    for key, nights, since in RB.fetch_alarm(hist, board):
        out.append("fetch: %s could not fetch over the network on %d UTC days in a row (since %s)" % (key, nights, since))
    if receipts is not False:
        line = receipts_alarm(receipts, board, RB.FETCH_RED_NIGHTS)
        if line:
            out.append(line)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--board", required=True)
    ap.add_argument("--history", required=True)
    ap.add_argument("--anchors")
    ap.add_argument("--receipts")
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
    rp = a.receipts or os.path.join(os.path.dirname(os.path.abspath(a.board)), "rederivations_read.json")
    receipts = False
    if os.path.exists(rp):
        try:
            receipts = json.load(open(rp, encoding="utf-8"))
        except (OSError, ValueError):
            receipts = None
    elif a.receipts:
        receipts = None
    lines = alarms(board, raw, hist, a.anchors, receipts)
    for line in lines:
        print("RED " + line)
    if not lines:
        print("night alarm: none (the board has its anchor%s, no row has failed to fetch on %d days in a row, and the "
              "re-derivation receipts were %s)" % ("" if a.anchors else " unchecked", _load("run_board").FETCH_RED_NIGHTS,
                                                    "read" if receipts is not False else "not checked"))
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
