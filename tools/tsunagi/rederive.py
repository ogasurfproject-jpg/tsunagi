#!/usr/bin/env python3
"""TSUNAGI re-derivation: make one night's board again, from the commits that night's board names, and say whether its
board core (board_core.py) is the same.

The reusable workflow .github/workflows/tsunagi-rederive.yml runs this in anyone's own repository. Its steps:

  plan     --board B --implementations J --out DIR
           From the night's board.json alone: ids.json (every row of the registry at the board's repository_commit) and
           heads.json (the commit the board names for each row with a repository). The row jobs then run those commits,
           never the branch heads of today. A row the night could not clone keeps the night's reason.
  verdict  --board B --rederived R [--out FILE] [--github-output FILE] [--summary FILE]
           Compares the cores of the night's board B and the board R made again. The verdict is
             same              the two board cores are the same bytes;
             not_re_derivable  every row that could be made again agrees, and some rows could not be made again because
                               the commit the night ran can no longer be fetched (a force push, a deleted repository);
                               each is named with the reason;
             differs           some cell of a row that was made again is not the same; every such cell is listed.
           It prints TSUNAGI_REDERIVED <night> <board core of B> <board core of R> <verdict>.

Cases of its own: a re-derivation draws a seed itself, and the rows also answer the fresh cases that seed gives
(fresh_cases.py at the night's repository_commit). Nobody, this project included, saw those cases before. R then holds them
under differential.fresh, and the result says under fresh how many were right, row by row, and each wrong answer. They are
outside the core and change no verdict: they say how the rows answered, not whether the night's board is what it was. A
night from before the board had fresh cases gives a result without them.

The sha256 of what a run printed or wrote is outside the core, since a program may print a clock. The ones that differ
are listed apart (outputs_differ), and change no verdict.
A cell the night cut to a note so the board fit the run's outputs (run_board.py fit()) is cut the same way in R before
the comparison; the note carries the byte length of the answer, so a cut cell still compares that length.
Two fields of a run do not say how an implementation answered. They say what the author's repository looked like in that
hour: newer_tag (a tag of a newer draft was there) and tag_check (the tags could not be read). A tag that is pushed the
next day is not a reason to call the night different. So R takes these two from the night before the comparison, and the
ones that were otherwise when R was made are listed apart (notes_differ). They change no verdict.
Standard library only. No implementation's code runs here: this reads two board.json files and a registry.

A file is read when its bytes are one JSON text in UTF-8 with no byte order mark. Anything else (a file that is not there,
is empty or was cut short, UTF-16 as Windows PowerShell 5.1 writes it with >, a byte that is not UTF-8) stops the run
before anything is compared, with one line that says what was seen and exit code 4. No verdict was reached then: 4 is
neither "same" nor "differs". Exit 0 is a verdict, whichever it is; 2 is a wrong command line.
"""
import argparse, copy, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HEX40 = re.compile(r"[0-9a-f]{40}")
SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,120}")
CUT = "the answers were cut so the board fits what the nightly run carries (%d bytes)"
GONE = re.compile(r"could not be fetched|could not be checked out|Repository not found|not our ref|no such remote ref|"
                  r"unadvertised object|couldn't find remote ref", re.I)


