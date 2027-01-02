#!/usr/bin/env python3
"""OCTA's live logs, graded every night by the same outside checker, and read a second time by a reader of our own.

    python3 tools/tsunagi/octa_vlc.py --out DIR [--day YYYY-MM-DD]     (one run on its own: DIR/octa_vlc.json)

OCTA (Matthew Moore, https://github.com/MattyIceMatrix/vlc-1, registry/live) is a decision point on Cloudflare that
every tool call of an AI office goes through. Two Workers keep two hash-chained logs per UTC day and per front door
(the office, and the public site): a journal of decisions and a witness of requests. Each night the author's own
workflow commits the previous day's four logs to the live-anchors branch, with each file's sha256 in anchors.jsonl,
his checker's grade of each (<log>.grade.json) and his reconcile of journal against witness (reconcile.json).

This row does not trust any of that; it repeats it. For one day (--day, else day_to_read), in order. Every request
is a GET to raw.githubusercontent.com with no redirects; nothing is sent, signed or written anywhere but a temporary
directory (and --out).
  1 checker   conformance.py of vlc-1 at the pinned commit, sha256 pinned. It is run as python3 -I, nothing installed.
  2 anchors   anchors.jsonl on live-anchors: the day's line for each of the four logs. A day not anchored yet (or a
              log missing from it) is a row not run, with the reason; two different lines for one log are a finding.
  2b absent   absent.jsonl on live-anchors: the author's own record of days a log did not exist (the witness answered 404;
              his claim, not signed by the witness). A front door whose journal and witness it both names for the day, with
              witness_http 404, neither in anchors.jsonl and neither committed under live/<day>/, is not graded and not
              counted either way; the row keeps each line's sha256 and checked_at (doors_absent), the board says
              ABSENT_SAYS of it as the author's record, and the other door is graded as on any day. One log of a door named
              and not the other, a named log that is anchored or committed, a status other than 404, two different lines
              for one log, or a line that is not JSON is a finding. Both doors named is a row not run, and so is an
              absent.jsonl that cannot be read. A log neither anchored nor named is "not anchored yet", as before.
  3 logs      each log as committed under live/<day>/, whose sha256 must be the anchored export_sha256.
  4 adapter   the adapter the author graded that log with (named by its sha256 in <log>.grade.json) must be one of the
              OCTA adapters pinned below, byte for byte (at the pinned commit, or at the commit an edition added later
              names), and one for that kind of log (journal or witness) at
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
              must be the anchored head. The loss a door declares in DROP records (from 2026-12-22 the site writes one into
              both its logs when an ask could not be confirmed) must be declared in both logs with the same total, and the
              board says DROP_SAYS of it, so a day with declared loss does not read like a day without.
              A text that can be read in two ways (a member named twice, a number no double can hold) is refused, in the
              logs and in every other file of the author's that this row reads.
  8 reconcile the author's reconcile.json for that front door must say what the reader found: the same end hashes,
              the same number of decisions and of answered requests, and nothing claimed but not witnessed or
              witnessed but not claimed.
  9 pairs     the author's own pairing, tools/reconcile_pairs_day.py of vlc-1 (with the reconcile_day.py it imports), at
              its own pinned commit (pin["pairs"], apart from the checker's), sha256 pinned, run as python3 -I on each front
              door's journal and witness. Its verdict, the decisions it finds not witnessed, the requests it finds naming
              no decision and, on a consistent door, the number it paired and the clock must be what the reader found.
 10 published the author's own pairs.json and site-pairs.json for the day, which his workflow live-evidence-pairs commits
              beside reconcile.json each night. They are not in anchors.jsonl, so the row keeps the sha256 it read. Each
              is read on its own and must say what the reader found (as step 9 reads the tool's output), and on every
              field the pinned tool writes it must say what that tool wrote here. Byte for byte is reported but not
              required: his workflow runs the tool of his main, which may later write more fields. A day he has not
              paired yet is written down as not stated, not as a fault.

 11 beacon    when a journal's EPOCH_START carries a drand beacon (octa-chain.v2 roots the chain in that record, so
              the beacon is bound by the chain), drand_beacon.py (byte for byte nenrin-verify's, sha256 pinned below) checks
              the round offline: the chain hash of drand's default network, pinned here, must be the one the beacon
              carries, so the public key is the record's; round_time, randomness and the BLS signature (py_ecc, installed
              from requirements/drand.txt by sha256), and two controls. The previous round's signature is the beacon's own
              previous_signature when it has one; otherwise it is read from api.drand.sh and kept in the row, so anyone can
              check the round again with no network. It needs no trust: the signature verifies under one previous
              signature only. From 2026-12-22, the first day OCTA's logs carry a beacon, all four logs are read (the
              journal and the witness of each front door), and each is said in one of five ways: held; NOT held, when
              what was checked does not hold; not checked, when it could not be checked (the relay could not be read
              for a v1 beacon, py_ecc is not installed, or the beacon names another drand network), with the reason;
              the log says no beacon (its EPOCH_START carries beacon_unavailable; its reason is copied, shortened); or
              no beacon written. A v2 beacon (octa.beacon.drand.v2, from 2026-12-28) must carry its own previous_signature,
              192 lowercase hex characters and not the signature: without it, or with another shape, it is NOT held and
              nothing is read from the relay. From 2026-12-28 a log with neither a v2 beacon nor beacon_unavailable is
              said to have neither. When a door's journal and witness carry different rounds, both rounds are said; the
              two logs start apart, so it is not a fault. The answer is kept in the row's "beacon" (and the rounds in
              "beacon_doors"); it does not change ok, the levels or any other step. A day before 2026-12-22 whose logs
              carry no beacon has no "beacon" in its row.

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
DB = _load("tsunagi_drand_beacon", "drand_beacon.py")  # step 11, byte for byte nenrin-verify's drand_beacon.py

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
        # the editions for site days that hold a DROP record (vlc-1 e528eda, 2026-12-22, flood-audit finding E-1). They
        # are not at the commit above, so each names the commit it is read at. The checker stays the pinned 1.4.20-draft:
        # e528eda adds an opt-in reader, and its revision history (SPEC.md Annex F) says a report without that option is
        # unchanged apart from spec. 1.4.20-draft already reads overflow_behaviour drop_counted and loss.interval
        # "position", which these editions use in place of block and interval_fields.
        "51b9d86dc1a63b4586fa661096ed5fa4d7a39fccfcb2ba7587c026a8551c35b2": ("octa-edge-site.vlc1-adapter.v5.json", "journal", "site",
                                                                             "e528edaa4c74cb9556c452e951c92e78079a8859"),
        "5c4b290a3f50c7d26e2f7afabd028cd99e9c34ae33e8ac82c99dcfc1c04de2f3": ("octa-witness-site.vlc1-adapter.v3.json", "witness", "site",
                                                                             "e528edaa4c74cb9556c452e951c92e78079a8859"),
    },
}
ABSENT_URL = RAW + "live-anchors/absent.jsonl"
# What the board says of a front door whose two logs the author's own absent.jsonl names for the day. It is the author's
# claim (not signed by the witness), so it is said as his, in the words agreed with him on 2026-12-23. One place to change.
ABSENT_SAYS = "the witness reported no such day"
# What the board says of a door whose logs declare loss in DROP records (the count is the author's upper bound).
DROP_SAYS = "the %s declared up to %d lost requests"
DOORS = (("office", "journal", "witness", "reconcile.json"), ("site", "site-journal", "site-witness", "site-reconcile.json"))
LIMITS = {"checker": 1 << 21, "anchors": 4 << 20, "absent": 1 << 20, "log": 32 << 20, "json": 1 << 20, "adapter": 1 << 18, "tool": 1 << 18}
CONTROLS = ("truncate-tail", "flip-byte")
# root kinds under which conformance.py takes the first record as the chain's root and leaves it out of the counted body
FIRST_RECORD_ROOTS = ("canonical_first_record", "field_of_first_record")
HEX64 = set("0123456789abcdef")
# step 9: the author's pairing (added to vlc-1 on 2026-12-20, commit dc272948ea18), pinned apart from the checker
PIN["pairs"] = {
    "commit": "dc272948ea186c7d6d5345dcc5e0b97f34e1e943",
    "tool": {"path": "tools/reconcile_pairs_day.py",
             "sha256": "a1764692381139c6b3e336e17e92a37bda0b3c2e852a9ac9e940173fe273d09f"},
    "lib": {"path": "tools/reconcile_day.py",
            "sha256": "92e2ad936f2285ff03c9a8198cdc6032962d20e21b6888626c08c30d84eac3a1"},
}
PAIRS_STATED = {"office": "pairs.json", "site": "site-pairs.json"}
# step 11: drand's default network (League of Entropy), its information as https://api.drand.sh/info served it. Not
# trusted: drand_beacon recomputes the chain hash from it and requires the beacon's own chain_hash.
DRAND_BEACON_SHA256 = "037832b72bb4943a19c33e649d853f82d2340435400f19bc5d2b250aac403316"   # drand_beacon.py beside this file (octa_beacon_test.py holds it to this)
DRAND_INFO_JSON = ('{"public_key":"868f005eb8e6e4ca0a47c8a77ceaa5309a47978a7c71bc5cce96366b5d7a569937c529eeda66c7293784a9402801af31",'  # gitleaks:allow (drand's public BLS key)
                   '"period":30,"genesis_time":1595431050,"hash":"8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce",'
                   '"groupHash":"176f93498eac9ca337150b46d21dd58673ea4e3581185f869672e59fa4cb390a","schemeID":"pedersen-bls-chained",'
                   '"metadata":{"beaconID":"default"}}')
DRAND_CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DRAND_RELAY = "https://api.drand.sh/public/%d"
DRAND_VERIFY = "py_ecc"    # the tests put an oracle here
JOURNALS = ("journal", "site-journal")
BEACON_LOGS = ("journal", "witness", "site-journal", "site-witness")   # step 11 reads all four from BEACON_FIRST_DAY
BEACON_FIRST_DAY = "2026-12-22"   # the first day OCTA's logs carry a beacon (v1); before it a log without one is silent
BEACON_V2_FROM = "2026-12-28"     # from this UTC day each log carries a v2 beacon, or beacon_unavailable when the relay failed
BEACON_V1, BEACON_V2 = "octa.beacon.drand.v1", "octa.beacon.drand.v2"
# step 11 says each log's beacon in one of these five ways, in the same words in the summary, board.json, history.json and
# BOARD.md. One place to change. NOT held is only for a check that found something that does not hold; a beacon that could
# not be checked (BEACON_UNCHECKED) is not checked: a night the relay was down is not a finding about the author's log.
BEACON_SAYS = {"held": "held", "not_held": "NOT held", "not_checked": "not checked", "unavailable": "the log says no beacon",
               "none": "no beacon written"}
BEACON_UNCHECKED = ("the drand relay could not be read", "the drand relay answered HTTP", "the drand relay's answer is not round",
                    "no previous round to read", "not drand's default network", "no_previous_signature",
                    "signature_not_checked:")
PAIRS_EXIT = {"consistent": 0, "divergent": 1}    # the exit his tool gives with each verdict (his workflow commits 0 and 1 only)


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
            a = OR.loads(ln)
        except OR.Unclear as e:
            probs.append("anchors.jsonl line %d: %s" % (i, e))
            continue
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


def absent_lines(raw, day):
    """{log: (line, sha256 of the line's bytes)} for the day from absent.jsonl, and the problems (a line not JSON or not an
    object, two different lines for one log on the day)."""
    out, probs = {}, []
    for i, lb in enumerate(raw.split(b"\n"), 1):
        lb = lb[:-1] if lb.endswith(b"\r") else lb
        if not lb.strip():
            continue
        try:
            a = OR.loads(lb)
        except OR.Unclear as e:
            probs.append("absent.jsonl line %d: %s" % (i, e))
            continue
        except (ValueError, UnicodeDecodeError):
            probs.append("absent.jsonl line %d is not JSON" % i)
            continue
        if not isinstance(a, dict):
            probs.append("absent.jsonl line %d is not an object" % i)
            continue
        if a.get("day") != day:
            continue
        log = a.get("log")
        if log in out and out[log][0] != a:
            probs.append("absent.jsonl has two different lines for %s on %s" % (log, day))
        out.setdefault(log, (a, LV.sha(lb)))
    return out, probs


def absent_doors(absent, anc, day):
    """{door: what the author's absent.jsonl says of it} for the doors it names on the day, and the problems. A door is
    left ungraded only when both its logs are named, each with witness_http 404 and neither anchored; one log named, or
    a line that says otherwise, is a finding."""
    doors, probs = {}, []
    for door, jl, wl, _ in DOORS:
        here = [log for log in (jl, wl) if log in absent]
        if not here:
            continue
        E = {"both": len(here) == 2, "logs": {}}
        for log in here:
            a, h = absent[log]
            E["logs"][log] = {"line_sha256": h, "checked_at": a.get("checked_at"), "witness_http": a.get("witness_http"),
                              "meaning": a.get("meaning")}
            if a.get("witness_http") != 404:
                probs.append("absent.jsonl says %s on %s is absent with witness_http %r, not 404" % (log, day, a.get("witness_http")))
            if type(a.get("checked_at")) is not int:
                probs.append("absent.jsonl names %s on %s with no checked_at time" % (log, day))
            if log in anc:
                probs.append("%s on %s is in absent.jsonl and in anchors.jsonl" % (log, day))
        if len(here) == 1:
            other = wl if here[0] == jl else jl
            probs.append("absent.jsonl names %s on %s but not %s: one log of the %s door absent" % (here[0], day, other, door))
        doors[door] = E
    return doors, probs

def check(python, checker, adapter, log, prefix, mutation=None, timeout=LV.CHECK_TIMEOUT):
    """ledger_vlc.check, with the anchor given as --expect-prefix-head HEX@N instead of --expect-head."""
    d = os.path.dirname(log)
    argv = [python, "-I", checker, "--log", log, "--adapter", adapter, "--expect-prefix-head", prefix, "--json"]
    if mutation:
        argv += ["--mutate", mutation]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": d, "TMPDIR": d, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    try:
        r = subprocess.run(argv, cwd=d, env=env, capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    except subprocess.TimeoutExpired:
        return 124, None, "timeout after %ds" % timeout
    except OSError as x:
        return 127, None, str(x)[:300]
    try:
        rep = json.loads(r.stdout)
    except ValueError:
        rep = None
    return r.returncode, rep if isinstance(rep, dict) else None, (r.stderr or "").strip()[-300:]


def pairs_run(python, tool, door, jpath, wpath, out, timeout=LV.CHECK_TIMEOUT):
    """the author's reconcile_pairs_day.py on one door: (exit, its JSON as bytes or None, stderr tail)"""
    d = os.path.dirname(out)
    argv = [python, "-I", tool, "--kind", door, "--journal", jpath, "--witness", wpath, "--out", out]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": d, "TMPDIR": d, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    try:
        r = subprocess.run(argv, cwd=d, env=env, capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    except subprocess.TimeoutExpired:
        return 124, None, "timeout after %ds" % timeout
    except OSError as x:
        return 127, None, str(x)[:300]
    b = open(out, "rb").read() if os.path.isfile(out) else None
    if os.name == "nt" and b is not None:   # the tool writes its JSON as text: Windows ends the lines with CRLF, every other system with LF
        b = b.replace(b"\r\n", b"\n")
    return r.returncode, b, (r.stderr or "").strip()[-300:]


def _ints(xs):
    return sorted(x for x in xs if type(x) is int)


def pairs_compare(code, b, r, door, day):
    """what the author's pairing says beside what the reader (octa_read.read, r) found, and whether they agree"""
    try:
        p = OR.loads(b) if b is not None else None
    except (ValueError, UnicodeDecodeError):
        p = None
    p = p if isinstance(p, dict) else {}
    cnw = p.get("claimed_not_witnessed") if isinstance(p.get("claimed_not_witnessed"), list) else None
    wnc = p.get("witnessed_not_claimed") if isinstance(p.get("witnessed_not_claimed"), list) else None
    fm = p.get("field_mismatch") if isinstance(p.get("field_mismatch"), list) else None
    clock = p.get("clock") if isinstance(p.get("clock"), dict) else {}
    P = {"exit": code, "verdict": p.get("verdict"), "paired": p.get("paired"),
         "claimed_not_witnessed": len(cnw) if cnw is not None else None,
         "witnessed_not_claimed": len(wnc) if wnc is not None else None,
         "field_mismatch": len(fm) if fm is not None else None,
         "clock": {"max_lag_s": clock.get("max_lag_s"), "witness_earlier": clock.get("witness_earlier")},
         "sha256": LV.sha(b) if b is not None else None}
    if code == 2:   # the author's tool could not pair (a chain, a sequence or END it does not accept): agrees only when
        P["agrees_with_reader"] = not r["consistent"]   # the reader did not find the door consistent either
        return P
    skews = [k for k, n in r["at_witness_minus_journal"].items() for _ in range(n)]
    agree = (code in (0, 1) and (code == 0) == (p.get("verdict") == "consistent")
             and p.get("day") == day and p.get("kind") == door and cnw is not None and wnc is not None and fm is not None
             and (p.get("verdict") == "consistent") == bool(r["consistent"])
             and _ints(x.get("decision_seq") for x in cnw if isinstance(x, dict)) == _ints(r["decisions_not_witnessed"])
             and _ints(x.get("decision_seq") for x in wnc if isinstance(x, dict) and x.get("why") == "no such decision")
             == _ints(r["witnessed_naming_no_decision"]))
    if agree and r["consistent"]:
        agree = (p.get("paired") == r["decisions"] == r["requests_answered_200"]
                 and clock.get("max_lag_s") == (max(skews) if skews else None)
                 and clock.get("witness_earlier") == sum(1 for x in skews if x < 0))
    P["agrees_with_reader"] = bool(agree)
    return P


def published_compare(sb, pb, r, door, day):
    """step 10: the author's committed pairs file, read on its own: beside the reader (as step 9 reads the tool's output),
    and beside what the pinned tool wrote here (pb), on every field that tool writes"""
    def obj(b):
        try:
            o = OR.loads(b) if b is not None else None
        except (ValueError, UnicodeDecodeError):
            o = None
        return o if isinstance(o, dict) else None
    p, o = obj(sb), obj(pb)
    code = PAIRS_EXIT.get(p.get("verdict")) if p is not None else None
    Q = pairs_compare(-1 if code is None else code, sb, r, door, day)
    both = p is not None and o is not None
    missing = sorted(k for k in o if k not in p) if both else None
    differ = sorted(k for k in o if k in p and p[k] != o[k]) if both else None
    return {"sha256": LV.sha(sb), "verdict": Q["verdict"], "paired": Q["paired"],
            "agrees_with_reader": bool(code is not None and Q["agrees_with_reader"]),
            "agrees_with_tool": bool(both and not missing and not differ),
            "fields_missing": missing, "fields_differ": differ,
            "fields_extra": sorted(k for k in p if k not in o) if both else None,
            "same_bytes": pb is not None and sb == pb}


def _last(b):
    """(the hash before END, END's own hash, END's event count, the number of records before END) as the log states
    them, or Nones."""
    lines = b.rstrip(b"\n").split(b"\n")
    try:
        r = OR.loads(lines[-1])
    except (ValueError, UnicodeDecodeError):
        return None, None, None, None
    if not isinstance(r, dict) or r.get("class") != "END":
        return None, None, None, None
    return r.get("head"), r.get("hash"), r.get("records"), len(lines) - 1


def root_kind(adapter_bytes):
    """integrity.root.kind of an adapter, or None when it cannot be read."""
    try:
        k = OR.loads(adapter_bytes)["integrity"]["root"]["kind"]
    except (ValueError, UnicodeDecodeError, KeyError, TypeError):
        return None
    return k if isinstance(k, str) and k else None


def n_checked(records_before_end, kind):
    """The N for --expect-prefix-head: the records before END, less the root record when the chain is rooted in it."""
    return records_before_end - 1 if kind in FIRST_RECORD_ROOTS else records_before_end


def beacon_of(raw):
    """the drand beacon in a journal's first record (EPOCH_START), or None"""
    first = raw.split(b"\n", 1)[0]
    try:
        r = OR.loads(first)
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(r, dict) and r.get("class") == "EPOCH_START" and isinstance(r.get("beacon"), dict):
        return r["beacon"]
    return None


def epoch_start(raw):
    """a log's first record when it is an EPOCH_START object, else None"""
    first = raw.split(b"\n", 1)[0]
    try:
        r = OR.loads(first)
    except (ValueError, UnicodeDecodeError):
        return None
    return r if isinstance(r, dict) and r.get("class") == "EPOCH_START" else None


def first_unclear(raw):
    """why a log's first record is JSON that cannot be read in one way only, or None"""
    try:
        OR.loads(raw.split(b"\n", 1)[0])
    except OR.Unclear as e:
        return str(e)
    except ValueError:
        return None
    return None


def _short(why):
    """the reason a log gives for having no beacon, as the board may hold it: plain letters, at most 80"""
    return "".join(c if c.isascii() and (c.isalnum() or c in " .,;()'-") else "?" for c in why.strip())[:80]


def beacon_step(raw, get, verify=None, day=None):
    """step 11 for one log: what its EPOCH_START says of a beacon and, for a beacon, what was checked and how it came
    out. None only for a log without any beacon word on a day before BEACON_FIRST_DAY (or with no day given)."""
    first = epoch_start(raw)
    has_b = first is not None and "beacon" in first
    has_u = first is not None and "beacon_unavailable" in first
    out = {"says": None, "version": None, "round": None, "unavailable": None, "expected": None, "chain_hash": None,
           "previous_signature": None, "previous_signature_from": None, "relay_answer_sha256": None,
           "problems": [], "check": None}
    late = day is not None and day >= BEACON_V2_FROM
    unclear = first_unclear(raw)
    if unclear is not None and (day is None or day >= BEACON_FIRST_DAY):   # one parser may see a beacon there, another none
        out["says"] = BEACON_SAYS["not_held"]
        out["problems"].append("the first record is not read: " + unclear)
        return out
    if not has_b and not has_u:
        if day is None or day < BEACON_FIRST_DAY:
            return None
        out["says"] = BEACON_SAYS["none"]
        if late:
            out["expected"] = "neither a v2 beacon nor beacon_unavailable, which every log carries from %s" % BEACON_V2_FROM
        return out
    if has_u and not has_b:
        u = first.get("beacon_unavailable")
        if isinstance(u, str) and u.strip():
            out["says"], out["unavailable"] = BEACON_SAYS["unavailable"], _short(u)
        else:
            out["says"] = BEACON_SAYS["not_held"]
            out["problems"].append("beacon_unavailable is not a reason in words")
        return out
    if has_u:
        out["problems"].append("the EPOCH_START carries both a beacon and beacon_unavailable")
    b = first.get("beacon")
    if not isinstance(b, dict):
        out["says"] = BEACON_SAYS["not_held"]
        out["problems"].append("the beacon is not an object")
        return out
    verify = DRAND_VERIFY if verify is None else verify
    v = b.get("v")
    out["version"] = v if v in (BEACON_V1, BEACON_V2) else None
    if late and v != BEACON_V2:
        out["expected"] = "a beacon that is not v2 on a day from %s, when v2 is expected" % BEACON_V2_FROM
    rnd = b.get("round") if type(b.get("round")) is int else None
    out["round"] = rnd
    out["chain_hash"] = b.get("chain_hash") if _hex64(b.get("chain_hash")) else None
    if out["chain_hash"] is None:
        out["problems"].append("the beacon carries no chain_hash of 64 lowercase hex characters")
        out["says"] = BEACON_SAYS["not_held"]
        return out
    if out["chain_hash"] != DRAND_CHAIN:
        out["problems"].append("not drand's default network: no chain information is pinned here for this chain hash")
        out["says"] = BEACON_SAYS["not_checked"] if not out["problems"][:-1] else BEACON_SAYS["not_held"]
        return out
    prev = None
    if v == BEACON_V2:      # v2 carries the previous signature itself: never read from the relay
        p = b.get("previous_signature")
        if "previous_signature" not in b:
            out["problems"].append("a v2 beacon without previous_signature")
        elif not (isinstance(p, str) and len(p) == 192 and set(p) <= HEX64):
            out["problems"].append("a v2 beacon whose previous_signature is not 192 lowercase hex characters")
        elif p == b.get("signature"):
            out["problems"].append("a v2 beacon whose previous_signature is its own signature")
        else:
            prev, out["previous_signature_from"] = p, "the beacon itself"
    elif "previous_signature" in b:
        prev, out["previous_signature_from"] = b.get("previous_signature"), "the beacon itself"
    elif rnd is None or rnd < 2:
        out["problems"].append("no previous round to read")
    else:
        try:
            st, body = get(DRAND_RELAY % (rnd - 1), LIMITS["json"])
        except LV.NetError as x:
            st, body = None, None
            out["problems"].append("the drand relay could not be read: %s" % str(x)[:200])
        if st is not None and st != 200:
            out["problems"].append("the drand relay answered HTTP %s" % st)
        elif body is not None:
            out["relay_answer_sha256"] = LV.sha(body)
            try:
                a = OR.loads(body)
            except (ValueError, UnicodeDecodeError):
                a = None
            if (isinstance(a, dict) and a.get("round") == rnd - 1 and isinstance(a.get("signature"), str)
                    and len(a["signature"]) == 192 and set(a["signature"]) <= HEX64):
                prev = a["signature"]
                out["previous_signature_from"] = "the drand relay api.drand.sh, round %d" % (rnd - 1)
            else:
                out["problems"].append("the drand relay's answer is not round %d with a signature" % (rnd - 1))
    if isinstance(prev, str) and len(prev) == 192 and set(prev) <= HEX64:
        out["previous_signature"] = prev
    if v == BEACON_V2 and prev is None:
        out["says"] = BEACON_SAYS["not_held"]
        return out
    rep = DB.check(b, json.loads(DRAND_INFO_JSON), prev, verify)
    out["check"] = {"ok": rep["ok"], "problems": rep["problems"], "signature_checked": rep["signature_checked"],
                    "signature_valid": rep["signature_valid"], "chain_hash_matches": rep["chain_hash"]["matches"],
                    "round_time_matches": rep["round_time"]["matches"],
                    "randomness_is_sha256_of_signature": rep["randomness_is_sha256_of_signature"],
                    "next_round_rejected": rep["controls"]["next_round_rejected"],
                    "altered_previous_rejected": rep["controls"]["altered_previous_rejected"]}
    if rep["ok"] and not out["problems"]:
        out["says"] = BEACON_SAYS["held"]
    else:   # NOT held only when something checked does not hold; else not checked, with the reason
        found = [p for p in rep["problems"] + out["problems"] if not p.startswith(BEACON_UNCHECKED)]
        out["says"] = BEACON_SAYS["not_held"] if found else BEACON_SAYS["not_checked"]
    return out


def beacon_rows(raw_of, day, get, verify=None):
    """step 11 over the logs read on the night (a door the author's absent.jsonl names is not): -> (beacon, beacon_doors)"""
    beacons = {}
    for log in BEACON_LOGS:
        if log not in raw_of:
            continue
        B = beacon_step(raw_of[log], get, verify, day)
        if B is not None:
            beacons[log] = B
    doors = {}
    for door, jl, wl, _ in DOORS:
        rj, rw = (beacons.get(jl) or {}).get("round"), (beacons.get(wl) or {}).get("round")
        if rj is not None and rw is not None:
            doors[door] = {"journal_round": rj, "witness_round": rw, "same_round": rj == rw}
    return beacons, doors


def beacon_log_word(log, B):
    """one log's step 11 in words: the same words wherever the board says it"""
    says = B.get("says")
    c = B.get("check") or {}
    why = "; ".join((c.get("problems") or []) + (B.get("problems") or []))[:200]
    head = "%s beacon%s%s" % (log, " " + {BEACON_V1: "v1", BEACON_V2: "v2"}[B["version"]] if B.get("version") else "",
                              " round %s" % B["round"] if B.get("round") is not None else "")
    if says == BEACON_SAYS["held"]:
        tail = says + " (BLS checked offline)"
    elif says == BEACON_SAYS["unavailable"]:
        tail = "%s (%s)" % (says, B.get("unavailable"))
    elif says == BEACON_SAYS["none"]:
        tail = says
    elif says == BEACON_SAYS["not_checked"]:
        tail = "%s (%s)" % (says, why or "no reason given")
    else:
        tail = "%s (%s%s)" % (says, "signature not checked: " if c and not c.get("signature_checked") else "", why or "not checked")
    return "%s: %s%s" % (head, tail, "; %s" % B["expected"] if B.get("expected") else "")


def _beacon_word(row):
    bs = row.get("beacon") or {}
    if not bs:
        return None
    w = [beacon_log_word(log, bs[log]) for log in BEACON_LOGS if log in bs]
    w += [beacon_log_word(log, B) for log, B in sorted(bs.items()) if log not in BEACON_LOGS]
    for door, R in sorted((row.get("beacon_doors") or {}).items()):
        if not R.get("same_round"):
            w.append("%s: the journal's beacon is round %s and the witness's round %s (the two logs start apart; not a fault)"
                     % (door, R.get("journal_round"), R.get("witness_round")))
    return "; ".join(w)


def day_to_read(now=None):
    """The day before the UTC day it was twelve hours ago. The author anchors a day's four logs on the next one (between
    00:45 and 06:44 UTC for 2026-12-16 to 20), and the board is meant to run in the evening, UTC. On 2026-12-22 GitHub
    started the previous evening's board at 02:24, and the row asked for a day that was not anchored yet; twelve hours
    keep such a run on the day it was meant to read."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return ((now - datetime.timedelta(hours=12)).date() - datetime.timedelta(days=1)).isoformat()


def run(day=None, get=LV.http_get, python=None, pin=None, out_dir=None):
    """-> the octa_vlc row. Nothing outside makes it raise: a step that could not be done is a not run row with the
    reason, and a fault in this file is reported the same way rather than stopping the board."""
    pin, day = pin or PIN, day or day_to_read()
    t0 = time.time()
    row = {"schema": SCHEMA, "status": "not_run", "ok": False, "reason": None, "day": day,
           "pin": {"repo": pin["repo"], "commit": pin["commit"], "checker_sha256": pin["checker"]["sha256"],
                   "spec": pin["checker"]["spec"],
                   "pairs": ({"commit": pin["pairs"]["commit"], "tool_sha256": pin["pairs"]["tool"]["sha256"],
                              "lib_sha256": pin["pairs"]["lib"]["sha256"]} if pin.get("pairs") else None),
                   "adapters_at": {ad[0]: ad[3] for ad in pin["adapters"].values() if len(ad) > 3} or None},
           "anchors": None, "absent": None, "doors_absent": None, "logs": None, "doors": None}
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
    ptool = None
    if pin.get("pairs"):   # step 9's tool and the module it imports, side by side as in vlc-1's tools/
        pd = os.path.join(t, "pairs-tools")
        os.makedirs(pd)
        for part in ("tool", "lib"):
            q = pin["pairs"][part]
            b = _get(get, RAW + pin["pairs"]["commit"] + "/" + q["path"], LIMITS["tool"], q["path"].rsplit("/", 1)[-1])
            if LV.sha(b) != q["sha256"]:
                raise _Stop("%s is not the pinned one (sha256 %s)" % (q["path"], LV.sha(b)))
            with open(os.path.join(pd, q["path"].rsplit("/", 1)[-1]), "wb") as f:
                f.write(b)
        ptool = os.path.join(pd, pin["pairs"]["tool"]["path"].rsplit("/", 1)[-1])
    anc_raw = _get(get, ANCHORS_URL, LIMITS["anchors"], "anchors.jsonl")
    anc, aprobs = anchored(anc_raw, day)
    row["anchors"] = {"sha256": LV.sha(anc_raw), "problems": aprobs}
    base = RAW + "live-anchors/live/%s/" % day
    # step 2b: the author's own record of days a log did not exist. A door it names is not graded and not counted either
    # way; the other door is still graded. Anything short of both logs named, 404, unanchored and uncommitted is a finding.
    ab_raw = _get(get, ABSENT_URL, LIMITS["absent"], "absent.jsonl")
    absent, abprobs = absent_lines(ab_raw, day)
    gone, dprobs = absent_doors(absent, anc, day)
    abprobs += dprobs
    row["absent"] = {"sha256": LV.sha(ab_raw), "problems": abprobs}
    row["doors_absent"] = gone
    for door, E in gone.items():
        for log in E["logs"]:
            try:
                st, _ = get(base + log + ".jsonl", LIMITS["log"])
            except LV.NetError as x:
                raise _Stop("live/%s/%s.jsonl could not be asked for: %s" % (day, log, x))
            if st == 200:
                abprobs.append("absent.jsonl names %s on %s, and live/%s/%s.jsonl is committed" % (log, day, day, log))
            elif st != 404:
                raise _Stop("live/%s/%s.jsonl answered HTTP %s" % (day, log, st))
    if len(gone) == len(DOORS):
        raise _Stop("absent.jsonl names both front doors on %s (%s, by the author's own record); nothing to grade" % (day, ABSENT_SAYS))
    want = [log for d in DOORS if d[0] not in gone for log in d[1:3]]
    missing = [log for log in want if log not in anc]
    if missing:
        raise _Stop("%s is not anchored yet for %s" % (", ".join(missing), day))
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
            gj = OR.loads(_get(get, base + log + ".grade.json", LIMITS["json"], log + ".grade.json"))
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
            at = ad[3] if len(ad) > 3 else pin["commit"]   # an edition added after the pinned commit is read at its own
            ab = _get(get, RAW + at + "/registry/live/adapters/" + ad[0], LIMITS["adapter"], ad[0])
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
    beacons, bdoors = beacon_rows(raw_of, day, get)     # step 11 (a door the author's absent.jsonl names is not read)
    if beacons:
        row["beacon"] = beacons
    if bdoors:
        row["beacon_doors"] = bdoors
    doors = {}
    for door, jl, wl, rec in DOORS:
        if door in gone:
            continue
        r = OR.read(raw_of[jl], raw_of[wl], door=door, day=day)
        D = {"chain": r["chain"], "consistent": r["consistent"], "decisions": r["decisions"],
             "requests_answered_200": r["requests_answered_200"], "problems": r["journal_problems"] + r["witness_problems"],
             "decisions_not_witnessed": r["decisions_not_witnessed"][:20],
             "witnessed_naming_no_decision": r["witnessed_naming_no_decision"][:20],
             "field_differences": r["field_differences"][:20], "at_witness_minus_journal": r["at_witness_minus_journal"],
             "journal_end_hash": r["journal_end_hash"], "witness_end_hash": r["witness_end_hash"],
             "day_bound_by_chain": r["day_bound_by_chain"], "drop": r["drop"]}
        D["end_heads_are_the_anchored_heads"] = (logs[jl]["end_head"] == logs[jl]["head"] and logs[wl]["end_head"] == logs[wl]["head"]
                                                 and r["journal_end_hash"] == logs[jl]["end_hash"]
                                                 and r["witness_end_hash"] == logs[wl]["end_hash"])
        try:
            rc = OR.loads(_get(get, base + rec, LIMITS["json"], rec))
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
        if ptool:
            pw = os.path.join(t, "pairs-" + door)
            os.makedirs(pw)
            for log in (jl, wl):
                with open(os.path.join(pw, log + ".jsonl"), "wb") as f:
                    f.write(raw_of[log])
            code, pb, ptail = pairs_run(python, ptool, door, os.path.join(pw, jl + ".jsonl"), os.path.join(pw, wl + ".jsonl"),
                                        os.path.join(pw, PAIRS_STATED[door]))
            Pr = pairs_compare(code, pb, r, door, day)
            if code not in (0, 1):
                Pr["stderr_tail"] = ptail
            try:
                st, sb = get(base + PAIRS_STATED[door], LIMITS["json"])
            except LV.NetError as x:
                raise _Stop("%s could not be fetched: %s" % (PAIRS_STATED[door], x))
            if st == 404:      # the author has not paired this day (yet)
                Pr["stated"], Pr["stated_agrees"], Pr["published"] = None, None, None
            elif st != 200:
                raise _Stop("%s answered HTTP %s" % (PAIRS_STATED[door], st))
            else:
                Pr["stated"] = LV.sha(sb)
                Pr["stated_agrees"] = pb is not None and sb == pb
                Pr["published"] = published_compare(sb, pb, r, door, day)     # step 10
            D["pairs"] = Pr
            keep[PAIRS_STATED[door] + ".ours"] = pb
        else:
            D["pairs"] = None
        doors[door] = D
    row["doors"] = doors
    row["status"] = "ran"
    row["ok"] = bool(not aprobs and not abprobs
                     and all(not L["problems"] and (L.get("grade") or {}).get("exit") == 0
                             and L["grade"]["structural_level"] and L["grade"]["attested_level"]
                             and L["grade"]["head_reported"] == L["end_hash"] and L["agrees_with_stated"] and L["controls_ok"]
                             for L in logs.values())
                     and all(D["consistent"] and D["end_heads_are_the_anchored_heads"] and D["reconcile_agrees"]
                             and _pairs_fine(D["pairs"]) and not D["drop"]["problems"]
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
        Pr = D.get("pairs")
        pairs = "" if Pr is None else ", the author's pairing %s; %s" % (
            "agrees" if Pr["agrees_with_reader"] else "DISAGREES (%s, exit %s)" % (Pr.get("verdict"), Pr.get("exit")),
            _published_word(Pr))
        dw = _drop_word(door, D)
        parts.append("%s: %d decisions, %d answered, %s, reconcile %s%s%s" % (
            door, D["decisions"], D["requests_answered_200"], "paired one to one" if D["consistent"] else "NOT consistent",
            "agrees" if D["reconcile_agrees"] else "DISAGREES", pairs, "" if dw is None else ", " + dw))
    parts += [_absent_word(door, E) for door, E in sorted((row.get("doors_absent") or {}).items())]
    parts += ["absent.jsonl: %s" % p for p in (row.get("absent") or {}).get("problems") or []]
    bw = _beacon_word(row)
    if bw:
        parts.append(bw)
    return "OCTA (VLC-1) %s at vlc-1 %s: %s; %s" % (row["day"], row["pin"]["commit"][:7], "; ".join(parts), _verdict(row))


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


def _graded(row):
    """the doors graded on the night (a door the author's absent.jsonl names is not)"""
    return sorted((row.get("doors") or {}).keys())


def _verdict(row):
    """ok / NOT ok, and never a plain ok when a door was not graded: a missing door must not read as a green one"""
    if not row.get("ok"):
        return "NOT ok"
    gone = sorted((row.get("doors_absent") or {}).keys())
    return "ok" if not gone else "ok at the %s door only; %s not graded" % (" and ".join(_graded(row)), " and ".join(gone))


def _absent_word(door, E):
    """what the board says of a door the author's absent.jsonl names: his claim, said as his"""
    if E.get("both"):
        at = sorted({x.get("checked_at") for x in (E.get("logs") or {}).values() if type(x.get("checked_at")) is int})
        return "%s: %s, by the author's own record (absent.jsonl%s); not graded and not counted" % (
            door, ABSENT_SAYS, ", checked_at %s" % ", ".join(str(x) for x in at) if at else "")
    return "%s: only %s is in the author's absent.jsonl (a finding); not graded" % (door, ", ".join(sorted(E.get("logs") or {})))


def _drop_word(door, D):
    """the loss a graded door declares in DROP records, or None on a day with none"""
    d = D.get("drop") or {}
    if d.get("problems"):
        return "DROP records that do not agree (%s)" % "; ".join(d["problems"])[:300]
    if d.get("lost"):
        return DROP_SAYS % (door, d["lost"])
    return None


def _pairs_fine(P):
    """steps 9 and 10 held at a door: no step 9, or the pairing agrees with the reader and his committed file (when there
    is one) agrees with the reader and with the pinned tool"""
    if P is None:
        return True
    Q = P.get("published")
    return bool(P.get("agrees_with_reader") and (Q is None or (Q.get("agrees_with_reader") and Q.get("agrees_with_tool"))))


def _published_word(P):
    """step 10 in a few words"""
    Q = P.get("published")
    if Q is None:
        return "his pairs file not committed"
    if Q.get("agrees_with_reader") and Q.get("agrees_with_tool"):
        return "his committed file agrees" + ("" if Q.get("same_bytes") else " (not byte for byte%s)" % (
            ": he writes %s too" % ", ".join(Q["fields_extra"]) if Q.get("fields_extra") else ""))
    return "his committed file " + " and ".join(
        x for x in (None if Q.get("agrees_with_reader") else "DISAGREES with the reader",
                    None if Q.get("agrees_with_tool") else "is NOT what the pinned tool writes (%s)" % ", ".join(
                        (Q.get("fields_missing") or []) + (Q.get("fields_differ") or []) or ["unreadable"])) if x)


def _pairs_word(P):
    """the author's pairing (steps 9 and 10) in a few words: agrees / disagrees, and his committed file"""
    if not isinstance(P, dict):
        return None
    return "%s; %s" % ("agrees" if P.get("agrees_with_reader") else "disagrees (%s, exit %s)" % (P.get("verdict"), P.get("exit")),
                       _published_word(P))


def history_row(day, row):
    """One night, as history.json keeps it (the last HISTORY_KEEP nights)."""
    ran = row.get("status") == "ran"
    logs, doors = row.get("logs") or {}, row.get("doors") or {}
    return {"at": day, "day": row.get("day"), "status": row.get("status"), "ok": bool(row.get("ok")),
            "pin": (row.get("pin") or {}).get("commit"), "anchors_sha256": (row.get("anchors") or {}).get("sha256"),
            "levels": {k: [(L.get("grade") or {}).get("structural_level"), (L.get("grade") or {}).get("attested_level")]
                       for k, L in logs.items()} if ran else None,
            "doors": {d: {"decisions": D.get("decisions"), "answered": D.get("requests_answered_200"),
                          "consistent": bool(D.get("consistent")), "reconcile_agrees": bool(D.get("reconcile_agrees")),
                          "pairs": _pairs_word(D.get("pairs")),
                          "lost": (D.get("drop") or {}).get("lost"),
                          "drop_agrees": not (D.get("drop") or {}).get("problems")}
                      for d, D in doors.items()} if ran else None,
            "doors_absent": sorted((row.get("doors_absent") or {}).keys()) or None,
            "absent_problems": len((row.get("absent") or {}).get("problems") or []) or None,
            "beacon": {log: B.get("says") for log, B in (row.get("beacon") or {}).items()} or None if ran else None,
            "reason": None if ran else row.get("reason")}


def _later_word(at):
    """the adapter editions pinned at a later commit than the checker's, in a few words"""
    if not isinstance(at, dict) or not at:
        return ""
    by = {}
    for name, c in sorted(at.items()):
        by.setdefault(str(c)[:8], []).append("`%s`" % name)
    return " (%s)" % "; ".join("%s at `%s`" % (", ".join(v), c) for c, v in sorted(by.items()))


def _night_word(h):
    """one night of history in a word or two; a night with a door not graded never reads as a plain ok"""
    if h.get("status") != "ran":
        return "not run"
    gone = h.get("doors_absent") or []
    word = "ok" if h.get("ok") else "NOT ok"
    if not gone:
        return word
    return "%s at the %s door only (%s: %s)" % (word, " and ".join(sorted(h.get("doors") or {})), " and ".join(gone), ABSENT_SAYS)


def to_md(row, hist=None, show=7):
    pin = row.get("pin") or {}
    L = ["OCTA, the decision point an AI office's every tool call goes through ([vlc-1](%s), registry/live), graded every "
         "night on the previous UTC day by the author's own checker (`conformance.py` %s, sha256 `%s...`) and the author's own "
         "adapters, both pinned at vlc-1 `%s`%s, against the head the author anchored for each log; then read a second time by "
         "`octa_read.py`, written here from the published bytes, which pairs every answered request with the decision it names. "
         "Generated by `tools/tsunagi/octa_vlc.py`."
         % (pin.get("repo", PIN["repo"]), pin.get("spec", PIN["checker"]["spec"]), (pin.get("checker_sha256") or "")[:16],
            (pin.get("commit") or "")[:8], _later_word(pin.get("adapters_at"))), ""]
    if row.get("status") != "ran":
        L.append("Tonight (%s): not run: %s" % (row.get("day"), row.get("reason")))
    else:
        gone = sorted((row.get("doors_absent") or {}).keys())
        L.append("Tonight (%s): **%s**." % (row.get("day"), (
            "every step held" if not gone else "every step held at the %s door; the %s door was not graded" % (
                " and ".join(_graded(row)), " and ".join(gone))) if row.get("ok") else "not every step held; board.json has each one"))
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
            pw = _pairs_word(D.get("pairs"))
            L.append("- %s: %s decisions, %s answered, %s; the author's reconcile %s%s." % (
                d, D.get("decisions"), D.get("requests_answered_200"),
                "paired one to one" if D.get("consistent") else "**not paired one to one**",
                "agrees" if D.get("reconcile_agrees") else "**disagrees**",
                "" if pw is None else "; the author's pairing (`reconcile_pairs_day.py`, vlc-1 `%s`) %s" % (
                    ((row.get("pin") or {}).get("pairs") or {}).get("commit", "")[:8],
                    pw if _pairs_fine(D.get("pairs")) else "**%s**" % pw)))
            dw = _drop_word(d, D)
            if dw:
                L.append("  - %s." % (dw if not (D.get("drop") or {}).get("problems") else "**%s**" % dw))
        for d, E in sorted((row.get("doors_absent") or {}).items()):
            L.append("- %s." % (_absent_word(d, E) if E.get("both") else "**%s**" % _absent_word(d, E)))
        for p in (row.get("absent") or {}).get("problems") or []:
            L.append("- absent.jsonl: **%s**." % p)
    bw = _beacon_word(row) if row.get("status") == "ran" else None
    if bw:
        L.append("")
        L.append("- drand beacon (step 11, apart from ok and the levels): %s." % bw)
    if hist:
        L.append("")
        L.append("Last nights: " + ", ".join("%s %s" % (h.get("day") or h.get("at"), _night_word(h)) for h in hist[-show:]))
    L.append("")
    L.append("What a row establishes: that the day's logs, as anchored, recompute, grade as stated under the author's own "
             "checker and adapters, and that each decision in a journal was witnessed exactly once with the same content. "
             "What it does not: that the office did what it was told, that the two Workers are independent, or anything "
             "about a day the author has not anchored.")
    return L


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="writes octa_vlc.json, the four logs and the checker's reports")
    ap.add_argument("--day", help="the UTC day to read (default: day_to_read)")
    a = ap.parse_args(argv)
    row = run(day=a.day, out_dir=a.out)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "octa_vlc.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(summary(row))
    return 0 if row["ok"] else (1 if row["status"] == "ran" else 3)


if __name__ == "__main__":
    sys.exit(main())
