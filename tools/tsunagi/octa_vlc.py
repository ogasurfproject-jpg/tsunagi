#!/usr/bin/env python3
"""OCTA's live logs, graded every night by the same outside checker, and read a second time by a reader of our own.

    python3 tools/tsunagi/octa_vlc.py --out DIR [--day YYYY-MM-DD]     (one run on its own: DIR/octa_vlc.json)

OCTA (Matthew Moore, https://github.com/MattyIceMatrix/vlc-1, registry/live) is a decision point on Cloudflare that
every tool call of an AI office goes through. Two Workers keep two hash-chained logs per UTC day and per front door
(the office, and the public site): a journal of decisions and a witness of requests. Each night the author's own
workflow commits the previous day's four logs to the live-anchors branch, with each file's sha256 in anchors.jsonl,
his checker's grade of each (<log>.grade.json) and his reconcile of journal against witness (reconcile.json).

This row does not trust any of that; it repeats it. For one day (yesterday, UTC, unless --day), in order. Every request
is a GET to raw.githubusercontent.com with no redirects; nothing is sent, signed or written anywhere but a temporary
directory (and --out).
  1 checker   conformance.py of vlc-1 at the pinned commit, sha256 pinned. It is run as python3 -I, nothing installed.
  2 anchors   anchors.jsonl on live-anchors: the day's line for each of the four logs. A day not anchored yet (or a
              log missing from it) is a row not run, with the reason; two different lines for one log are a finding.
  3 logs      each log as committed under live/<day>/, whose sha256 must be the anchored export_sha256.
  4 adapter   the adapter the author graded that log with (named by its sha256 in <log>.grade.json) must be one of the
              OCTA adapters at the pinned commit, byte for byte, and one for that kind of log (journal or witness) at
              that front door (office or site). The grade.json must not be of a mutated log, its head must be END's
              hash, and the anchor's record count, event count and levels must be the log's and the grade's.
  5 grade     conformance.py --log <log> --adapter <adapter> --expect-prefix-head <anchored head>@<N> --json, as the
              author's README says to check a log against its anchor. N is the length the checker counts: the
              records before END, less the first record when the adapter roots the chain in it (integrity.root.kind
              canonical_first_record or field_of_first_record: the checker takes that record as the root and leaves
              it out of the body). An adapter whose root kind cannot be read, or an N under 1, is a row not run. Its levels are compared with the
              ones the author's grade.json states, and the head it reports must be the log's own END record's hash.
  6 controls  the same with two of the spec's own Annex A mutations (truncate-tail, flip-byte). Each must come out at
              L0: a check that cannot fail would be no check.
  7 reader    octa_read.py (beside this file, written from the published bytes, not from the author's tools) reads
              each front door's journal and witness: both chains recomputed (octa-chain.v1 and v2), END checked, and
              every answered request paired one to one with the decision it names, every shared field compared, and
              each log held to its door's shape (event class, producer, the day, integer sequence numbers, a witness
              record carrying every field of its decision). The head each END record carries (the hash before it)
              must be the anchored head.
  8 reconcile the author's reconcile.json for that front door must say what the reader found: the same end hashes,
              the same number of decisions and of answered requests, and nothing claimed but not witnessed or
              witnessed but not claimed.

ok is true only when every step held, every log graded at least L1 structural and L1 attested, and nothing the author
stated disagrees with what was recomputed here. A disagreement is kept in the row as found; nothing is rewritten.

What a row establishes: that the day's logs, as anchored, recompute, grade as stated under the author's own checker and
adapters, and that each decision in a journal was witnessed exactly once with the same content. What it does not: that
the office did what it was told (the journal records decisions, not actions), that the two Workers are independent
(one operator, one Cloudflare account, as the author says), or anything about a day the author has not anchored.
"""
import argparse, datetime, hashlib, importlib.util, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LV = _load("tsunagi_ledger_vlc", "ledger_vlc.py")    # http_get (GET only, fixed hosts, no redirects), sha, levels
OR = _load("tsunagi_octa_read", "octa_read.py")