def _load(name):
    spec = importlib.util.spec_from_file_location("tsunagi_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BC = _load("board_core")


UNREADABLE = 4


class Unreadable(Exception):
    """The file is not there, or its bytes are not one JSON text in UTF-8 without a byte order mark."""


def read_json(path):
    """The value in a JSON file. The bytes are looked at first, so that a damaged file is never taken for a board that
    differs, and never ends in the exit code of something else."""
    try:
        with open(path, "rb") as f:
            b = f.read()
    except OSError as e:
        raise Unreadable("could not read %s: %s. Nothing was compared." % (path, "it is a directory" if os.path.isdir(path) else (e.strerror or "it could not be opened")))
    seen = None
    if not b:
        seen = "it is empty"
    elif b.startswith(b"\xef\xbb\xbf"):
        seen = "it is UTF-8 with a byte order mark (EF BB BF)"
    elif b[:2] in (b"\xff\xfe", b"\xfe\xff") or b.startswith(b"\x00\x00\xfe\xff"):
        seen = "it is UTF-16 or UTF-32 with a byte order mark (%s), not UTF-8" % b[:2].hex(" ").upper()
    elif b"\x00" in b:
        seen = "it holds a NUL byte at offset %d, so it is not JSON in UTF-8 (UTF-16 without a byte order mark looks like this)" % b.index(b"\x00")
    else:
        try:
            return json.loads(b.decode("utf-8"))
        except UnicodeDecodeError as e:
            seen = "it is not UTF-8: byte 0x%02X at offset %d" % (b[e.start], e.start)
        except RecursionError:
            seen = "it is nested deeper than this Python reads"
        except ValueError:
            seen = "it is UTF-8 text but not one JSON text; it may be cut short"
    raise Unreadable("could not read %s: %s. Nothing was compared." % (path, seen))


def night(board):
    m = board.get("measured_at")
    return m[:10] if isinstance(m, str) and len(m) >= 10 else None


def plan(board, spec):
    """(ids, heads) for the row jobs, from the night's board and the registry at the board's repository_commit."""
    if not isinstance(board, dict) or board.get("schema") != "hs-tsunagi-board-v1":
        raise ValueError("not an hs-tsunagi-board-v1 board")
    ids = [i["id"] for i in spec["implementations"]]
    if any(not SAFE_ID.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("implementation ids must be unique and [A-Za-z0-9._-]")
    named = board.get("implementations") or {}
    heads = {}
    for impl in spec["implementations"]:
        if not impl.get("repo"):
            continue
        h = named.get(impl["id"]) or {}
        c = h.get("commit")
        if impl.get("pin"):
            heads[impl["id"]] = impl["pin"]
        elif isinstance(c, str) and HEX40.fullmatch(c):
            heads[impl["id"]] = c
        else:
            why = h.get("clone_error") if isinstance(h.get("clone_error"), str) and h.get("clone_error") else \
                "the night's board names no commit for this row"
            heads[impl["id"]] = {"error": "not run that night: " + why}
    return ids, heads


def align_cuts(orig, again):
    """again, with every answer the night cut to a note cut the same way (the note carries the answer's byte length)."""
    again = copy.deepcopy(again)
    cut = {}
    for r in orig.get("runs") or []:
        for k in ("per_vector", "findings"):
            v = r.get(k)
            if isinstance(v, dict) and set(v) == {"..."}:
                cut[(r.get("implementation"), r.get("corpus"), k)] = True
    for r in again.get("runs") or []:
        for k in ("per_vector", "findings"):
            if (r.get("implementation"), r.get("corpus"), k) in cut:
                v = r.get(k)
                if not (isinstance(v, dict) and set(v) == {"..."}) and v is not None:
                    r[k] = {"...": CUT % len(json.dumps(v, ensure_ascii=False).encode("utf-8"))}
    return again


NOTES = ("newer_tag", "tag_check")   # what a run says about the author's repository in that hour, and not about an answer


def notes_of_the_night(orig, again):
    """(again with the night's NOTES, the ones that were otherwise in it). A run is known by its implementation, its corpus
    and, when there is more than one of these, by its place among them."""
    again, seen, night, apart = copy.deepcopy(again), {}, {}, []

    def key(r):
        k = (r.get("implementation"), r.get("corpus"))
        seen[k] = seen.get(k, 0) + 1
        return k + (seen[k],)
    for r in orig.get("runs") or []:
        night[key(r)] = r
    seen.clear()
    for r in again.get("runs") or []:
        k = key(r)
        for f in NOTES:
            was, now = night.get(k, r).get(f), r.get(f)
            if was == now:
                continue
            apart.append({"cell": "%s|%s" % k[:2], "path": ("#%d " % k[2] if k[2] > 1 else "") + f, "board": stable(was), "rederived": stable(now)})
            r.pop(f, None)
            if was is not None:
                r[f] = was
    return again, apart


def gone_rows(orig, again):
    """{id: reason} for rows the night made and that could not be made again because their commit cannot be fetched."""
    out = {}
    ho, ha = orig.get("implementations") or {}, again.get("implementations") or {}
    for iid, h in ha.items():
        err = h.get("clone_error")
        o = ho.get(iid) or {}
        if isinstance(err, str) and err and not o.get("clone_error") and GONE.search(err):
            out[iid] = "the commit the night ran (%s) can no longer be fetched: %s" % (str(o.get("commit") or "?")[:12], err[:200])
    return out


def cell_key(cell):
    """(cell, path) in the receipt's form: cell is "<implementation id>|<corpus>" for a run, "<implementation id>|" for a
    row of implementations, "board|" for anything else; path is the rest, inside that cell. A second run of the same
    implementation and corpus (another mode or reading) has its path begin with "#2 "."""
    m = re.match(r"runs\[([^|\]]*)\|([^\]#]*)(#[0-9]+)?\]\.?(.*)$", cell)
    if m:
        return "%s|%s" % (m.group(1), m.group(2)), ((m.group(3) + " ") if m.group(3) else "") + m.group(4)
    m = re.match(r"implementations\.([A-Za-z0-9._-]+)\.?(.*)$", cell)
    if m:
        return "%s|" % m.group(1), m.group(2)
    return "board|", cell


MAX_SAFE = 2 ** 53 - 1


def stable(v):
    """A cell's value as it survives the attestation. actions/attest reads the predicate file with JSON.parse and writes
    it again with JSON.stringify, so 1.0 comes back as 1, an integer above 2^53 - 1 as another number, and 1e-07 as
    1e-7: the predicate would then no longer be the subject's bytes, and the receipt would not be read. A float, or an
    integer beyond 2^53 - 1, anywhere inside is kept as {"json": its JSON text}; every other value is kept as it is."""
    if isinstance(v, float) or (isinstance(v, int) and not isinstance(v, bool) and abs(v) > MAX_SAFE):
        return {"json": json.dumps(v)}
    if isinstance(v, dict):
        return {k: stable(x) for k, x in v.items()}
    if isinstance(v, list):
        return [stable(x) for x in v]
    return v


def verdict(orig, again, board_commit=None, tools_commit=None):
    again, notes = notes_of_the_night(orig, align_cuts(orig, again))
    a, b = BC.core_sha256(orig), BC.core_sha256(again)
    gone = gone_rows(orig, again)
    cells = BC.compare(orig, again, limit=100000)

    def about_gone(c):
        cell = c["cell"]
        for iid in gone:
            if cell.startswith("runs[%s|" % iid) or cell.startswith("implementations.%s." % iid) or cell == "implementations.%s" % iid:
                return True
        return bool(gone) and (cell.startswith("pairs") or cell.startswith("summary."))
    rest = [c for c in cells if not about_gone(c)]
    if a == b:
        v = "same"
    elif rest:
        v = "differs"
    elif gone:
        v = "not_re_derivable"
    else:
        v = "differs"
    def listed(cs):
        out = []
        for c in cs[:500]:
            k, path = cell_key(c["cell"])
            out.append({"cell": k, "path": path, "board": stable(c["a"]), "rederived": stable(c["b"])})
        return out
    mism = listed(rest)
    printed = [c for c in BC.outputs_differ(orig, again) if not about_gone(c)]
    fresh = own_cases(orig, again)
    return {**({} if fresh is None else {"fresh": stable(fresh)}), "schema": "hs-tsunagi-rederivation-v1", "night": night(orig), "board_commit": board_commit, "tools_commit": tools_commit,
            "repository_commit": orig.get("repository_commit"), "board_sha256": orig.get("board_sha256"),
            "board_core_sha256": a, "core": b, "core_schema": BC.SCHEMA, "verdict": v,
            "not_re_derivable": [{"implementation": k, "why": gone[k]} for k in sorted(gone)],
            "mismatches": mism, "mismatches_total": len(rest), "excluded": [list(x[:2]) for x in BC.EXCLUDED],
            "outputs_differ": listed(printed), "outputs_differ_total": len(printed), "notes_differ": notes}


OWN_WRONG = 300   # wrong answers on fresh cases that a result lists, over all its rows; the board lists 12 a row and corpus


def own_cases(orig, again):
    """What the rows answered on the fresh cases of R's seed, or None when R has none. Lists only: an object whose names
    look like numbers would come back from the attestation in another order. The result travels as job outputs, so it lists
    at most OWN_WRONG wrong answers; right and of count them all."""
    def of(board):
        d = board.get("differential") if isinstance(board, dict) else None
        f = d.get("fresh") if isinstance(d, dict) else None
        return f if isinstance(f, dict) and isinstance(f.get("seed"), str) and isinstance(f.get("corpora"), list) else None
    f, theirs = of(again), of(orig)
    if f is None:
        return None
    rows, room = [], OWN_WRONG
    for c in f["corpora"]:
        for r in c["rows"]:
            rows.append(dict({"corpus": c["corpus"], "implementation": r["implementation"], "right": r["right"], "of": r["of"],
                              "wrong": r["wrong"][:room]}, **({"extra": r["extra"]} if "extra" in r else {})))
            room -= len(rows[-1]["wrong"])

    def said(g):   # which cases, and what each row that read them answered; not why another row did not read them
        return [(c["corpus"], c["cases_sha256"], sorted(json.dumps([r["implementation"], r["right"], r["of"], r.get("extra", 0), r["wrong"]], sort_keys=True)
                                                        for r in c["rows"])) for c in g["corpora"]]
    out = {"schema": f["schema"], "seed": f["seed"], "cases": sum(c["cases"] for c in f["corpora"]),
           "corpora": [{"corpus": c["corpus"], "cases": c["cases"], "cases_sha256": c["cases_sha256"]} for c in f["corpora"]],
           "right": sum(r["right"] for r in rows), "answers": sum(r["of"] for r in rows), "rows": rows,
           "not_read": [{"corpus": c["corpus"], "implementation": i, "why": c["skipped"][i]} for c in f["corpora"] for i in sorted(c["skipped"])]}
    if theirs is not None and theirs["seed"] == f["seed"]:   # the night's own seed again: the night's answers are to compare with
        try:
            out["as_the_night"] = said(theirs) == said(f)
        except (KeyError, TypeError):   # the night's record of them has another shape
            out["as_the_night"] = False
    return out


def result_bytes(res):
    """The rederivation result as it is attested: canonical JSON, no newline (its sha256 is the attestation's subject)."""
    return BC.canonical(res).encode("utf-8")


def md(res):
    lines = ["## TSUNAGI re-derivation of the board of %s" % res["night"], "",
             "| | |", "|---|---|",
             "| verdict | `%s` |" % res["verdict"],
             "| board core of the night | `%s` |" % res["board_core_sha256"],
             "| board core made again | `%s` |" % res["core"],
             "| board_sha256 of the night | `%s` |" % res["board_sha256"],
             "| board commit | `%s` |" % res["board_commit"],
             "| repository_commit | `%s` |" % res["repository_commit"], ""]
    f = res.get("fresh")
    if f:
        lines += ["%s, made from the seed `%s`: %d rows read them, and %d of %d answers are right. They are outside the core and "
                  "change no verdict. The same cases again, at repository_commit: `python3 -I tools/tsunagi/fresh_cases.py --seed %s`"
                  % ("The night's own %d fresh cases" % f["cases"] if "as_the_night" in f else
                     "%d cases that did not exist before this run" % f["cases"], f["seed"],
                     len({r["implementation"] for r in f["rows"]}), f["right"], f["answers"], f["seed"])
                  + ("" if "as_the_night" not in f else ". Every row answered as it did that night." if f["as_the_night"] else
                     ". Some answer, or which rows read them, is not what it was that night."), ""]
        for r in f["rows"]:
            for w in r["wrong"]:
                lines.append("- wrong: %s on `%s`, %s (%s): %s, not %s" % tuple(str(x).replace("`", "?").replace("|", "?") for x in
                             (r["implementation"], r["corpus"], w["case"], w["what"], w["got"], w["want"])))
            if r["of"] - r["right"] > len(r["wrong"]):
                lines.append("- wrong: %s on `%s`: %d more" % (r["implementation"], r["corpus"], r["of"] - r["right"] - len(r["wrong"])))
        for x in f["not_read"]:
            lines.append("- not read: %s on `%s`: %s" % (x["implementation"], x["corpus"], x["why"].replace("|", "?")))
        lines.append("")
    for x in res["not_re_derivable"]:
        lines.append("- not re-derivable: %s: %s" % (x["implementation"], x["why"].replace("|", "?")))
    if res["mismatches"]:
        lines += ["", "Cells that differ (%d):" % res["mismatches_total"], ""]
        for c in res["mismatches"][:50]:
            lines.append("- `%s` `%s`: night %s, again %s" % (c["cell"].replace("`", "?"), c["path"].replace("`", "?"),
                                                           json.dumps(c["board"])[:80].replace("`", "?"), json.dumps(c["rederived"])[:80].replace("`", "?")))
    if res["outputs_differ"]:
        lines += ["", "Outside the core, and no part of the verdict: raw output whose bytes are not that night's (%d). A program "
                  "that prints a clock does this every time; the answers and grades read from it are in the core." % res["outputs_differ_total"], ""]
        for c in res["outputs_differ"][:50]:
            lines.append("- `%s` `%s`" % (c["cell"].replace("`", "?"), c["path"].replace("`", "?")))
    if res["notes_differ"]:
        lines += ["", "Taken from the night, and no part of the verdict: what a row says about its author's repository in that hour (%d)."
                  % len(res["notes_differ"]), ""]
        for c in res["notes_differ"][:50]:
            lines.append("- `%s` `%s`: night %s, again %s" % (c["cell"].replace("`", "?"), c["path"].replace("`", "?"),
                                                           json.dumps(c["board"])[:200].replace("`", "?"), json.dumps(c["rederived"])[:200].replace("`", "?")))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--board", required=True)
    p.add_argument("--implementations", default=os.path.join(HERE, "implementations.json"))
    p.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--board", required=True)
    v.add_argument("--rederived", required=True)
    v.add_argument("--out")
    v.add_argument("--github-output")
    v.add_argument("--summary")
    v.add_argument("--board-commit")
    v.add_argument("--tools-commit")
    v.add_argument("--result", help="write the result here as the bytes the attestation names (canonical JSON)")
    a = ap.parse_args(argv)
    try:
        return run(a, ap)
    except Unreadable as e:
        print("rederive: %s" % e, file=sys.stderr)
        return UNREADABLE


def run(a, ap):
    board = read_json(a.board)
    if a.cmd == "plan":
        ids, heads = plan(board, read_json(a.implementations))
        os.makedirs(a.out, exist_ok=True)
        for name, obj in (("ids.json", ids), ("heads.json", heads)):
            with open(os.path.join(a.out, name), "w", encoding="utf-8", newline="\n") as f:
                json.dump(obj, f, sort_keys=True)
        print("rederive plan: night %s, %d rows, %d with a commit" % (night(board), len(ids), sum(1 for x in heads.values() if isinstance(x, str))))
        return 0
    for x in (a.board_commit, a.tools_commit):
        if x is not None and not HEX40.fullmatch(x):
            ap.error("--board-commit and --tools-commit are 40 hex")
    res = verdict(board, read_json(a.rederived), a.board_commit, a.tools_commit)
    if a.result:
        with open(a.result, "wb") as f:
            f.write(result_bytes(res))
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8", newline="\n") as f:
            f.write("board_core=%s\ncore=%s\nverdict=%s\nnight=%s\n" % (res["board_core_sha256"], res["core"], res["verdict"], res["night"]))
            if "fresh" in res:
                f.write("own_cases=%d right of %d answers to %d cases\n" % (res["fresh"]["right"], res["fresh"]["answers"], res["fresh"]["cases"]))
    if a.summary:
        with open(a.summary, "a", encoding="utf-8", newline="\n") as f:
            f.write(md(res))
    print("TSUNAGI_REDERIVED %s %s %s %s" % (res["night"], res["board_core_sha256"], res["core"], res["verdict"]))
    if "fresh" in res:
        f = res["fresh"]
        print("TSUNAGI_OWN_CASES %d %d %d%s" % (f["cases"], f["right"], f["answers"],
                                                "" if "as_the_night" not in f else " as-the-night" if f["as_the_night"] else " not-as-the-night"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
