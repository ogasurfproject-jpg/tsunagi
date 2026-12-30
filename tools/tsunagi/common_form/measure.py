#!/usr/bin/env python3
"""Ask one version of one official A2A SDK about every card of make_cards.py, and compare its answers with prediction.json.

    measure.py --version NAME --cards DIR --out FILE       NAME is one of VERSIONS below

The SDK is fetched at its commit, set up and called exactly as the board does it every night: the row for that SDK in
implementations.json, its adapter and its setup, with DIR in place of the board's own group. The adapters decide nothing;
they print what the SDK's own verifier said. Its code runs only where this runs, a job of GitHub Actions with a read-only
token and no secrets. Run fetch_hs.py first: the adapters read the test key from the corpus it brings.

Exit 0: every card was answered, and every answer is the expected one. Exit 1: an answer differs, or a card has none.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
VERSIONS = {
    "python": ("a2aproject-a2a-python", "b0a9bde5d50840d72147b729830fc09628fb84a7"),
    "js": ("a2aproject-a2a-js", "e324a1c57ebedc0eda1d66871883cb9959ed1dc4"),
    "go": ("a2aproject-a2a-go", "1f826801fc882c45a65dc83cc4f0e1253dfb8206"),
    "dotnet": ("a2aproject-a2a-dotnet", "de125120119e4a2ef70a6df0f58d5f87d00e2968"),
    "python_pr_1615": ("a2aproject-a2a-python", "b2fb008211be594f6d47c0961954b87b866b8332"),
}
GROUP = "s3-unknown-fields"   # the board's run for this group reads a card as each SDK's client does


def plan(version, cards):
    """The board's row for this SDK: (repository, commit, setup, command, environment), the command on our cards."""
    iid, commit = VERSIONS[version]
    with open(os.path.join(os.path.dirname(HERE), "implementations.json"), encoding="utf-8") as f:
        row = next(r for r in json.load(f)["implementations"] if r["id"] == iid)
    run = next(r for r in row["runs"] if r["corpus"].endswith("/" + GROUP))
    ours = [cards if x.endswith("/a2a-card-sign-v01/" + GROUP) else x for x in run["cmd"]]
    if sum(a != b for a, b in zip(ours, run["cmd"])) != 1 or run["cwd"] != "@impl":
        raise SystemExit("the board's row for %s no longer names its cards the way this program reads" % iid)
    return row["repo"], commit, run["setup"], ours, run.get("env") or {}


def compare(version, report, prediction):
    """({card: y, n or ?}, [lines about answers that are not the expected one])"""
    column = prediction["columns"].index(version)
    said = {}
    for r in report.get("results") or []:
        said[r["id"]] = "?" if r["id"] in said or r.get("error") or not isinstance(r.get("admitted"), bool) else "ny"[r["admitted"]]
    why = {r["id"]: str(r.get("error") or r.get("refusal") or "") for r in report.get("results") or []}
    answers = {n: said.get(n, "?") for n in prediction["answers"]}
    off = ["%s: expected %s, answered %s %s" % (n, prediction["answers"][n][column], a, why.get(n, "no answer")[:200])
           for n, a in answers.items() if a != prediction["answers"][n][column]]
    return answers, off + ["%s: not one of the cards" % n for n in said if n not in answers]


def prepare(version, cards, root=None):
    """Fetch the SDK at its commit and set it up as the board does, in root/sdk (in a new temporary folder when root is
    None). (the folder, None) when it is set up, (None, why) when not. This is the part that uses the network; no card
    is read here, and cards is only the folder the command will later name."""
    import run_board as rb
    repo, commit, setup, cmd, env = plan(version, cards)
    for attempt in (1, 2):   # the network, once more, from a clean checkout
        base = root or tempfile.mkdtemp(prefix="common-form-")
        impl = os.path.join(base, "sdk")
        fill = lambda x: rb.expand(x, impl, os.path.dirname(HERE), {})
        env_ = {k: fill(v) for k, v in env.items()}
        ok, why = rb.clone(repo, impl, commit)
        code = 1
        if ok:
            code, out, err, _ = rb.sh([fill(x) for x in setup], cwd=impl, env=env_)
            why = (out + err)[-3000:]
        if ok and code == 0:
            return impl, None
        print("attempt %d: the SDK could not be set up: %s" % (attempt, why))
        shutil.rmtree(impl if root else base, ignore_errors=True)
        if attempt == 1:
            time.sleep(45)
    return None, why


def run(version, cards, impl, show=3000):
    """(the SDK's report on every card in the folder, the exit code of its command, where it was run) for the SDK that
    prepare set up in impl; the report is None when there is none. Nothing here needs the network."""
    import run_board as rb
    repo, commit, setup, cmd, env = plan(version, cards)
    fill = lambda x: rb.expand(x, impl, os.path.dirname(HERE), {})
    env_ = {k: fill(v) for k, v in env.items()}
    code, out, err, _ = rb.sh([fill(x) for x in cmd], cwd=impl, env=env_)
    where = {"version": version, "repo": repo, "commit": rb.head(impl), "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        return json.loads(out[out.index("{"):]), code, where
    except ValueError:
        print("no report (exit %s): %s" % (code, (out + err)[-show:] if show else "%d bytes of output" % len(out + err)))
        return None, code or 1, where


def ask(version, cards, show=3000):
    """(the SDK's report on every card in the folder, the exit code of its command, where it was run); the report is None
    when there is none. show: how much of the SDK's own output is printed when that happens. prepare, then run."""
    impl, _ = prepare(version, cards)
    if impl is None:
        return None, 1, None
    return run(version, cards, impl, show)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--version", required=True, choices=sorted(VERSIONS))
    ap.add_argument("--cards", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    with open(os.path.join(HERE, "prediction.json"), "rb") as f:
        raw = f.read()
    prediction = json.loads(raw)
    report, code, where = ask(a.version, os.path.abspath(a.cards))
    if report is None:
        return 1
    answers, off = compare(a.version, report, prediction)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({**where,
                   "prediction_sha256": hashlib.sha256(raw).hexdigest(), "cards_sha256": prediction["cards_sha256"], "answers": answers,
                   "not_as_expected": off}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    guard = prediction["columns"].index("guard")
    rows = {}
    for n, x in answers.items():
        rows.setdefault(n.split("-")[1], []).append((x, prediction["answers"][n][guard]))
    print("### %s at %s\n\n| cards | admitted | refused | no answer | the guard passes |\n|---|---|---|---|---|" % (a.version, where["commit"][:12]))
    for g, v in rows.items():
        print("| %s (%d) | %d | %d | %d | %d |" % (g, len(v), *(sum(x == k for x, _ in v) for k in "yn?"), sum(p == "y" for _, p in v)))
    print("\n%d of %d answers as expected" % (len(answers) - len([o for o in off if "not one of" not in o]), len(answers)))
    for line in off[:40]:
        print("- " + line)
    return 1 if off or code else 0


if __name__ == "__main__":
    sys.exit(main())
