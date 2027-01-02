#!/usr/bin/env python3
"""TSUNAGI re-derivation receipts: who made which night's board again, read from the attestation of their own run.

tsunagi-rederive.yml ends by attesting its result (rederive.py, schema hs-tsunagi-rederivation-v1) with actions/attest:
the subject is the result's bytes (canonical JSON), and the predicate is the same result. The Sigstore certificate of
that attestation names the repository that called the workflow, the workflow file and commit it ran, the run and its
attempt, and whether the runner was GitHub's own. A row of ops/tsunagi/rederivations.json only points at it:

    {"repo": "owner/name", "subject_sha256": "<64 hex>"}
    {"repo": "owner/name", "subject_sha256": "<64 hex>", "bundle": "ops/tsunagi/rederivations/<64 hex>.json"}

The second form is for a private repository, whose attestation the public API does not serve: its bundle is added to
this repository in the same pull request. Nothing else in a row is believed. Every night the seal job (read only):

  1. takes the bundle (from the file, else GET /repos/<repo>/attestations/sha256:<subject_sha256>);
  2. reads the result from the statement's predicate and checks that its canonical bytes have the subject's sha256;
  3. has `gh attestation verify` check the bundle against those bytes, the repository, the signer workflow and the
     predicate type, then reads the certificate's fields itself, because the command's flags do not bind it to one run:
     issuer, sourceRepositoryURI is the row's repository, buildSignerURI is this repository's tsunagi-rederive.yml,
     buildSignerDigest is the result's tools_commit and a commit of this repository's history, runnerEnvironment is
     github-hosted, runInvocationURI is a run of the row's repository (run id and attempt are kept);
  4. recomputes the night's board core from the result's board_commit (board_core.py) and compares. A result made with
     an older definition of the core (core_schema, REDERIVE.md section 1) is named and not compared: make it again with
     the tools of today.

Each row becomes, in the seal job's output and on BOARD.md (field names in FIELD_NAMES of this file):
  named        the certificate checks passed (a row that is not named is not shown as a re-derivation, only counted)
  hand         the owner of the calling repository (from sourceRepositoryOwnerURI)
  self         hand is this project's own organization: shown as self, never counted as an outside re-derivation
  public_tlog  the attestation has a timestamp from the public Rekor log; false for a private repository's attestation
               (named, no public clock)
  night, run, core, verdict, board_commit, mismatches   from the result; run is runInvocationURI
  agrees       named, verdict same, and core is the night's board core recomputed here
  why          a sentence

What a row does not establish: that the calling repository's owner is independent of anyone, or that the night's
corpora are right. It shows that a GitHub hosted run of that repository, running this workflow at a commit of this
repository, attested that result.

One run is one row: a line that repeats an earlier line, or names a run (run id and attempt) an earlier line already
names, is dropped and listed with the reason. A file that cannot be read, nothing readable from the seal job, or
GitHub's API not answering (after API_TRIES tries; a 404 is an answer) is never read as no lines: render keeps the
section of the night before and writes how it read the receipts to rederivations_read.json beside BOARD.md, which
night_alarm.py turns into a red night (the API on run_board.FETCH_RED_NIGHTS UTC days in a row, the rest at once).

  rederive_receipts.py check  --rows FILE --repo-dir DIR       prints receipts=<packed>, receipts_sha256=<sha>
  rederive_receipts.py render --board-md FILE                 reads RECEIPTS and RECEIPTS_SHA256 from the environment
  rederive_receipts.py pr     --head SHA --repo-dir DIR       a pull request's file at SHA (read as data), as the next
                                                              night would read it; exit 1 when it is red
The named rows are then counted under REDERIVATION_RULES.md by tally_rederivations.py (new and established hands,
unconfirmed, disputed and resolved cells, and their history) in the keep job, which runs no outside code.
Standard library, git and gh (preinstalled on GitHub's runners). The API is read with the job's read-only token.
"""
import argparse, atexit, base64, datetime, gzip, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOME_OWNER = "ogasurfproject-jpg"
HOME = HOME_OWNER + "/tsunagi"
WF = ".github/workflows/tsunagi-rederive.yml"
PREDICATE = "https://github.com/ogasurfproject-jpg/tsunagi/blob/main/tools/tsunagi/REDERIVE.md#rederivation-v1"
SUBJECT_NAME = "tsunagi-rederivation.json"
ISSUER = "https://token.actions.githubusercontent.com"
REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
HEX40, HEX64 = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}")
DAY = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}")
VERDICTS = ("same", "differs", "not_re_derivable")
START, END = "<!-- tsunagi:rederived:start -->", "<!-- tsunagi:rederived:end -->"
MAX_ROWS = 200
FIELD_NAMES = ("named", "hand", "self", "public_tlog", "night", "run", "core", "verdict", "board_commit", "mismatches",
               "agrees", "why", "repo", "subject_sha256", "run_id", "run_attempt", "signer_sha", "tlog_time", "night_core",
               "unanswered")
