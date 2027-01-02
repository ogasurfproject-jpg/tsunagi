#!/usr/bin/env python3
"""Signed Agent Cards as the official A2A servers serve them, and whether the official A2A clients accept them.

    served.py plan --event EVENT                     the versions to measure, as JSON for the workflow
    served.py serve --issuer NAME --commit SHA --out DIR
    served.py receive --receiver NAME --commit SHA --served DIR --out FILE
    served.py table --served DIR --answers DIR --out FILE [--previous FILE]

serve fetches one SDK at one commit, builds it as its own CI does, and for each card of model.KINDS starts that SDK's
own server on 127.0.0.1 (serve_python.py, serve_js.mjs, serve_go, serve_dotnet), signs the card with that SDK's own
signer and the published test key, and GETs /.well-known/agent-card.json twice: without A2A-Version (bare) and with
A2A-Version: 1.0 (v1). The bytes that come back are kept exactly as they came. receive hands every kept card, as
{"id": ..., "served_card": <the bytes>}, to the board's own adapter for one SDK (the row in implementations.json, as
common_form/measure.py runs it). table puts the answers side by side with common_form.py --guard and with
prediction.json, which was committed before any SDK was asked.

The SDKs' code runs only in serve and receive, in jobs of GitHub Actions with a read-only token and no secrets. table
runs none of it. An SDK that could not be set up, a card that was not served and a card that got no answer are results:
they are kept, the table shows them as "?" with the reason, and the job prints a warning. Exit 1 from table: not one
cell has an answer. A cell that differs from the prediction is shown as it is.
"""
import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.dirname(HERE)
sys.path.insert(0, BOARD)
sys.path.insert(0, HERE)
import model    # noqa: E402

REPOS = {s: "a2aproject-a2a-" + s for s in ("python", "js", "go", "dotnet")}
GROUP = "s3-unknown-fields"   # the board's run for this group reads a card as each SDK's client does
PATH = "/.well-known/agent-card.json"
DOTNET_ENV = {"DOTNET_NOLOGO": "1", "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1"}
GO_BUILD = ("import os, shutil, subprocess, sys\nos.makedirs('tsunagi_served_go', exist_ok=True)\nos.makedirs('.tsunagi', "
            "exist_ok=True)\nshutil.copyfile(sys.argv[1], os.path.join('tsunagi_served_go', 'main.go'))\nsys.exit(subprocess."
            "run(['go', 'build', '-o', os.path.join('.tsunagi', 'served_go'), './tsunagi_served_go']).returncode)\n")


def issuer_plan(sdk):
    """(setup commands, the command that serves one card, its environment); KIND PORT KEY CARDS are appended."""
    if sdk == "python":
        return [["uv", "sync", "-q", "--all-extras"]], ["uv", "run", "-q", "python", "-I", "@board/served_card/serve_python.py"], {}
    if sdk == "js":
        build = ("import subprocess, sys\nfor c in (['npm', 'ci', '--no-audit', '--no-fund'], ['npm', 'run', 'build']):\n"
                 "    r = subprocess.run(c)\n    if r.returncode:\n        sys.exit(r.returncode)\n")
        return [["python3", "-I", "-B", "-c", build]], ["node", "@board/served_card/serve_js.mjs", "@impl"], {}
    if sdk == "go":
        return [["python3", "-I", "-B", "-c", GO_BUILD, "@board/served_card/serve_go/main.go"]], ["@impl/.tsunagi/served_go"], {}
    if sdk == "dotnet":
        return ([["dotnet", "build", "@board/served_card/serve_dotnet/ServedDotnet.csproj", "-c", "Release", "-o",
                  "@impl/.tsunagi/served_dotnet/out", "-p:ImplDir=@impl", "-p:TreatWarningsAsErrors=false", "-nologo", "-v", "q"]],
                ["dotnet", "@impl/.tsunagi/served_dotnet/out/ServedDotnet.dll"], DOTNET_ENV)
    raise ValueError(sdk)


