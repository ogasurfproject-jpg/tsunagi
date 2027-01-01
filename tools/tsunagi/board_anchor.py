#!/usr/bin/env python3
"""TSUNAGI board anchors: each night's board, fixed to Bitcoin with OpenTimestamps, in ops/tsunagi/anchors/.

For the board of UTC day D the seal job writes D.board.txt, a few lines that name the board:

    hs-tsunagi-board-anchor-v1
    measured_at <measured_at>
    repository_commit <repository_commit>
    board_sha256 <board_sha256>
    board_core_sha256 <board_core_sha256 (board_core.py)>
    board_json_sha256 <sha256 of the bytes of board.json>

and stamps it with the OpenTimestamps client (pinned by hash in requirements/ots.txt), giving D.board.ots. A second board
on the same day is D.2.board.txt and D.2.board.ots, and so on. Once a calendar has a Bitcoin attestation, the proof
with it is written beside the first as D.board.ots.upgraded: a stamped file is never rewritten, so its sha256 never
changes once it is on main. Check with: ots verify -f D.board.txt D.board.ots.upgraded.

The OpenTimestamps client is outside code: it runs only in the seal job, which can read and cannot write. The keep job,
which writes, never runs it. It takes the seal job's files (packed as one job output) through accept(), which writes only
names of this form, never over a file that exists, only a .txt that names the board being kept, only an .ots that
starts with the OpenTimestamps header and commits to the sha256 of its .txt, and only an .upgraded whose committed
digest is the one in the .ots already on main.

  board_anchor.py text   --board board.json --anchors DIR --out DIR    writes <name>.board.txt (prints the name)
  board_anchor.py todo   --anchors DIR                                  prints each .board.ots that has no .upgraded
  board_anchor.py pack   --dir DIR                                      prints anchors=<packed>, anchors_sha256=<sha>
  board_anchor.py accept --board board.json --anchors DIR              reads ANCHORS and ANCHORS_SHA256 from the environment
Standard library only.
"""
import argparse, base64, gzip, hashlib, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "hs-tsunagi-board-anchor-v1"
NAME = re.compile(r"(20[0-9]{2}-[0-9]{2}-[0-9]{2})(?:\.([2-9]|[1-9][0-9]))?\.board\.(txt|ots|ots\.upgraded)")
# The OpenTimestamps detached timestamp file header, then a version byte, then the file hash operation (0x08 sha256)
# and the 32 bytes of the digest the proof commits to.
OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
OTS_MAX = 64 << 10


