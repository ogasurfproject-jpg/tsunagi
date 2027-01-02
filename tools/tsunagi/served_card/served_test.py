#!/usr/bin/env python3
"""Offline checks of served.py and model.py, with stand-ins for the SDKs: no SDK is fetched or run, and nothing leaves
127.0.0.1.

    python3 -I tools/tsunagi/served_card/served_test.py

A stand-in server serves, for each card, the bytes model.py expects that SDK's server to write (with and without
A2A-Version), and stand-in clients answer as model.py expects each SDK's client to. Then the whole path (serve_cards,
the cases the adapters read, table) must give back every prediction, the card changed after signing must be refused,
and the night's line must name what moved.
"""
import copy
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model    # noqa: E402
import served   # noqa: E402

ok = []


def t(name, cond):
    ok.append(bool(cond))
    print(("  ok   " if cond else "  NG   ") + name)


FAKE = r'''
import http.server, json, os, sys
sys.path.insert(0, %r)
import model
kind, port = sys.argv[1], int(sys.argv[2])
if os.environ.get("FAKE_EXIT"):
    sys.exit(3)
m = model.serve(os.environ["FAKE_ISSUER"], kind)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        h = "v1" if self.headers.get("A2A-Version") == "1.0" else "bare"
        body = model.text(*m[h]).encode()
        if self.path != "/.well-known/agent-card.json":
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):
        pass

http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
''' % HERE


def stand_in_answers(cases, receiver, admit_broken=False):
    """What model.py expects the receiver to answer, from the bytes of each case, as an adapter would report it."""
    results = {}
    for n in sorted(os.listdir(cases)):
        with open(os.path.join(cases, n), encoding="utf-8") as f:
            v = json.load(f)
        issuer, kind, _ = v["id"].split(".")
        card = dict(v["served_card"])
        sigs = card.pop("signatures", None)
        signed = model.canonical(model.serve(issuer, kind)["signed"])
        yes = bool(sigs) and model.canonical(model.CLIENTS[receiver](card)) == signed
        if admit_broken and kind == "broken":
            yes = True
        results[v["id"]] = {"admitted": yes, "why": "" if yes else "stand-in refusal"}
    return {"receiver": receiver, "commit": model.RECEIVERS[receiver], "head": model.RECEIVERS[receiver], "results": results}


def run_all(root, issuers):
    fake = os.path.join(root, "fake_server.py")
    with open(fake, "w", encoding="utf-8", newline="\n") as f:
        f.write(FAKE)
    total_bad = 0
    for issuer in issuers:
        out = os.path.join(root, "served", issuer)
        os.makedirs(os.path.join(out, "cases"))
        os.makedirs(os.path.join(out, "raw"))
        manifest = {"issuer": issuer, "sdk": model.ISSUERS[issuer][0], "repo": "stand-in", "commit": model.ISSUERS[issuer][1],
                    "head": model.ISSUERS[issuer][1], "cards": {}}
        env = dict(os.environ, FAKE_ISSUER=issuer)
        total_bad += served.serve_cards(issuer, model.KINDS[manifest["sdk"]], [sys.executable, "-I", "-B", fake], root, env,
                                        "key.pem", "cards.json", out, manifest)
        served.write_json(os.path.join(out, "manifest-%s.json" % issuer), manifest)
    return total_bad


def all_cases(root):
    cases = os.path.join(root, "cases")
    os.makedirs(cases, exist_ok=True)
    for d, _, files in os.walk(os.path.join(root, "served")):
        if os.path.basename(d) == "cases":
            for n in files:
                with open(os.path.join(d, n), "rb") as a, open(os.path.join(cases, n), "wb") as b:
                    b.write(a.read())
    return cases