STATE = "rederivations_read.json"   # beside BOARD.md: how tonight's receipts were read, for night_alarm.py
API_TRIES, API_WAIT = 4, (5, 15, 45)   # one question and up to three more, after these waits (seconds)
ROW_FORM = '{"repo": "owner/name", "subject_sha256": "<64 hex>"}'


class Unanswered(Exception):
    """GitHub's API did not answer (no connection, a timeout, 429, a 5xx, a rate limit), after every try."""


def _load(name):
    spec = importlib.util.spec_from_file_location("tsunagi_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def row_ok(r):
    if not isinstance(r, dict) or not ({"repo", "subject_sha256"} <= set(r) <= {"repo", "subject_sha256", "bundle"}):
        return False
    if not (isinstance(r["repo"], str) and REPO.fullmatch(r["repo"]) and ".." not in r["repo"]):
        return False
    if not (isinstance(r["subject_sha256"], str) and HEX64.fullmatch(r["subject_sha256"])):
        return False
    return "bundle" not in r or r["bundle"] == "ops/tsunagi/rederivations/%s.json" % r["subject_sha256"]


def read_rows(raw):
    """(rows, problems) from the bytes of rederivations.json. rows is None when the file cannot be read at all (it is
    then not read as no rows: the section of the night before stays, and the night is red). problems says what is
    wrong, each with how to put it right; rows that are not in the form are counted, not read, and are a problem too."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return None, ["it starts with a byte order mark: save it as UTF-8 without one"]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, ["it is not UTF-8: save it as UTF-8"]
    if not text.strip():
        return None, ["it is empty: a file with no rows is []"]
    try:
        rows = json.loads(text)
    except ValueError as x:
        where = (" at line %d, column %d" % (x.lineno, x.colno)) if hasattr(x, "lineno") else ""
        return None, ["it is not JSON (%s%s): rows are separated by one comma, and there is none after the last" % (getattr(x, "msg", "error"), where)]
    if not isinstance(rows, list):
        return None, ["it is not a JSON list: it is [ the rows, separated by commas ]"]
    problems = []
    if len(rows) > MAX_ROWS:
        problems.append("it has %d rows, more than %d; the rows after row %d are not read" % (len(rows), MAX_ROWS, MAX_ROWS))
    for i, r in enumerate(rows[:MAX_ROWS]):
        if not row_ok(r):
            problems.append("row %d is not in the form %s (or with \"bundle\": \"ops/tsunagi/rederivations/<the same 64 hex>.json\")" % (i + 1, ROW_FORM))
    return rows[:MAX_ROWS], problems


def same_rows(rows):
    """(rows, dropped): a row that repeats an earlier row (same repository and subject) is dropped before anything is
    fetched for it."""
    keep, dropped, seen = [], [], {}
    for i, r in enumerate(rows):
        k = (r["repo"].lower(), r["subject_sha256"]) if row_ok(r) else None
        if k is not None and k in seen:
            dropped.append({"row": i + 1, "repo": r["repo"], "subject_sha256": r["subject_sha256"],
                            "why": "the same row as row %d" % seen[k]})
            continue
        if k is not None:
            seen[k] = i + 1
        keep.append(r)
    return keep, dropped


def one_per_run(seen):
    """(seen, dropped): one run is one row. A named row whose run (run id and attempt) an earlier named row already
    names is dropped, so that a run is shown once and counted once. (A run belongs to one repository, and the
    certificate's repository is the row's, so the repository is part of the key only as a matter of form.)"""
    keep, dropped, runs = [], [], {}
    for s in seen:
        k = (str(s.get("repo")).lower(), s.get("run_id"), s.get("run_attempt")) if s.get("named") else None
        if k is not None and k in runs:
            dropped.append({"repo": s.get("repo"), "subject_sha256": s.get("subject_sha256"),
                            "why": "run %s attempt %s is already the row of %s" % (k[1], k[2], runs[k])})
            continue
        if k is not None:
            runs[k] = s.get("repo")
        keep.append(s)
    return keep, dropped


def api_get(api, path, token=None):
    """The JSON the API answers, or None when it answered that there is nothing to read (404, a refusal for that
    repository, a body that is not JSON). Raises Unanswered when it did not answer after API_TRIES tries: a night when
    GitHub is down is not a night when the attestation is missing."""
    last = ""
    for i in range(API_TRIES):
        if i:
            time.sleep(API_WAIT[min(i - 1, len(API_WAIT) - 1)])
        req = urllib.request.Request(api + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "tsunagi-receipts"})
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(8 << 20)
        except urllib.error.HTTPError as x:
            limited = x.code == 403 and (x.headers or {}).get("x-ratelimit-remaining") == "0"
            if x.code == 429 or x.code >= 500 or limited:
                last = "HTTP %d" % x.code
                continue
            return None
        except (urllib.error.URLError, OSError) as x:
            last = type(x).__name__
            continue
        try:
            return json.loads(body)
        except ValueError:
            return None
    raise Unanswered("%s, %d tries" % (last or "no answer", API_TRIES))


def statement_of(bundle):
    """The in-toto statement inside a Sigstore bundle's DSSE envelope, or None."""
    try:
        env = bundle["dsseEnvelope"]
        if env.get("payloadType") != "application/vnd.in-toto+json":
            return None
        return json.loads(base64.b64decode(env["payload"], validate=True))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def result_of(statement, subject):
    """(result, bytes) when the statement is a rederivation of that subject and its predicate has the subject's bytes."""
    if not isinstance(statement, dict) or statement.get("predicateType") != PREDICATE:
        return None, None
    subj = [s for s in statement.get("subject") or [] if isinstance(s, dict)]
    if not any(s.get("name") == SUBJECT_NAME and (s.get("digest") or {}).get("sha256") == subject for s in subj):
        return None, None
    res = statement.get("predicate")
    if not isinstance(res, dict) or res.get("schema") != "hs-tsunagi-rederivation-v1":
        return None, None
    raw = canonical(res).encode("utf-8")
    if hashlib.sha256(raw).hexdigest() != subject:
        return None, None
    return res, raw


def gh_verify(path, bundle_path, repo):
    """The JSON gh attestation verify prints for this file and bundle, bound to the repository, the signer workflow and
    the predicate type; None when it does not verify."""
    try:
        p = subprocess.run(["gh", "attestation", "verify", path, "--bundle", bundle_path, "--repo", repo,
                            "--signer-workflow", HOME + "/" + WF, "--predicate-type", PREDICATE, "--format", "json"],
                           capture_output=True, text=True, timeout=180, encoding="utf-8")
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def is_ours(repo_dir, sha):
    """Whether sha is a commit of this repository's main history that holds tsunagi-rederive.yml."""
    try:
        a = subprocess.run(["git", "-C", repo_dir, "merge-base", "--is-ancestor", sha, "HEAD"], capture_output=True, timeout=60)
        b = subprocess.run(["git", "-C", repo_dir, "cat-file", "-e", "%s:%s" % (sha, WF)], capture_output=True, timeout=60)
        return a.returncode == 0 and b.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def night_core(repo_dir, commit):
    """(board_core_sha256, night, why) of the board at commit of this repository."""
    try:
        raw = subprocess.run(["git", "-C", repo_dir, "show", "%s:ops/tsunagi/board.json" % commit],
                             capture_output=True, timeout=120).stdout
        b = json.loads(raw)
        return _load("board_core").core_sha256(b), (b.get("measured_at") or "")[:10], None
    except (OSError, ValueError, subprocess.SubprocessError) as x:
        return None, None, "the board at %s could not be read here (%s)" % (commit[:12], type(x).__name__)


def cert_check(v, repo, res, ours):
    """(ok, why, fields) from one entry of gh attestation verify's JSON, read field by field (certck)."""
    vr = (v or {}).get("verificationResult") or {}
    cert = (vr.get("signature") or {}).get("certificate") or {}
    want_sign = "https://github.com/%s/%s@" % (HOME, WF)
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/actions/runs/([0-9]{1,13})/attempts/([0-9]{1,4})",
                     str(cert.get("runInvocationURI") or ""))
    own = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]{1,100})", str(cert.get("sourceRepositoryOwnerURI") or ""))
    bad = []
    if cert.get("issuer") != ISSUER: bad.append("issuer")
    if cert.get("sourceRepositoryURI") != "https://github.com/" + repo: bad.append("sourceRepositoryURI")
    if not str(cert.get("buildSignerURI") or "").startswith(want_sign): bad.append("buildSignerURI")
    if cert.get("buildSignerDigest") != res.get("tools_commit") or not ours(str(cert.get("buildSignerDigest") or "")): bad.append("buildSignerDigest")
    if cert.get("runnerEnvironment") != "github-hosted": bad.append("runnerEnvironment")
    if not m or m.group(1) != repo: bad.append("runInvocationURI")
    if not own or repo.split("/")[0].lower() != own.group(1).lower(): bad.append("sourceRepositoryOwnerURI")
    tl = []
    for t in vr.get("verifiedTimestamps") or []:
        if isinstance(t, dict) and t.get("type") == "Tlog":
            try:
                tl.append(datetime.datetime.fromisoformat(str(t.get("timestamp")).replace("Z", "+00:00")).astimezone(datetime.timezone.utc))
            except (ValueError, TypeError):
                pass
    fields = {"hand": own.group(1) if own else None, "run": cert.get("runInvocationURI") if m else None,
              "run_id": int(m.group(2)) if m else None, "run_attempt": int(m.group(3)) if m else None,
              "signer_sha": cert.get("buildSignerDigest"), "public_tlog": bool(tl),
              "tlog_time": min(tl).strftime("%Y-%m-%dT%H:%M:%SZ") if tl else None}
    return (not bad), ("certificate: " + ", ".join(bad)) if bad else "", fields