def _load(name):
    spec = importlib.util.spec_from_file_location("tsunagi_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def text_for(board, raw):
    bc = _load("board_core")
    return ("%s\nmeasured_at %s\nrepository_commit %s\nboard_sha256 %s\nboard_core_sha256 %s\nboard_json_sha256 %s\n"
            % (SCHEMA, board["measured_at"], board["repository_commit"], board["board_sha256"], bc.core_sha256(board),
               hashlib.sha256(raw).hexdigest()))


def name_for(board, anchors_dir, text):
    """The first free name for the board's day; the name that already holds this very text, if any."""
    day = board["measured_at"][:10]
    for n in range(1, 100):
        base = day if n == 1 else "%s.%d" % (day, n)
        p = os.path.join(anchors_dir, base + ".board.txt")
        if not os.path.exists(p):
            return base, False
        if open(p, "rb").read() == text.encode("utf-8"):
            return base, True
    raise ValueError("more than 99 boards on one day")


def ots_digest(raw):
    """The sha256 digest an .ots file commits to, or None when it is not an OpenTimestamps sha256 file."""
    if not isinstance(raw, bytes) or len(raw) > OTS_MAX or not raw.startswith(OTS_MAGIC):
        return None
    rest = raw[len(OTS_MAGIC):]
    if len(rest) < 2 + 32 or rest[0] != 0x01 or rest[1] != 0x08:
        return None
    return rest[2:34].hex()


def todo(anchors_dir):
    out = []
    for f in sorted(os.listdir(anchors_dir)) if os.path.isdir(anchors_dir) else []:
        m = NAME.fullmatch(f)
        if m and m.group(3) == "ots" and not os.path.exists(os.path.join(anchors_dir, f + ".upgraded")):
            out.append(f)
    return out


def pack_dir(d):
    files = {}
    for f in sorted(os.listdir(d)):
        if NAME.fullmatch(f):
            files[f] = base64.b64encode(open(os.path.join(d, f), "rb").read()).decode("ascii")
    raw = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii"), hashlib.sha256(raw).hexdigest()


def unpack(text, sha):
    try:
        raw = gzip.decompress(base64.b64decode(text, validate=True))
    except (ValueError, OSError, EOFError):
        return None
    if len(raw) > (4 << 20) or hashlib.sha256(raw).hexdigest() != sha:
        return None
    try:
        d = json.loads(raw)
        return {k: base64.b64decode(v, validate=True) for k, v in d.items()} if isinstance(d, dict) else None
    except (ValueError, TypeError):
        return None


def accept(files, board, board_raw, anchors_dir):
    """Write what may be written of files ({name: bytes}) into anchors_dir. Returns (written, refused) as lists of text."""
    os.makedirs(anchors_dir, exist_ok=True)
    written, refused = [], []
    want_text = text_for(board, board_raw).encode("utf-8")
    txts = {k: v for k, v in files.items() if k.endswith(".board.txt")}
    for k in sorted(files):
        v = files[k]
        m = NAME.fullmatch(k)
        if not m:
            refused.append("%s: not an anchor name" % k[:80]); continue
        p = os.path.join(anchors_dir, k)
        if os.path.exists(p):
            refused.append("%s: already on main, never rewritten" % k); continue
        base = k.split(".board.")[0]
        kind = m.group(3)
        if kind == "txt":
            if v != want_text:
                refused.append("%s: does not name the board being kept" % k); continue
        elif kind == "ots":
            t = txts.get(base + ".board.txt")
            if t is None or t != want_text:
                refused.append("%s: its .txt is not the one for the board being kept" % k); continue
            if ots_digest(v) != hashlib.sha256(t).hexdigest():
                refused.append("%s: not an OpenTimestamps proof of the sha256 of its .txt" % k); continue
        else:
            orig = os.path.join(anchors_dir, base + ".board.ots")
            if not os.path.exists(orig):
                refused.append("%s: no .ots on main to upgrade" % k); continue
            d0 = ots_digest(open(orig, "rb").read())
            if d0 is None or ots_digest(v) != d0:
                refused.append("%s: does not commit to the digest of the .ots on main" % k); continue
        written.append(k)
    for k in written:
        with open(os.path.join(anchors_dir, k), "wb") as f:
            f.write(files[k])
    return written, refused


def anchored(board, board_raw, anchors_dir):
    """The name (<day> or <day>.<n>) whose .board.txt names this board and whose .board.ots is an OpenTimestamps proof
    of that .txt, in anchors_dir; None when the board has no anchor there. night_alarm.py reads it after accept(): a
    night's board can only be stamped that night (a later stamp proves a later time), so a missing anchor is red."""
    want = text_for(board, board_raw).encode("utf-8")
    for n in range(1, 100):
        base = board["measured_at"][:10] if n == 1 else "%s.%d" % (board["measured_at"][:10], n)
        t = os.path.join(anchors_dir, base + ".board.txt")
        if not os.path.exists(t):
            return None
        if open(t, "rb").read() != want:
            continue
        o = os.path.join(anchors_dir, base + ".board.ots")
        if os.path.exists(o) and ots_digest(open(o, "rb").read()) == hashlib.sha256(want).hexdigest():
            return base
        return None
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("text"); t.add_argument("--board", required=True); t.add_argument("--anchors", required=True); t.add_argument("--out", required=True)
    o = sub.add_parser("todo"); o.add_argument("--anchors", required=True)
    p = sub.add_parser("pack"); p.add_argument("--dir", required=True)
    c = sub.add_parser("accept"); c.add_argument("--board", required=True); c.add_argument("--anchors", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "text":
        raw = open(a.board, "rb").read()
        board = json.loads(raw)
        text = text_for(board, raw)
        base, same = name_for(board, a.anchors, text)
        if same:
            print("already anchored: %s.board.txt" % base)
            return 0
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, base + ".board.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(base + ".board.txt")
        return 0
    if a.cmd == "todo":
        for f in todo(a.anchors):
            print(f)
        return 0
    if a.cmd == "pack":
        text, sha = pack_dir(a.dir)
        print("anchors=%s\nanchors_sha256=%s" % (text, sha))
        return 0
    files = unpack(os.environ.get("ANCHORS", ""), os.environ.get("ANCHORS_SHA256", ""))
    if files is None:
        print("anchors: nothing from the seal job, or not readable; no anchor is written")
        return 0
    raw = open(a.board, "rb").read()
    written, refused = accept(files, json.loads(raw), raw, a.anchors)
    for w in written:
        print("anchor written: " + w)
    for r in refused:
        print("anchor refused: " + r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