def receiver_plan(sdk, cases):
    """The board's row for this SDK: (repository, setup, command, environment), the command on our cases."""
    with open(os.path.join(BOARD, "implementations.json"), encoding="utf-8") as f:
        row = next(r for r in json.load(f)["implementations"] if r["id"] == REPOS[sdk])
    run = next(r for r in row["runs"] if r["corpus"].endswith("/" + GROUP))
    ours = [cases if x.endswith("/a2a-card-sign-v01/" + GROUP) else x for x in run["cmd"]]
    if sum(a != b for a, b in zip(ours, run["cmd"])) != 1 or run["cwd"] != "@impl":
        raise SystemExit("the board's row for %s no longer names its cards the way this program reads" % REPOS[sdk])
    return row["repo"], run["setup"], ours, run.get("env") or {}


def repo_url(sdk):
    with open(os.path.join(BOARD, "implementations.json"), encoding="utf-8") as f:
        return next(r for r in json.load(f)["implementations"] if r["id"] == REPOS[sdk])["repo"]


def key_pem(path):
    """The published test key of a2a-card-sign-v01 (common_form/make_cards.py), as PKCS #8 PEM. It protects nothing."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    import make_cards as mc
    key = ec.derive_private_key(int.from_bytes(hashlib.sha256(mc.PHRASE.encode()).digest(), "big") % (mc.ORDER - 1) + 1,
                                ec.SECP256R1())
    with open(path, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def warn(text):
    """One line of the log that GitHub also shows on the run's page."""
    print("::warning title=served card::" + " ".join(text.split())[:400], flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(port, header):
    """(status, content type, the body's bytes as they came, error)"""
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, PATH), headers=dict(header))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(), ""
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read(), "HTTP %d" % e.code
    except (urllib.error.URLError, OSError) as e:
        return None, "", b"", str(getattr(e, "reason", e))[:200]


FETCH = {"bare": (), "v1": (("A2A-Version", "1.0"),)}


def end(p, job=None):
    if os.name == "nt":   # no os.killpg: the job object it was started in, and one not seen to end is said to be so
        import run_board as rb
        ended, said = rb._end_tree_windows(p, job)
        if not ended:
            print("the server (pid %d) was not seen to end with all it started: %s" % (p.pid, said), flush=True)
        return ended
    try:
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(timeout=15)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()