def check_row(r, get_bundles, verify, ours, core_of):
    """One receipt in the FIELD_NAMES form."""
    out = {k: None for k in FIELD_NAMES}
    out.update({"named": False, "self": False, "public_tlog": False, "agrees": False, "mismatches": [], "unanswered": False})
    if not row_ok(r):
        out["why"] = "the row is not in the form rederivations.json takes"
        return out
    out.update({"repo": r["repo"], "subject_sha256": r["subject_sha256"]})
    try:
        bundles = get_bundles(r)
    except Unanswered as x:
        out["unanswered"] = True
        out["why"] = "GitHub's attestation API did not answer (%s); the row is read again on the next night" % x
        return out
    if not bundles:
        out["why"] = "no attestation of this subject could be read"
        return out
    why = "no attestation of this subject is a rederivation result signed by %s" % WF
    for b in bundles:
        res, raw = result_of(statement_of(b), r["subject_sha256"])
        if res is None:
            continue
        vj = verify(raw, b, r["repo"])
        if not isinstance(vj, list) or not vj:
            why = "gh attestation verify did not verify the bundle for this repository and workflow"
            continue
        ok, w, f = False, "", {}
        for v in vj:
            ok, w, f = cert_check(v, r["repo"], res, ours)
            if ok:
                break
        if not ok:
            why = w
            continue
        out.update(f)
        out["named"] = True
        out["self"] = (f["hand"] or "").lower() == HOME_OWNER.lower()
        for k in ("night", "core", "verdict", "board_commit"):
            out[k] = res.get(k)
        out["mismatches"] = res.get("mismatches") if isinstance(res.get("mismatches"), list) else []
        if not (isinstance(res.get("board_commit"), str) and HEX40.fullmatch(res["board_commit"])
                and isinstance(res.get("core"), str) and HEX64.fullmatch(res["core"]) and res.get("verdict") in VERDICTS
                and isinstance(res.get("night"), str) and DAY.fullmatch(res["night"])):
            out["why"] = "named, but the result is not in the form rederive.py writes"
            return out
        now = _load("board_core").SCHEMA
        if res.get("core_schema", "hs-tsunagi-board-core-v1") != now:   # results before v2 do not say it
            out["why"] = ("named; made with an older definition of the board core than %s, so it is not compared; "
                          "make it again with tools_commit of today's main" % now)
            return out
        core, day, cw = core_of(res["board_commit"])
        out["night_core"] = core
        if core is None:
            out["why"] = "named; " + cw
        elif day != res["night"]:
            out["why"] = "named; the board at %s is of %s, not %s" % (res["board_commit"][:12], day, res["night"])
        elif res["verdict"] == "same" and res["core"] == core:
            out["agrees"] = True
            out["why"] = "named; made the night's board core again"
        else:
            out["why"] = "named; reports %s, core %s; the night's board core is %s" % (res["verdict"], res["core"][:16], core[:16])
        return out
    out["why"] = why
    return out