SCHEMA = "hs-tsunagi-octa-vlc-v1"
RAW = "https://raw.githubusercontent.com/MattyIceMatrix/vlc-1/"
ANCHORS_URL = RAW + "live-anchors/anchors.jsonl"
PIN = {
    "repo": "https://github.com/MattyIceMatrix/vlc-1", "author": "Matthew Moore", "license": "MIT",
    "commit": "ee50625d9f52c2850b700cf07212de5cf16193a8",
    "checker": {"path": "conformance.py", "spec": "VLC-1 1.4.20-draft",
                "sha256": "8374c95ac8c64fccacef823aef7b33e24e3285ee07643ecef2b1d460c9071817"},
    # the OCTA journal and witness adapters at that commit: sha256 -> (path, the kind of log, the front door)
    "adapters": {
        "ffd3cbbf33ad292055c98d0454db729246ee6f121315b914d82cd853eadfa0fa": ("octa-edge.vlc1-adapter.v1.json", "journal", "office"),
        "b958c80eb21110ff7055233bd4758270a8daef61233021bdb1a8139dba616c7d": ("octa-edge.vlc1-adapter.v2.json", "journal", "office"),
        "06800ad7dde357e2cf531f77ac7ce9a5d5d6acbcd311edf4e393bf608727f206": ("octa-edge.vlc1-adapter.v3.json", "journal", "office"),
        "04b2c5c500bcba2903693c8fe0c0bca6741cf8b47e5e6d0eada25f41e5319c21": ("octa-edge-site.vlc1-adapter.v2.json", "journal", "site"),
        "e393460c5e65f8ee7c7141d882e423bb2963f289328bcaa982658e217be6eda8": ("octa-edge-site.vlc1-adapter.v3.json", "journal", "site"),
        "93d66503701e55d3ac971efade332b329ca378586aec7b0690a727c812dc09c9": ("octa-edge-site.vlc1-adapter.v4.json", "journal", "site"),
        "b560f686781b48d5737d31efc467d475a8971d2a6f0144e3d238879fea29a61b": ("octa-edge-witness.vlc1-adapter.v1.json", "witness", "office"),
        "eb9aacb864f6448a9ee4f09a3016dc10f9d9ff629fb0da3577d4d7bf7fc5089c": ("octa-edge-witness.vlc1-adapter.v2.json", "witness", "office"),
        "49b5bfca635d8ed2b8344bcbc94fcb9553575d4a736c4e6612b650aef73d196d": ("octa-witness-site.vlc1-adapter.v1.json", "witness", "site"),
        "3a5ecaf521596a2463382d363cb9d94e84bd04774f40998ca5884f8e9816bdd9": ("octa-witness-site.vlc1-adapter.v2.json", "witness", "site"),
    },
}
DOORS = (("office", "journal", "witness", "reconcile.json"), ("site", "site-journal", "site-witness", "site-reconcile.json"))
LIMITS = {"checker": 1 << 21, "anchors": 4 << 20, "log": 32 << 20, "json": 1 << 20, "adapter": 1 << 18}
CONTROLS = ("truncate-tail", "flip-byte")
# root kinds under which conformance.py takes the first record as the chain's root and leaves it out of the counted body
FIRST_RECORD_ROOTS = ("canonical_first_record", "field_of_first_record")
HEX64 = set("0123456789abcdef")


class _Stop(Exception):
    pass


def _get(get, url, limit, what):
    try:
        st, b = get(url, limit)
    except LV.NetError as x:
        raise _Stop("%s could not be fetched: %s" % (what, x))
    if st != 200:
        raise _Stop("%s answered HTTP %s" % (what, st))
    return b


def _hex64(x):
    return isinstance(x, str) and len(x) == 64 and set(x) <= HEX64


def anchored(raw, day):
    """{log: anchor line} for the day, and the problems (a line not JSON, two different lines for one log)."""
    out, probs = {}, []
    for i, ln in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        if not ln.strip():
            continue
        try:
            a = json.loads(ln)
        except ValueError:
            probs.append("anchors.jsonl line %d is not JSON" % i)
            continue
        if not isinstance(a, dict) or a.get("day") != day:
            continue
        log = a.get("log")
        if log in out and out[log] != a:
            probs.append("anchors.jsonl has two different lines for %s on %s" % (log, day))
        out.setdefault(log, a)
    return out, probs