def serve_cards(issuer_name, kinds, cmd, impl, env_, key, cards, out, manifest):
    """Each card: start the server, GET it both ways once it answers, end it; keep the bytes. Returns how many are bad."""
    log = os.path.join(out, "server-%s.log" % issuer_name)
    bad = 0
    for kind in kinds:
        port = free_port()
        argv = list(cmd) + [kind, str(port), key, cards]
        with open(log, "ab") as lf:
            lf.write(("== %s %s\n" % (kind, " ".join(argv[-4:]))).encode())
            lf.flush()
            why = ""
            if os.name == "nt":
                import run_board as rb
                try:
                    p, job = rb._start_windows(argv, cwd=impl, env=env_, stdout=lf, stderr=lf)
                except rb.NotHeld as x:    # this card's failure, not the others'
                    p, job, why = None, None, "the server was not started: %s" % x
            else:
                p, job = subprocess.Popen(argv, cwd=impl, env=env_, stdout=lf, stderr=lf, start_new_session=True), None
        got, t0 = {}, time.time()
        try:
            while p and time.time() - t0 < 180 and p.poll() is None:
                status, _, _, err = get(port, ())
                if status is not None:
                    break
                time.sleep(0.5)
            for h, header in FETCH.items():
                got[h] = (None, "", b"", why) if p is None else get(port, header) if p.poll() is None else (
                    None, "", b"", "the server ended (exit %s)" % p.returncode)
        finally:
            if p:
                end(p, job)
        manifest["cards"][kind] = {}
        for h, (status, ctype, body, err) in got.items():
            cid = "%s.%s.%s" % (issuer_name, kind, h)
            entry = {"status": status, "content_type": ctype, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
            with open(os.path.join(out, "raw", cid + ".bin"), "wb") as f:
                f.write(body)
            try:
                ok_json = status == 200 and isinstance(json.loads(body.decode("utf-8")), dict)
            except (UnicodeDecodeError, ValueError):
                ok_json = False
            if ok_json:
                with open(os.path.join(out, "cases", cid + ".json"), "wb") as f:
                    f.write(b'{"id":"' + cid.encode() + b'","served_card":' + body + b"}")
            else:
                entry["error"] = err or "not one JSON object"
                bad += 1
            manifest["cards"][kind][h] = entry
        print("%s %s: %s" % (issuer_name, kind, ", ".join("%s %s %d bytes%s" % (h, e["status"], e["bytes"], " (%s)" % e["error"]
                                                                                if "error" in e else "")
                                                         for h, e in manifest["cards"][kind].items())))
    return bad


def serve(issuer_name, commit, out):
    import run_board as rb
    sdk = model.ISSUERS[issuer_name][0] if issuer_name in model.ISSUERS else issuer_name.split("_")[0]
    kinds = model.KINDS[sdk]
    os.makedirs(os.path.join(out, "cases"), exist_ok=True)
    os.makedirs(os.path.join(out, "raw"), exist_ok=True)
    work = tempfile.mkdtemp(prefix="served-card-")
    key = os.path.join(work, "key.pem")
    key_pem(key)
    cards = os.path.join(HERE, "cards.json")
    setup, cmd, env = issuer_plan(sdk)
    manifest = {"issuer": issuer_name, "sdk": sdk, "repo": repo_url(sdk), "commit": commit, "cards": {}}
    impl, ok, why = None, False, ""
    for attempt in (1, 2):   # the network, once more, from a clean checkout
        impl = os.path.join(tempfile.mkdtemp(prefix="served-sdk-"), "sdk")
        fill = lambda x: rb.expand(x, impl, BOARD, {})
        ok, why = rb.clone(manifest["repo"], impl, commit)
        if ok:
            for c in setup:
                code, o, e, _ = rb.sh([fill(x) for x in c], cwd=impl, env={k: fill(v) for k, v in env.items()})
                if code != 0:
                    ok, why = False, (o + e)[-3000:]
                    break
        if ok:
            break
        print("attempt %d: %s at %s could not be set up: %s" % (attempt, sdk, commit[:12], why))
        if attempt == 1:
            time.sleep(45)
    manifest["head"] = rb.head(impl) if ok else None
    if not ok:
        manifest["setup_error"] = why
        write_json(os.path.join(out, "manifest-%s.json" % issuer_name), manifest)
        warn("%s at %s could not be set up: %s" % (issuer_name, commit[:12], why[-300:]))
        return 0
    env_ = dict(os.environ, **{k: fill(v) for k, v in env.items()})
    bad = serve_cards(issuer_name, kinds, [fill(x) for x in cmd], impl, env_, key, cards, out, manifest)
    write_json(os.path.join(out, "manifest-%s.json" % issuer_name), manifest)
    if bad:
        warn("%s at %s: %d of %d answers are not one Agent Card" % (issuer_name, commit[:12], bad, len(kinds) * len(FETCH)))
    return 0


def receive(receiver, commit, served, out):
    import run_board as rb
    cases = tempfile.mkdtemp(prefix="served-cases-")
    for d, _, files in os.walk(served):
        for n in files:
            if n.endswith(".json") and os.path.basename(d) == "cases":
                shutil.copyfile(os.path.join(d, n), os.path.join(cases, n))
    repo, setup, cmd, env = receiver_plan(receiver, cases)
    code, why = 1, ""
    for attempt in (1, 2):
        impl = os.path.join(tempfile.mkdtemp(prefix="served-recv-"), "sdk")
        fill = lambda x: rb.expand(x, impl, BOARD, {})
        env_ = {k: fill(v) for k, v in env.items()}
        ok, why = rb.clone(repo, impl, commit)
        if ok:
            code, o, e, _ = rb.sh([fill(x) for x in setup], cwd=impl, env=env_)
            why = (o + e)[-3000:]
        if ok and code == 0:
            break
        print("attempt %d: %s at %s could not be set up: %s" % (attempt, receiver, commit[:12], why))
        if attempt == 1:
            time.sleep(45)
    else:
        write_json(out, {"receiver": receiver, "commit": commit, "setup_error": why, "results": {}})
        warn("the client of %s at %s could not be set up: %s" % (receiver, commit[:12], why[-300:]))
        return 0
    code, o, e, _ = rb.sh([fill(x) for x in cmd], cwd=impl, env=env_)
    try:
        report = json.loads(o[o.index("{"):])
    except ValueError:
        write_json(out, {"receiver": receiver, "commit": commit, "head": rb.head(impl), "report_error": (o + e)[-3000:], "results": {}})
        print("no report (exit %s): %s" % (code, (o + e)[-3000:]))
        warn("the client of %s at %s gave no report (exit %s)" % (receiver, commit[:12], code))
        return 0
    results = {}
    for r in report.get("results") or []:
        admitted = r.get("admitted") if isinstance(r.get("admitted"), bool) and not r.get("error") else None
        results[r["id"]] = {"admitted": admitted, "why": str(r.get("error") or r.get("refusal") or "")[:300]}
    write_json(out, {"receiver": receiver, "commit": commit, "head": rb.head(impl), "results": results})
    n = sum(v["admitted"] is not None for v in results.values())
    print("%s at %s: %d of %d cards answered, %d admitted" % (receiver, commit[:12], n, len(results),
                                                              sum(v["admitted"] is True for v in results.values())))
    if not results or n != len(results):
        warn("the client of %s at %s answered %d of %d cards" % (receiver, commit[:12], n, len(results)))
    return 0


def write_json(path, value):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def guard(raw):
    import common_form as cf
    try:
        bad = cf.findings(raw, guard=True)
    except cf.Unreadable as e:
        return "n", ["unreadable: %s" % e]
    return "ny"[not bad], ["%s %s" % (p or "/", w) for p, w in bad[:6]]


def table(served, answers, out, previous=None):
    """The table, as JSON (out) and as Markdown (printed)."""
    prediction = read_json(os.path.join(HERE, "prediction.json"))
    manifests = {}
    for d, _, files in os.walk(served):
        for n in files:
            if n.startswith("manifest-") and n.endswith(".json"):
                m = read_json(os.path.join(d, n))
                manifests[m["issuer"]] = (m, d)
    said = {}
    for d, _, files in os.walk(answers):
        for n in files:
            if n.endswith(".json"):
                a = read_json(os.path.join(d, n))
                if "receiver" in a:
                    said[a["receiver"]] = a
    receivers = [r for r in model.RECEIVERS if r in said] + sorted(r for r in said if r not in model.RECEIVERS)
    rows, answered = [], 0
    order = [i for i in model.ISSUERS if i in manifests] + sorted(i for i in manifests if i not in model.ISSUERS)
    for issuer in order:
        m, d = manifests[issuer]
        predicted = prediction["answers"].get(issuer) if prediction["issuers"].get(issuer, {}).get("commit") == m["commit"] else None
        for kind in model.KINDS[m["sdk"]]:
            row = {"issuer": issuer, "kind": kind, "guard": {}, "cells": {}}
            for h in ("bare", "v1"):
                path = os.path.join(d, "raw", "%s.%s.%s.bin" % (issuer, kind, h))
                if os.path.exists(path) and (m["cards"].get(kind, {}).get(h, {}).get("status") == 200):
                    with open(path, "rb") as f:
                        row["guard"][h] = guard(f.read())
                else:
                    row["guard"][h] = ("?", [m.get("setup_error", "")[:120] or m["cards"].get(kind, {}).get(h, {}).get("error", "not served")])
            for r in receivers:
                h = model.FETCHES.get(r, "bare")
                got = said[r]["results"].get("%s.%s.%s" % (issuer, kind, h))
                other = said[r]["results"].get("%s.%s.%s" % (issuer, kind, "v1" if h == "bare" else "bare"))
                answer = "?" if not got or got["admitted"] is None else "ny"[got["admitted"]]
                answered += answer != "?"
                expect = None
                if predicted and kind in predicted and said[r]["commit"] == model.RECEIVERS.get(r):
                    expect = predicted[kind].get(r)
                row["cells"][r] = {"answer": answer, "fetched": h, "why": (got or {}).get("why", "no answer"),
                                   "expected": expect, "other_fetch": None if not other or other["admitted"] is None else "ny"[other["admitted"]]}
            rows.append(row)
    for issuer in order:   # a receiver that admits the card changed after signing does not count on that issuer's rows
        for r in receivers:
            if any(x["issuer"] == issuer and x["kind"] == "broken" and x["cells"][r]["answer"] == "y" for x in rows):
                for x in rows:
                    if x["issuer"] == issuer:
                        x["cells"][r]["not_counted"] = True
    doc = {"what": "Signed Agent Cards served by official A2A servers, and what official A2A clients answered (served.py).",
           "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "prediction_sha256": hashlib.sha256(open(os.path.join(HERE, "prediction.json"), "rb").read()).hexdigest(),
           "issuers": {i: {k: manifests[i][0].get(k) for k in ("sdk", "commit", "head", "setup_error")} for i in order},
           "receivers": {r: {k: said[r].get(k) for k in ("commit", "head", "setup_error", "report_error")} for r in receivers},
           "rows": rows}
    doc["changed_since"] = since(previous, doc) if previous else None
    write_json(out, doc)
    print(markdown(doc))
    return 0 if answered else 1


def key_of(row, r):
    return "%s.%s/%s" % (row["issuer"], row["kind"], r)


def since(previous, doc):
    """One line: the cells whose answer differs from the previous night's (same issuer name, same card, same client)."""
    try:
        old = read_json(previous)
    except (OSError, ValueError):
        return "no previous night to compare with"
    before = {key_of(x, r): c["answer"] for x in old.get("rows", []) for r, c in x["cells"].items()}
    now = {key_of(x, r): c["answer"] for x in doc["rows"] for r, c in x["cells"].items()}
    moved = ["%s %s->%s" % (k, before[k], now[k]) for k in now if k in before and before[k] != now[k]]
    heads = ["%s %s->%s" % (i, (old.get("issuers", {}).get(i, {}).get("head") or "?")[:8], (v.get("head") or "?")[:8])
             for i, v in doc["issuers"].items() if (old.get("issuers", {}).get(i, {}).get("head") or "") != (v.get("head") or "")]
    when = old.get("measured_at", "?")[:10]
    return ("since %s: %s%s" % (when, ("%d cells changed: %s" % (len(moved), "; ".join(moved))) if moved else "no cell changed",
                                 (" (commits moved: %s)" % ", ".join(heads)) if heads else ""))


def markdown(doc):
    receivers = [r for r in model.RECEIVERS if r in doc["receivers"]] + sorted(r for r in doc["receivers"] if r not in model.RECEIVERS)
    lines = ["### Signed Agent Cards from official A2A servers, read by official A2A clients", ""]
    if doc.get("changed_since"):
        lines += ["**%s**" % doc["changed_since"], ""]
    lines += ["| server | card | guard | " + " | ".join(receivers) + " |", "|---|---|---|" + "---|" * len(receivers)]
    counts = {"as predicted": 0, "differs": 0, "no answer": 0, "not counted": 0, "unpredicted": 0}
    for x in doc["rows"]:
        g = x["guard"]
        gs = g["bare"][0] if g["bare"][0] == g["v1"][0] else "%s (v1 %s)" % (g["bare"][0], g["v1"][0])
        cells = []
        for r in receivers:
            c = x["cells"][r]
            mark = c["answer"]
            if c.get("not_counted"):
                counts["not counted"] += 1
                mark += " (not counted)"
            elif c["answer"] == "?":
                counts["no answer"] += 1
            elif c["expected"] is None:
                counts["unpredicted"] += 1
            elif c["expected"] == c["answer"]:
                counts["as predicted"] += 1
            else:
                counts["differs"] += 1
                mark = "**%s, predicted %s**" % (c["answer"], c["expected"])
            cells.append(mark)
        lines.append("| %s | %s | %s | %s |" % (x["issuer"], x["kind"], gs, " | ".join(cells)))
    lines += ["", "y admits, n refuses, ? no answer. js fetches with A2A-Version: 1.0, as its own client does; the others "
                  "without it. guard: common_form.py --guard on the card as served.", "",
              ", ".join("%s %d" % (k, v) for k, v in counts.items())]
    failed = [("the server of %s" % i, v.get("commit"), v.get("setup_error")) for i, v in doc["issuers"].items()]
    failed += [("the client of %s" % r, v.get("commit"), v.get("setup_error") or v.get("report_error"))
               for r, v in doc["receivers"].items()]
    lines += ["- %s at %s gave no answer: `%s`" % (who, (c or "?")[:12], " ".join(why.replace("`", "'").split())[-300:])
              for who, c, why in failed if why]
    pairs = [(i, i.split("_pr_")[0]) for i in dict.fromkeys(x["issuer"] for x in doc["rows"]) if "_pr_" in i]
    for fixed, base in pairs:
        if base not in doc["issuers"]:
            continue
        a = {(x["kind"], r): x["cells"][r]["answer"] for x in doc["rows"] if x["issuer"] == base for r in receivers}
        b = {(x["kind"], r): x["cells"][r]["answer"] for x in doc["rows"] if x["issuer"] == fixed for r in receivers}
        green = ["%s/%s" % k for k in b if k[0] != "broken" and a.get(k) == "n" and b[k] == "y"]
        red = ["%s/%s" % k for k in b if k[0] != "broken" and a.get(k) == "y" and b[k] == "n"]
        silent = sum(k[0] != "broken" and "?" in (a.get(k), b[k]) for k in b)
        lines.append("- %s against %s: admitted now %s; refused now %s%s" % (
            fixed, base, ", ".join(green) or "none", ", ".join(red) or "none",
            "; not compared, one side has no answer: %d" % silent if silent else ""))
    return "\n".join(lines)


def head_of(repo, tries=3, pause=30):
    """The commit at the head of a repository's default branch; the network gets a few tries."""
    for n in range(1, tries + 1):
        try:
            p = subprocess.run(["git", "ls-remote", repo, "HEAD"], capture_output=True, text=True, timeout=120,
                               env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), encoding="utf-8")
            words, why = p.stdout.split(), p.stderr
        except subprocess.TimeoutExpired:
            words, why = [], "no answer in 120 seconds"
        if words and len(words[0]) == 40:
            return words[0]
        print("attempt %d: the head of %s could not be read: %s" % (n, repo, why[-300:]), file=sys.stderr)
        if n < tries:
            time.sleep(pause)
    raise SystemExit("the head of %s could not be read" % repo)