def whole(root, fake):
    """serve() and receive() themselves: a real clone at a commit, the setup, the server, the adapter's report, the exit code."""
    try:
        import run_board   # noqa: F401
        import cryptography   # noqa: F401
    except (ImportError, OSError) as e:
        print("  (not here: %s. The workflow has it.)" % e)
        return
    repo = os.path.join(root, "sdk")
    git = ["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", repo], check=True)
    with open(os.path.join(repo, "adapter.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("import json, os, sys\nprint(json.dumps({'results': [{'id': json.load(open(os.path.join(sys.argv[1], n)))['id'], "
                "'admitted': True} for n in sorted(os.listdir(sys.argv[1]))]}))\n")
    subprocess.run(git + ["add", "adapter.py"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "x"], check=True)
    commit = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    url, warned = ("file:///" + repo.replace("\\", "/") if os.name == "nt" else "file://" + repo), []
    kept = (served.repo_url, served.issuer_plan, served.receiver_plan, served.time.sleep, served.warn)
    setup = [[sys.executable, "-I", "-c", "import os; assert os.path.exists('adapter.py')"]]
    try:
        served.repo_url = lambda sdk: url
        served.issuer_plan = lambda sdk: (setup, [sys.executable, "-I", "-B", fake], {"FAKE_ISSUER": "go"})
        served.receiver_plan = lambda sdk, cases: (url, setup[0], [sys.executable, "-I", "-B", "@impl/adapter.py", cases], {})
        served.time.sleep = lambda s: kept[3](min(s, 0.5))
        served.warn = warned.append   # these are not the run's own warnings
        t("the head of a repository is read", served.head_of(url) == commit)
        out = os.path.join(root, "whole")
        code = served.serve("go", commit, out)
        m = json.load(open(os.path.join(out, "manifest-go.json"), encoding="utf-8"))
        t("serve: exit 0, at that commit, every card kept", code == 0 and m["head"] == commit and
          len(os.listdir(os.path.join(out, "cases"))) == 2 * len(model.KINDS["go"]) and not warned)
        ans = os.path.join(root, "whole-answers", "go.json")
        code = served.receive("go", commit, out, ans)
        a = json.load(open(ans, encoding="utf-8"))
        t("receive: exit 0, at that commit, every card answered", code == 0 and a["head"] == commit and
          len(a["results"]) == 2 * len(model.KINDS["go"]) and all(r["admitted"] is True for r in a["results"].values()))
        none = os.path.join(root, "whole-none")
        code = served.serve("go", "0" * 40, none)
        t("serve: a commit that cannot be fetched is kept with the reason, and is not a red job", code == 0 and
          "could not be fetched" in json.load(open(os.path.join(none, "manifest-go.json"), encoding="utf-8"))["setup_error"])
        code = served.receive("go", "0" * 40, out, ans)
        t("receive: the same", code == 0 and "could not be fetched" in json.load(open(ans, encoding="utf-8"))["setup_error"])
        served.receiver_plan = lambda sdk, cases: (url, setup[0], [sys.executable, "-I", "-c", "raise SystemExit('no')"], {})
        t("receive: an adapter without a report is kept with what it said", served.receive("go", commit, out, ans) == 0
          and json.load(open(ans, encoding="utf-8"))["report_error"].strip() == "no")
        t("each of the three was said in a warning", len(warned) == 3)
    finally:
        served.repo_url, served.issuer_plan, served.receiver_plan, served.time.sleep, served.warn = kept


def main():
    print("model.py")
    t("prediction.json is what model.py gives", subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "model.py"), "--check"],
                                                                capture_output=True).returncode == 0)
    p = json.load(open(os.path.join(HERE, "prediction.json"), encoding="utf-8"))
    t("the prediction covers every issuer, card and receiver",
      all(set(p["answers"][i]) == set(model.KINDS[s]) and all(set(r) == {"guard"} | set(model.RECEIVERS) for r in p["answers"][i].values())
          for i, (s, _, _) in model.ISSUERS.items()))
    t("every receiver is expected to refuse every card changed after signing",
      all(p["answers"][i]["broken"][r] == "n" for i in model.ISSUERS for r in model.RECEIVERS))
    t("only a2a-js fetches with A2A-Version: 1.0", model.FETCHES == {"python": "bare", "js": "v1", "go": "bare", "dotnet": "bare"})

    print("the programs that serve")
    sources = {"python": "serve_python.py", "js": "serve_js.mjs", "go": "serve_go/main.go", "dotnet": "serve_dotnet/Program.cs"}
    plain = model.cards()["plain"]
    for sdk, name in sources.items():
        text = open(os.path.join(HERE, name), encoding="utf-8").read()
        listed = re.search(r"KIND is ([a-z_, ]+?) or ([a-z_]+)", text)
        kinds = set(listed.group(1).split(", ")) | {listed.group(2)} if listed else set()
        t("%s: accepts exactly the cards of model.KINDS" % name, kinds == set(model.KINDS[sdk]))
        t("%s: signs with kid hs-interop-test-v1 and ES256" % name, "hs-interop-test-v1" in text and "ES256" in text)
        words = [plain["name"], plain["description"], plain["version"], plain["supportedInterfaces"][0]["url"],
                 plain["skills"][0]["description"], "text/plain"]
        t("%s: the typed card is written with the plain card's values" % name, all(w in text for w in words))
    for sdk in model.RECEIVERS:
        repo, setup, cmd, env = served.receiver_plan(sdk, "/tmp/cases-here")
        t("receiver %s: the board's row runs its adapter on our cases" % sdk, "/tmp/cases-here" in cmd and setup)
    t("the Python client is the card resolver's reader", "resolver" in served.receiver_plan("python", "/x")[2])
    for sdk in model.RECEIVERS:
        setup, cmd, env = served.issuer_plan(sdk)
        t("issuer %s: a setup and a command" % sdk, setup and cmd)

    print("the whole path, with stand-ins")
    root = tempfile.mkdtemp(prefix="served-test-")
    bad = run_all(root, list(model.ISSUERS))
    t("every card was served both ways, as one JSON object", bad == 0)
    m = json.load(open(os.path.join(root, "served", "go", "manifest-go.json"), encoding="utf-8"))
    raw = open(os.path.join(root, "served", "go", "raw", "go.dual_json.bare.bin"), "rb").read()
    t("the bytes are kept as they came", m["cards"]["dual_json"]["bare"]["sha256"] == served.hashlib.sha256(raw).hexdigest())
    case = open(os.path.join(root, "served", "go", "cases", "go.dual_json.bare.json"), "rb").read()
    t("a case holds the bytes verbatim", case == b'{"id":"go.dual_json.bare","served_card":' + raw + b"}")
    cases = all_cases(root)
    answers = os.path.join(root, "answers")
    os.makedirs(answers)
    for r in model.RECEIVERS:
        served.write_json(os.path.join(answers, r + ".json"), stand_in_answers(cases, r))
    out = os.path.join(root, "table.json")
    code = served.table(os.path.join(root, "served"), answers, out)
    doc = json.load(open(out, encoding="utf-8"))
    cells = [c for x in doc["rows"] for c in x["cells"].values()]
    t("table: exit 0, every cell answered", code == 0 and all(c["answer"] in "yn" for c in cells))
    t("table: every answer is the predicted one", all(c["expected"] == c["answer"] for c in cells))
    t("table: %d cells, all predicted" % len(cells), len(cells) == sum(len(model.KINDS[s]) for s, _, _ in model.ISSUERS.values()) * 4)
    t("table: no cell is set aside", not any(c.get("not_counted") for c in cells))
    t("table: guard as predicted", all(x["guard"][h][0] == p["answers"][x["issuer"]][x["kind"]]["guard"][h]
                                       for x in doc["rows"] for h in ("bare", "v1")))
    t("table: js read the card served with A2A-Version", all(x["cells"]["js"]["fetched"] == "v1" for x in doc["rows"]))
    md = served.markdown(doc)
    t("markdown: one row per card", md.count("\n| ") == len(doc["rows"]) + 1)
    t("markdown: the open changes against their base", "- python_pr_1711 against python: admitted now dual/go, dual/dotnet" in md)

    print("what the table does with the unexpected")
    served.write_json(os.path.join(answers, "go.json"), stand_in_answers(cases, "go", admit_broken=True))
    out2 = os.path.join(root, "table2.json")
    served.table(os.path.join(root, "served"), answers, out2)
    doc2 = json.load(open(out2, encoding="utf-8"))
    flagged = {(x["issuer"], r) for x in doc2["rows"] for r, c in x["cells"].items() if c.get("not_counted")}
    t("a client that admits the changed card does not count on any card of that server",
      flagged == {(i, "go") for i in model.ISSUERS})
    t("and the markdown says so", "(not counted)" in served.markdown(doc2))
    worse = copy.deepcopy(stand_in_answers(cases, "dotnet"))
    first = sorted(worse["results"])[0]
    worse["results"][first]["admitted"] = None
    served.write_json(os.path.join(answers, "dotnet.json"), worse)
    served.write_json(os.path.join(answers, "go.json"), stand_in_answers(cases, "go"))
    t("table: a cell without an answer is shown, and is not a red run",
      served.table(os.path.join(root, "served"), answers, os.path.join(root, "t3.json")) == 0
      and any(c["answer"] == "?" for x in json.load(open(os.path.join(root, "t3.json"), encoding="utf-8"))["rows"] for c in x["cells"].values()))
    nobody = os.path.join(root, "nobody")
    os.makedirs(nobody)
    for r in model.RECEIVERS:
        served.write_json(os.path.join(nobody, r + ".json"), {"receiver": r, "commit": model.RECEIVERS[r], "setup_error": "no `uv`\nhere",
                                                              "results": {}})
    t("table: exit 1 when not one cell has an answer", served.table(os.path.join(root, "served"), nobody, os.path.join(root, "t4.json")) == 1)
    t("table: a client that could not be set up is named with the reason",
      "- the client of go at %s gave no answer: `no 'uv' here`" % model.RECEIVERS["go"][:12]
      in served.markdown(json.load(open(os.path.join(root, "t4.json"), encoding="utf-8"))))
    served.write_json(os.path.join(answers, "dotnet.json"), stand_in_answers(cases, "dotnet"))
    flipped = copy.deepcopy(doc)
    flipped["rows"][0]["cells"]["go"]["answer"] = "n" if doc["rows"][0]["cells"]["go"]["answer"] == "y" else "y"
    flipped["measured_at"] = "2026-12-25T21:30:00Z"
    prev = os.path.join(root, "previous.json")
    served.write_json(prev, flipped)
    line = served.since(prev, doc)
    t("the night's line names the cell that moved", line.startswith("since 2026-12-25: 1 cells changed: python.plain/go "))
    t("the night's line with nothing moved", served.since(out, doc).endswith("no cell changed"))
    t("the night's line without a previous night", served.since(os.path.join(root, "none.json"), doc) == "no previous night to compare with")

    print("a server that does not start")
    out3 = os.path.join(root, "served-fail")
    os.makedirs(os.path.join(out3, "cases"))
    os.makedirs(os.path.join(out3, "raw"))
    man = {"issuer": "python", "sdk": "python", "cards": {}}
    fake = os.path.join(root, "fake_server.py")
    bad = served.serve_cards("python", ("plain",), [sys.executable, "-I", "-B", fake], root, dict(os.environ, FAKE_ISSUER="python", FAKE_EXIT="1"),
                             "k", "c", out3, man)
    t("it is counted bad, both ways, with the reason", bad == 2 and "ended" in man["cards"]["plain"]["bare"]["error"])
    t("and no case is written for it", os.listdir(os.path.join(out3, "cases")) == [])
    import run_board as rb
    man, real, system = {"issuer": "python", "sdk": "python", "cards": {}}, rb._start_windows, os.name

    def not_held(*a, **k):
        raise rb.NotHeld("AssignProcessToJobObject failed (error 5)")
    rb._start_windows, os.name = not_held, "nt"
    try:
        bad = served.serve_cards("python", ("plain", "signed"), ["x"], root, {}, "k", "c", out3, man)
    finally:
        rb._start_windows, os.name = real, system
    t("on Windows, one that no job object takes is not started: counted bad with the reason, and the next card is still tried", bad == 4
      and [man["cards"][k][h]["error"] for k in ("plain", "signed") for h in sorted(served.FETCH)]
      == ["the server was not started: AssignProcessToJobObject failed (error 5)"] * 4)

    print("serve and receive from the first line to the last, with a repository made here in place of an SDK")
    whole(root, fake)

    print("the workflow")
    board = {n for n in ("plan", "serve", "receive", "table") if "import run_board" in inspect.getsource(getattr(served, n))}
    with open(os.path.join(served.BOARD, "..", "..", ".github", "workflows", "tsunagi-served-card.yml"), encoding="utf-8") as f:
        jobs = re.split(r"\n  (?=[a-z]+:\n)", f.read().split("\njobs:", 1)[1])
    calls = [(j.split(":")[0].strip(), w, j.find("tools/tsunagi/fetch_hs.py"), m.start()) for j in jobs
             for m in re.finditer(r"served_card/served\.py ([a-z]+) ", j) for w in [m.group(1)]]
    t("it runs plan, serve, receive and table, each once", sorted(c[1] for c in calls) == ["plan", "receive", "serve", "table"])
    t("every job whose program imports run_board.py fetches what that file needs, before it: %s" % ", ".join(sorted(board)),
      board and all(0 <= at < used for _, w, at, used in calls if w in board))

    print("the key")
    try:
        from cryptography.hazmat.primitives import serialization
        kp = os.path.join(root, "key.pem")
        served.key_pem(kp)
        key = serialization.load_pem_private_key(open(kp, "rb").read(), None)
        import make_cards as mc
        sign = mc.signer()
        t("the PEM key is the published test key of make_cards.py", key.private_numbers().private_value ==
          int.from_bytes(served.hashlib.sha256(mc.PHRASE.encode()).digest(), "big") % (mc.ORDER - 1) + 1 and callable(sign))
        jwks = os.path.join(served.BOARD, "..", "..", "workers", "a2a-card-sign", "interop-matrix", "vectors", "a2a-card-sign-v01",
                            "testkey_jwks.json")
        if os.path.exists(jwks):
            pub = key.public_key().public_numbers()
            k = json.load(open(jwks, encoding="utf-8"))["keys"][0]
            b = lambda s: int.from_bytes(served_b64(s), "big")
            t("and its public half is the key the adapters read", (b(k["x"]), b(k["y"])) == (pub.x, pub.y) and k["kid"] == model.HEADER["kid"])
    except ImportError:
        print("  (cryptography is not installed here: the key is checked in the workflow)")

    print("%d of %d checks passed" % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def served_b64(s):
    import base64
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


if __name__ == "__main__":
    sys.exit(main())