def check(python, checker, adapter, log, prefix, mutation=None, timeout=LV.CHECK_TIMEOUT):
    """ledger_vlc.check, with the anchor given as --expect-prefix-head HEX@N instead of --expect-head."""
    d = os.path.dirname(log)
    argv = [python, "-I", checker, "--log", log, "--adapter", adapter, "--expect-prefix-head", prefix, "--json"]
    if mutation:
        argv += ["--mutate", mutation]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": d, "TMPDIR": d, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    try:
        r = subprocess.run(argv, cwd=d, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, None, "timeout after %ds" % timeout
    except OSError as x:
        return 127, None, str(x)[:300]
    try:
        rep = json.loads(r.stdout)
    except ValueError:
        rep = None
    return r.returncode, rep if isinstance(rep, dict) else None, (r.stderr or "").strip()[-300:]


def _last(b):
    """(the hash before END, END's own hash, END's event count, the number of records before END) as the log states
    them, or Nones."""
    lines = b.rstrip(b"\n").split(b"\n")
    try:
        r = json.loads(lines[-1].decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, None, None, None
    if not isinstance(r, dict) or r.get("class") != "END":
        return None, None, None, None
    return r.get("head"), r.get("hash"), r.get("records"), len(lines) - 1


def root_kind(adapter_bytes):
    """integrity.root.kind of an adapter, or None when it cannot be read."""
    try:
        k = json.loads(adapter_bytes.decode("utf-8"))["integrity"]["root"]["kind"]
    except (ValueError, UnicodeDecodeError, KeyError, TypeError):
        return None
    return k if isinstance(k, str) and k else None


def n_checked(records_before_end, kind):
    """The N for --expect-prefix-head: the records before END, less the root record when the chain is rooted in it."""
    return records_before_end - 1 if kind in FIRST_RECORD_ROOTS else records_before_end


def _yesterday():
    return (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)).isoformat()


def run(day=None, get=LV.http_get, python=None, pin=None, out_dir=None):
    """-> the octa_vlc row. Nothing outside makes it raise: a step that could not be done is a not run row with the
    reason, and a fault in this file is reported the same way rather than stopping the board."""
    pin, day = pin or PIN, day or _yesterday()
    t0 = time.time()
    row = {"schema": SCHEMA, "status": "not_run", "ok": False, "reason": None, "day": day,
           "pin": {"repo": pin["repo"], "commit": pin["commit"], "checker_sha256": pin["checker"]["sha256"],
                   "spec": pin["checker"]["spec"]},
           "anchors": None, "logs": None, "doors": None}
    try:
        with tempfile.TemporaryDirectory(prefix="tsunagi-octa-") as t:
            _run(row, t, day, get, python or sys.executable, pin, out_dir)
    except _Stop as x:
        row["reason"] = str(x)
    except Exception as x:   # a fault in this file must not stop the board; it is written down instead
        row["reason"] = "the board's OCTA step failed: %s: %s" % (type(x).__name__, str(x)[:200])
    row["seconds"] = round(time.time() - t0, 1)
    return row


def _run(row, t, day, get, python, pin, out_dir):
    keep = {}
    ck = _get(get, RAW + pin["commit"] + "/" + pin["checker"]["path"], LIMITS["checker"], "the checker")
    if LV.sha(ck) != pin["checker"]["sha256"]:
        raise _Stop("the checker is not the pinned one (sha256 %s)" % LV.sha(ck))
    checker = os.path.join(t, "conformance.py")
    with open(checker, "wb") as f:
        f.write(ck)
    anc_raw = _get(get, ANCHORS_URL, LIMITS["anchors"], "anchors.jsonl")
    anc, aprobs = anchored(anc_raw, day)
    row["anchors"] = {"sha256": LV.sha(anc_raw), "problems": aprobs}
    want = [log for d in DOORS for log in d[1:3]]
    missing = [log for log in want if log not in anc]
    if missing:
        raise _Stop("%s is not anchored yet for %s" % (", ".join(missing), day))
    base = RAW + "live-anchors/live/%s/" % day
    logs, raw_of, adapters, root_kinds = {}, {}, {}, {}
    for log in want:
        a = anc[log]
        b = _get(get, base + log + ".jsonl", LIMITS["log"], log)
        raw_of[log] = b
        L = {"export_sha256": LV.sha(b), "anchored_sha256": a.get("export_sha256"), "head": a.get("head"),
             "records_before_end": a.get("records_before_end"), "problems": []}
        logs[log] = L
        keep[log + ".jsonl"] = b
        if L["export_sha256"] != L["anchored_sha256"]:
            L["problems"].append("the committed file is not the anchored one")
        if not _hex64(L["head"]) or not isinstance(L["records_before_end"], int) or L["records_before_end"] < 1:
            L["problems"].append("the anchor carries no head and record count")
        L["end_head"], L["end_hash"], end_events, before_end = _last(b)
        if isinstance(L["records_before_end"], int) and L["records_before_end"] != before_end:
            L["problems"].append("the anchor says %s records before END, the log has %s" % (L["records_before_end"], before_end))
        if "events" in a and a.get("events") != end_events:
            L["problems"].append("the anchor says %r events, END says %r" % (a.get("events"), end_events))
        try:
            gj = json.loads(_get(get, base + log + ".grade.json", LIMITS["json"], log + ".grade.json"))
        except ValueError:
            gj = None
        gj = gj if isinstance(gj, dict) else {}
        L["stated"] = {"adapter": gj.get("adapter"), "adapter_sha256": gj.get("adapter_sha256"),
                       "structural_level": LV._level(gj, "structural_level"), "attested_level": LV._level(gj, "attested_level"),
                       "head": gj.get("head"), "mutation": gj.get("mutation")}
        if gj.get("mutation") is not None:
            L["problems"].append("the author's grade.json was made on a mutated log (%r)" % gj.get("mutation"))
        if gj.get("head") != L["end_hash"]:
            L["problems"].append("the head in the author's grade.json is not END's hash")
        for k, lk in (("structural", "structural_level"), ("attested", "attested_level")):
            if k in a and a.get(k) != L["stated"][lk]:
                L["problems"].append("the anchor says %s %r, the author's grade.json %r" % (k, a.get(k), L["stated"][lk]))
        ah = gj.get("adapter_sha256")
        ad = pin["adapters"].get(ah) if isinstance(ah, str) else None
        kind = "witness" if log.endswith("witness") else "journal"
        door = "site" if log.startswith("site") else "office"
        if ad is None:
            L["problems"].append("the adapter the author graded with is not one of the OCTA adapters at the pinned commit")
            continue
        if ad[1] != kind:
            L["problems"].append("the author graded this %s with an adapter for a %s" % (kind, ad[1]))
            continue
        if len(ad) > 2 and ad[2] != door:
            L["problems"].append("the author graded this %s %s with an adapter for the %s door" % (door, kind, ad[2]))
            continue
        L["adapter"] = ad[0]
        if ad[0] not in adapters:
            ab = _get(get, RAW + pin["commit"] + "/registry/live/adapters/" + ad[0], LIMITS["adapter"], ad[0])
            if LV.sha(ab) != gj.get("adapter_sha256"):
                raise _Stop("%s at the pinned commit is not the pinned one" % ad[0])
            root_kinds[ad[0]] = root_kind(ab)
            if root_kinds[ad[0]] is None:
                raise _Stop("%s has no readable integrity.root.kind, so the length to check the anchor at is not known" % ad[0])
            adapters[ad[0]] = os.path.join(t, ad[0])
            with open(adapters[ad[0]], "wb") as f:
                f.write(ab)
        path = os.path.join(t, log + ".jsonl")
        with open(path, "wb") as f:
            f.write(b)
        L["root_kind"] = root_kinds[ad[0]]
        if _hex64(L["head"]) and isinstance(L["records_before_end"], int):
            L["n_checked"] = n_checked(L["records_before_end"], L["root_kind"])
            if L["n_checked"] < 1:
                raise _Stop("%s on %s: the anchor holds %d record(s) before END, which leaves %d in the body the checker counts"
                            % (log, day, L["records_before_end"], L["n_checked"]))
            prefix = "%s@%d" % (L["head"], L["n_checked"])
        else:   # the anchor carries no head and count: already a problem above, and the grade cannot match it
            L["n_checked"] = None
            prefix = "%s@1" % ("0" * 64)
        code, rep, tail = check(python, checker, adapters[ad[0]], path, prefix)
        g = {"exit": code, "grade": LV.grade_of(rep), "structural_level": LV._level(rep, "structural_level"),
             "attested_level": LV._level(rep, "attested_level"), "head_reported": (rep or {}).get("head"),
             "adapter_sha256": (rep or {}).get("adapter_sha256"), "requirements": LV._requirements(rep)}
        if rep is None or code != 0:
            g["stderr_tail"] = tail
        L["grade"] = g
        keep[log + ".report.json"] = json.dumps(rep, indent=2).encode() if rep is not None else None
        L["agrees_with_stated"] = (g["structural_level"] == L["stated"]["structural_level"]
                                   and g["attested_level"] == L["stated"]["attested_level"])
        ctl = {}
        for mu in CONTROLS:
            cc, cr, _ = check(python, checker, adapters[ad[0]], path, prefix, mu)
            ctl[mu] = {"exit": cc, "structural_level": LV._level(cr, "structural_level"),
                       "attested_level": LV._level(cr, "attested_level")}
        L["controls"] = ctl
        L["controls_ok"] = all(v["exit"] == 0 and v["structural_level"] == 0 and v["attested_level"] == 0 for v in ctl.values())
    row["logs"] = logs
    doors = {}
    for door, jl, wl, rec in DOORS:
        r = OR.read(raw_of[jl], raw_of[wl], door=door, day=day)
        D = {"chain": r["chain"], "consistent": r["consistent"], "decisions": r["decisions"],
             "requests_answered_200": r["requests_answered_200"], "problems": r["journal_problems"] + r["witness_problems"],
             "decisions_not_witnessed": r["decisions_not_witnessed"][:20],
             "witnessed_naming_no_decision": r["witnessed_naming_no_decision"][:20],
             "field_differences": r["field_differences"][:20], "at_witness_minus_journal": r["at_witness_minus_journal"],
             "journal_end_hash": r["journal_end_hash"], "witness_end_hash": r["witness_end_hash"],
             "day_bound_by_chain": r["day_bound_by_chain"]}
        D["end_heads_are_the_anchored_heads"] = (logs[jl]["end_head"] == logs[jl]["head"] and logs[wl]["end_head"] == logs[wl]["head"]
                                                 and r["journal_end_hash"] == logs[jl]["end_hash"]
                                                 and r["witness_end_hash"] == logs[wl]["end_hash"])
        try:
            rc = json.loads(_get(get, base + rec, LIMITS["json"], rec))
        except ValueError:
            rc = None
        rc = rc if isinstance(rc, dict) else {}
        D["stated"] = {k: rc.get(k) for k in ("result", "chain", "decisions", "witnessed_answered_200")}
        D["stated"]["claimed_not_witnessed"] = len(rc.get("claimed_not_witnessed") or []) if isinstance(rc.get("claimed_not_witnessed"), list) else None
        D["stated"]["witnessed_not_claimed"] = len(rc.get("witnessed_not_claimed") or []) if isinstance(rc.get("witnessed_not_claimed"), list) else None
        D["reconcile_agrees"] = ((rc.get("result") == "consistent") == r["consistent"]
                                 and rc.get("day") == day and rc.get("kind") == door
                                 and rc.get("journal_head") == r["journal_end_hash"]
                                 and rc.get("witness_head") == r["witness_end_hash"]
                                 and rc.get("decisions") == r["decisions"]
                                 and rc.get("witnessed_answered_200") == r["requests_answered_200"]
                                 and D["stated"]["claimed_not_witnessed"] == len(r["decisions_not_witnessed"])
                                 and D["stated"]["witnessed_not_claimed"] == len(r["witnessed_naming_no_decision"]))
        doors[door] = D
    row["doors"] = doors
    row["status"] = "ran"
    row["ok"] = bool(not aprobs
                     and all(not L["problems"] and (L.get("grade") or {}).get("exit") == 0
                             and L["grade"]["structural_level"] and L["grade"]["attested_level"]
                             and L["grade"]["head_reported"] == L["end_hash"] and L["agrees_with_stated"] and L["controls_ok"]
                             for L in logs.values())
                     and all(D["consistent"] and D["end_heads_are_the_anchored_heads"] and D["reconcile_agrees"]
                             for D in doors.values()))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        for k, v in keep.items():
            if v is not None:
                with open(os.path.join(out_dir, k), "wb") as f:
                    f.write(v)


def summary(row):
    if row.get("status") != "ran":
        return "OCTA (VLC-1) %s: not run: %s" % (row.get("day"), row.get("reason"))
    parts = []
    for log, L in row["logs"].items():
        g = L.get("grade") or {}
        why = "; ".join(L["problems"]) or "exit %s" % g.get("exit")
        parts.append("%s %s%s" % (log, g.get("grade") or "not graded (%s)" % why,
                                  "" if L.get("agrees_with_stated", True) else " (the author's grade.json says otherwise)"))
    for door, D in row["doors"].items():
        parts.append("%s: %d decisions, %d answered, %s, reconcile %s" % (
            door, D["decisions"], D["requests_answered_200"], "paired one to one" if D["consistent"] else "NOT consistent",
            "agrees" if D["reconcile_agrees"] else "DISAGREES"))
    return "OCTA (VLC-1) %s at vlc-1 %s: %s; %s" % (row["day"], row["pin"]["commit"][:7], "; ".join(parts),
                                                  "ok" if row["ok"] else "NOT ok")


def board_row(row):
    """The row as the board keeps it in board.json: the checker's full requirements and stderr stay in the row's own
    artifact (octa_vlc.json), not on the board."""
    r = json.loads(json.dumps(row))
    for L in (r.get("logs") or {}).values():
        g = L.get("grade") if isinstance(L, dict) else None
        if isinstance(g, dict):
            g.pop("requirements", None)
            g.pop("stderr_tail", None)
    return r


def history_row(day, row):
    """One night, as history.json keeps it (the last HISTORY_KEEP nights)."""
    ran = row.get("status") == "ran"
    logs, doors = row.get("logs") or {}, row.get("doors") or {}
    return {"at": day, "day": row.get("day"), "status": row.get("status"), "ok": bool(row.get("ok")),
            "pin": (row.get("pin") or {}).get("commit"), "anchors_sha256": (row.get("anchors") or {}).get("sha256"),
            "levels": {k: [(L.get("grade") or {}).get("structural_level"), (L.get("grade") or {}).get("attested_level")]
                       for k, L in logs.items()} if ran else None,
            "doors": {d: {"decisions": D.get("decisions"), "answered": D.get("requests_answered_200"),
                          "consistent": bool(D.get("consistent")), "reconcile_agrees": bool(D.get("reconcile_agrees"))}
                      for d, D in doors.items()} if ran else None,
            "reason": None if ran else row.get("reason")}


def to_md(row, hist=None, show=7):
    pin = row.get("pin") or {}
    L = ["OCTA, the decision point an AI office's every tool call goes through ([vlc-1](%s), registry/live), graded every "
         "night on the previous UTC day by the author's own checker (`conformance.py` %s, sha256 `%s...`) and the author's own "
         "adapters, both pinned at vlc-1 `%s`, against the head the author anchored for each log; then read a second time by "
         "`octa_read.py`, written here from the published bytes, which pairs every answered request with the decision it names. "
         "Generated by `tools/tsunagi/octa_vlc.py`."
         % (pin.get("repo", PIN["repo"]), pin.get("spec", PIN["checker"]["spec"]), (pin.get("checker_sha256") or "")[:16],
            (pin.get("commit") or "")[:8]), ""]
    if row.get("status") != "ran":
        L.append("Tonight (%s): not run: %s" % (row.get("day"), row.get("reason")))
    else:
        L.append("Tonight (%s): **%s**." % (row.get("day"), "every step held" if row.get("ok") else "not every step held; board.json has each one"))
        L.append("")
        L.append("| log | grade | N checked | controls at L0 | the author's grade.json |")
        L.append("|---|---|---|---|---|")
        for k, v in (row.get("logs") or {}).items():
            g = v.get("grade") or {}
            L.append("| %s | %s | %s of %s before END | %s | %s |" % (
                k, g.get("grade") or "not graded (%s)" % ("; ".join(v.get("problems") or []) or "exit %s" % g.get("exit")),
                v.get("n_checked"), v.get("records_before_end"), "yes" if v.get("controls_ok") else "**no**",
                "agrees" if v.get("agrees_with_stated") else "**differs**"))
        L.append("")
        for d, D in (row.get("doors") or {}).items():
            L.append("- %s: %s decisions, %s answered, %s; the author's reconcile %s." % (
                d, D.get("decisions"), D.get("requests_answered_200"),
                "paired one to one" if D.get("consistent") else "**not paired one to one**",
                "agrees" if D.get("reconcile_agrees") else "**disagrees**"))
    if hist:
        L.append("")
        L.append("Last nights: " + ", ".join("%s %s" % (h.get("day") or h.get("at"), "ok" if h.get("ok") else
                                                        ("not run" if h.get("status") != "ran" else "NOT ok"))
                                            for h in hist[-show:]))
    L.append("")
    L.append("What a row establishes: that the day's logs, as anchored, recompute, grade as stated under the author's own "
             "checker and adapters, and that each decision in a journal was witnessed exactly once with the same content. "
             "What it does not: that the office did what it was told, that the two Workers are independent, or anything "
             "about a day the author has not anchored.")
    return L


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="writes octa_vlc.json, the four logs and the checker's reports")
    ap.add_argument("--day", help="the UTC day to read (default: yesterday)")
    a = ap.parse_args(argv)
    row = run(day=a.day, out_dir=a.out)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "octa_vlc.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(summary(row))
    return 0 if row["ok"] else (1 if row["status"] == "ran" else 3)


if __name__ == "__main__":
    sys.exit(main())