def plan(event):
    """{"issuers": [{name, commit}], "receivers": [{name, commit}]}: the pinned commits and the open changes, or on a
    night (event schedule) the head of each SDK's default branch."""
    if event != "schedule":
        return {"issuers": [{"name": k, "commit": v[1]} for k, v in model.ISSUERS.items()],
                "receivers": [{"name": k, "commit": v} for k, v in model.RECEIVERS.items()]}
    heads = {}
    for sdk in model.RECEIVERS:
        heads[sdk] = head_of(repo_url(sdk))
    return {"issuers": [{"name": s + "_main", "commit": c} for s, c in heads.items()],
            "receivers": [{"name": s, "commit": c} for s, c in heads.items()]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--event", required=True)
    p = sub.add_parser("serve")
    p.add_argument("--issuer", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("receive")
    p.add_argument("--receiver", required=True, choices=sorted(model.RECEIVERS))
    p.add_argument("--commit", required=True)
    p.add_argument("--served", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("table")
    p.add_argument("--served", required=True)
    p.add_argument("--answers", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--previous")
    a = ap.parse_args(argv)
    if a.what == "plan":
        print(json.dumps(plan(a.event), separators=(",", ":")))
        return 0
    if a.what == "serve":
        return serve(a.issuer, a.commit, a.out)
    if a.what == "receive":
        return receive(a.receiver, a.commit, a.served, a.out)
    return table(a.served, a.answers, a.out, a.previous)


if __name__ == "__main__":
    sys.exit(main())