def pack(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii"), hashlib.sha256(raw).hexdigest()


def unpack(text, sha):
    try:
        raw = gzip.decompress(base64.b64decode(text, validate=True))
        if hashlib.sha256(raw).hexdigest() != sha or len(raw) > (1 << 20):
            return None
        return json.loads(raw)
    except (ValueError, OSError, EOFError):
        return None


def counts(seen):
    named = [s for s in seen if s.get("named")]
    outside = [s for s in named if not s.get("self")]
    return {"outside_public": sum(1 for s in outside if s.get("public_tlog")),
            "outside_public_agree": sum(1 for s in outside if s.get("public_tlog") and s.get("agrees")),
            "outside_no_public_clock": sum(1 for s in outside if not s.get("public_tlog")),
            "self": len(named) - len(outside), "not_named": len(seen) - len(named)}


def tally_of(seen, today):
    """The named rows through tally_rederivations.py (REDERIVATION_RULES.md): which hands are new or established, and
    which cells are unconfirmed, disputed or resolved. Rows that are not named never reach it (rule 1). Each row carries
    night_core, the core of the very board it re-derived, recomputed here from its board_commit: a UTC day can have more
    than one board (<day>.2.board.txt), so the day alone does not name a board. A row whose board could not be read here
    has no night_core, and the tally lists it as dropped."""
    rows = [s for s in seen if s.get("named") and isinstance(s.get("night"), str) and isinstance(s.get("run"), str)]
    return _load("tally_rederivations").tally({"today": today, "rows": rows})


def table_row(s, tr, plain):
    """One named row as BOARD.md shows it; tr is its row in the tally, or {}."""
    link = "[%s](https://github.com/%s/actions/runs/%d/attempts/%d)" % (s["run_id"], s["repo"], s["run_id"], s["run_attempt"])
    hand = tr.get("hand_status") or ("self" if s.get("self") else "not counted")
    clock = "public, %s" % plain(s.get("tlog_time"), 30) if s.get("public_tlog") else "named, no public clock"
    return "| %s | `%s` | %s | %s | %s | %s | %s |" % (plain(s.get("night"), 20), plain(s["repo"], 100), plain(hand, 20), link,
                                                     plain(tr.get("verdict") or s.get("verdict"), 30), clock,
                                                     ("agrees" if s.get("agrees") else "disagrees") + ": " + plain(s.get("why"), 160))


def render(seen, plain, today=None, dropped=(), problems=()):
    import datetime as _dt
    today = today or _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    seen, again = one_per_run(seen)
    dropped = list(dropped) + again
    c = counts(seen)
    t = tally_of(seen, today)
    lines = [START, "## Re-derived by", "",
             "Runs that made a night's board again from the commits that night's board names (tools/tsunagi/REDERIVE.md), each "
             "read from the Sigstore certificate of its own attestation every night, and counted under "
             "tools/tsunagi/REDERIVATION_RULES.md (%s). Counted as outside: runs of a repository outside this project's "
             "organization whose attestation is in the public Rekor log (%d, of which %d agree). Named but with no public "
             "clock (a private repository): %d. This project's own runs (self, never counted): %d. Rows that could not be "
             "named, not shown: %d." % (plain(t.get("rules"), 40), c["outside_public"], c["outside_public_agree"],
                                        c["outside_no_public_clock"], c["self"], c["not_named"]), ""]
    if dropped:
        lines += ["Rows dropped because they repeat a row or a run already read, so that a run counts once (%d): %s." % (
            len(dropped), "; ".join(plain("%s: %s" % (d.get("repo"), d.get("why")), 160) for d in dropped[:20])), ""]
    if problems:
        lines += ["ops/tsunagi/rederivations.json has rows that are not read, so tonight's run is red (%d): %s." % (
            len(problems), "; ".join(plain(x, 200) for x in list(problems)[:10])), ""]
    rows = [s for s in seen if s.get("named")]
    if not rows:
        lines += ["None yet.", END]
        return "\n".join(lines) + "\n"
    status = {(r.get("run"), r.get("night")): r for r in t.get("rows") or []}
    lines += ["| night | by | hand | run | verdict | clock | read back |", "|---|---|---|---|---|---|---|"]
    for s in sorted(rows, key=lambda x: (str(x.get("night")), str(x.get("repo")), str(x.get("run_id")), str(x.get("run_attempt")))):
        lines.append(table_row(s, status.get((s.get("run"), s.get("night"))) or {}, plain))
    cells = t.get("cells") or {}
    lines += ["", "Cells reported as different (%d): an unconfirmed discrepancy is one new hand on one night; disputed needs a "
              "second independent hand, the same hand on another night, or an established hand; a resolved dispute stays "
              "7 nights." % len(cells), ""]
    if cells:
        lines += ["| implementation | corpus | state | since | why |", "|---|---|---|---|---|"]
        for k, v in sorted(cells.items()):
            impl, _, corpus = k.partition("|")
            extra = (" (resolved %s)" % plain(v.get("resolved"), 20)) if v.get("state") == "resolved" else ""
            lines.append("| `%s` | `%s` | %s%s | %s | %s |" % (plain(impl, 120), plain(corpus, 120), plain(v.get("state"), 20), extra,
                                                            plain(v.get("since"), 20), plain(v.get("reason"), 120)))
    hist = [h for h in t.get("history") or [] if isinstance(h.get("night"), str)]
    if hist:
        lines += ["", "History (never shortened):", ""]
        for h in hist[-50:]:
            impl, _, corpus = str(h.get("cell")).partition("|")
            lines.append("- %s `%s` on `%s` %s" % (plain(h.get("night"), 20), plain(impl, 120), plain(corpus or "(row)", 120), plain(h.get("event"), 20)))
    lines.append(END)
    return "\n".join(lines) + "\n"


def put_section(md, section):
    if START in md and END in md and md.index(START) < md.index(END):
        return md[:md.index(START)] + section + md[md.index(END) + len(END):].lstrip("\n")
    return md.rstrip("\n") + "\n\n" + section


def read_state(path):
    try:
        st = json.load(open(path, encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def board_beside(d):
    """(board_sha256, UTC day) of board.json in the directory of BOARD.md, the board the keep job has just kept."""
    try:
        b = json.load(open(os.path.join(d, "board.json"), encoding="utf-8"))
        return b.get("board_sha256"), str(b.get("measured_at") or "")[:10] or None
    except (OSError, ValueError, AttributeError):
        return None, None


def next_state(prev, read, board_sha, day, why, problems):
    """How tonight's receipts were read, for night_alarm.py. read is ok, file (rederivations.json could not be read),
    seal (nothing readable came from the seal job) or api (GitHub's API did not answer). The UTC days in a row on which
    the API did not answer are counted as run_board.py counts a row that could not fetch."""
    st = {"schema": "hs-tsunagi-receipts-read-v1", "board_sha256": board_sha, "night": day, "read": read, "why": why,
          "problems": list(problems)}
    if read == "api":
        a = prev.get("api")    # only a night the API did not answer writes it, so a night that read it ends the count
        if not (isinstance(a, dict) and isinstance(a.get("last"), str) and isinstance(a.get("nights"), int)):
            a = {"since": day, "last": day, "nights": 1}
        elif a["last"] != day:
            a = dict(a, last=day, nights=a["nights"] + 1)
        st["api"] = a
    return st


def pr_report(raw, base_rows, get_bundles, verify, ours, core_of, plain):
    """(lines, red): what a pull request's rederivations.json would be on the next night. raw is the file's bytes in
    the pull request (None when it removes the file), base_rows the rows already on main."""
    lines, red = ["## ops/tsunagi/rederivations.json in this pull request", ""], []
    if raw is None:
        return lines + ["**Red.** The pull request removes the file. Put it back; a file with no rows is []."], True
    rows, problems = read_rows(raw)
    for x in problems:
        red.append("The file: " + x + ".")
    if rows is None:
        return lines + ["**Red.** " + " ".join(red), "", "Nothing else is checked until the file can be read."], True
    _, dropped = same_rows(rows)
    for d in dropped:
        red.append("Row %d is %s: take it out." % (d["row"], d["why"]))
    have = {(r["repo"].lower(), r["subject_sha256"]) for r in base_rows if row_ok(r)}
    repeat = {d["row"] for d in dropped}
    new = [(i + 1, r) for i, r in enumerate(rows) if row_ok(r) and (r["repo"].lower(), r["subject_sha256"]) not in have
           and i + 1 not in repeat]
    gone = [r for r in base_rows if row_ok(r) and (r["repo"].lower(), r["subject_sha256"]) not in
            {(x["repo"].lower(), x["subject_sha256"]) for x in rows if row_ok(x)}]
    if gone:
        lines += ["The pull request takes out %d row(s) already on main: %s. A row that disagrees stays; say why in the "
                  "pull request." % (len(gone), ", ".join("`%s`" % plain(r["repo"], 100) for r in gone)), ""]
    if not new:
        lines += ["No new row.", ""]
    seen = []
    for n, r in new:
        s = check_row(r, get_bundles, verify, ours, core_of)
        seen.append(s)
        if s["unanswered"]:
            red.append("Row %d (`%s`): %s. Run this check again later." % (n, plain(r["repo"], 100), plain(s["why"], 200)))
        elif not s["named"]:
            red.append("Row %d (`%s`): %s. The repo is the repository that ran the workflow, and subject_sha256 is the result "
                       "sha256 its last job printed." % (n, plain(r["repo"], 100), plain(s["why"], 200)))
        else:
            lines += ["Row %d (`%s`): named, %s; %s. On BOARD.md, after the next night (the hand's status and the counts come "
                      "from every row of that night):" % (n, plain(r["repo"], 100), "self" if s["self"] else "outside",
                                                           "agrees" if s["agrees"] else "disagrees"),
                      "", "| night | by | hand | run | verdict | clock | read back |", "|---|---|---|---|---|---|---|",
                      table_row(s, {}, plain), ""]
    _, again = one_per_run(seen)
    for d in again:
        red.append("`%s`: %s: take one of the rows out." % (plain(d["repo"], 100), plain(d["why"], 200)))
    if red:
        lines += ["**Red.**", ""] + ["- " + x for x in red]
    else:
        lines += ["**Readable.** Every new row is named; the next night's board reads it the same way."]
    return lines, bool(red)


def git_blob(repo_dir, ref, path, cap=1 << 20):
    """The bytes of path at ref (a commit already fetched), None when it is not there or is larger than cap."""
    try:
        n = subprocess.run(["git", "-C", repo_dir, "cat-file", "-s", "%s:%s" % (ref, path)], capture_output=True, text=True, timeout=60, encoding="utf-8")
        if n.returncode != 0 or int(n.stdout.strip() or 0) > cap:
            return None
        b = subprocess.run(["git", "-C", repo_dir, "cat-file", "blob", "%s:%s" % (ref, path)], capture_output=True, timeout=60)
        return b.stdout if b.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--rows", required=True); c.add_argument("--repo-dir", required=True)
    c.add_argument("--api", default=os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    r = sub.add_parser("render"); r.add_argument("--board-md", required=True)
    q = sub.add_parser("pr"); q.add_argument("--head", required=True); q.add_argument("--repo-dir", required=True)
    q.add_argument("--api", default=os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    a = ap.parse_args(argv)
    if a.cmd in ("check", "pr"):
        tok = os.environ.get("GH_TOKEN")
        td = tempfile.mkdtemp(prefix="receipts-")
        atexit.register(shutil.rmtree, td, True)
        down = []

        def from_api(row):
            if down:
                raise Unanswered("not asked again tonight: the API did not answer for %s" % down[0])
            try:
                d = api_get(a.api, "/repos/%s/attestations/sha256:%s" % (row["repo"], row["subject_sha256"]), tok)
            except Unanswered:
                down.append(row["repo"])
                raise
            return [x.get("bundle") for x in (d or {}).get("attestations") or [] if isinstance(x, dict) and isinstance(x.get("bundle"), dict)][:20]

        def verify(raw, bundle, repo):
            fp, bp = os.path.join(td, SUBJECT_NAME), os.path.join(td, "bundle.json")
            open(fp, "wb").write(raw)
            open(bp, "w", encoding="utf-8", newline="\n").write(json.dumps(bundle))
            return gh_verify(fp, bp, repo)
        ours = lambda s: bool(HEX40.fullmatch(s)) and is_ours(a.repo_dir, s)
        core_of = lambda cm: night_core(a.repo_dir, cm)
    if a.cmd == "check":
        raw = open(a.rows, "rb").read() if os.path.exists(a.rows) else b"[]"
        rows, problems = read_rows(raw)
        payload = {"schema": "hs-tsunagi-receipts-v2", "unreadable": rows is None, "problems": problems, "dropped": [], "receipts": []}
        for x in problems:
            print("receipts: %s: %s" % (a.rows, x), file=sys.stderr)
        if rows is not None:
            rows, dropped = same_rows(rows)

            def get_bundles(row):
                if "bundle" in row:
                    p = os.path.join(a.repo_dir, row["bundle"])
                    try:
                        return [json.load(open(p, encoding="utf-8"))]
                    except (OSError, ValueError):
                        return []
                return from_api(row)
            seen, again = one_per_run([check_row(x, get_bundles, verify, ours, core_of) for x in rows])
            payload.update(receipts=seen, dropped=dropped + again)
            for s in seen:
                print("receipt %s %s: %s" % (s.get("repo"), "named" if s["named"] else "not named", s["why"]), file=sys.stderr)
        text, sha = pack(payload)
        print("receipts=%s\nreceipts_sha256=%s" % (text, sha))
        return 0
    if a.cmd == "pr":
        if not HEX40.fullmatch(a.head):
            print("pr: --head is a 40 hex commit"); return 2
        base = os.path.join(a.repo_dir, "ops/tsunagi/rederivations.json")
        base_rows, _ = read_rows(open(base, "rb").read()) if os.path.exists(base) else ([], [])

        def get_bundles(row):
            if "bundle" in row:      # the pull request's own file, read as data from its commit
                b = git_blob(a.repo_dir, a.head, row["bundle"])
                try:
                    return [json.loads(b)] if b is not None else []
                except ValueError:
                    return []
            return from_api(row)
        rb = _load("run_board")
        lines, red = pr_report(git_blob(a.repo_dir, a.head, "ops/tsunagi/rederivations.json"), base_rows or [], get_bundles,
                               verify, ours, core_of, lambda t, n: rb.plain(t, n))
        print("\n".join(lines))
        return 1 if red else 0
    data = unpack(os.environ.get("RECEIPTS", ""), os.environ.get("RECEIPTS_SHA256", ""))
    d = os.path.dirname(os.path.abspath(a.board_md))
    prev, (bsha, day) = read_state(os.path.join(d, STATE)), board_beside(d)
    if isinstance(data, list):
        data = {"receipts": data}
    seen = data.get("receipts") if isinstance(data, dict) else None
    problems = [str(x) for x in data.get("problems") or []] if isinstance(data, dict) and isinstance(data.get("problems"), list) else []
    if not isinstance(seen, list) or not all(isinstance(s, dict) and set(FIELD_NAMES) <= set(s) for s in seen):
        read, why = "seal", "nothing readable came from the seal job"
    elif data.get("unreadable"):
        read, why = "file", "ops/tsunagi/rederivations.json could not be read: " + "; ".join(problems)
    elif any(s.get("unanswered") for s in seen):
        read, why = "api", "GitHub's attestation API did not answer for %d row(s)" % sum(1 for s in seen if s.get("unanswered"))
    else:
        read, why = "ok", ""
    if read != "ok":
        st = next_state(prev, read, bsha, day, why, problems)
        json.dump(st, open(os.path.join(d, STATE), "w", encoding="utf-8", newline="\n"), indent=1, sort_keys=True)
        print("receipts: %s; BOARD.md keeps its section as it was" % why)
        return 0
    for s in seen:
        if s.get("named") and not (isinstance(s.get("run_id"), int) and isinstance(s.get("run_attempt"), int)
                                   and isinstance(s.get("repo"), str) and REPO.fullmatch(s["repo"])):
            s["named"] = False
    dropped = [x for x in data.get("dropped") or [] if isinstance(x, dict)]
    rb = _load("run_board")
    md = open(a.board_md, encoding="utf-8").read()
    with open(a.board_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(put_section(md, render(seen, lambda t, n: rb.plain(t, n), dropped=dropped, problems=problems)))
    json.dump(next_state(prev, "ok", bsha, day, "", problems), open(os.path.join(d, STATE), "w", encoding="utf-8", newline="\n"), indent=1, sort_keys=True)
    print("receipts: %d rows, %s%s" % (len(seen), json.dumps(counts(one_per_run(seen)[0]), sort_keys=True),
                                       ("; rows not read: " + "; ".join(problems)) if problems else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
