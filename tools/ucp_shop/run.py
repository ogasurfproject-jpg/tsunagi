"""Runs the public UCP conformance suite against the shop: as it is, and with one rule left out at a time.

    python run.py --suite CONFORMANCE_DIR --out OUT base
    python run.py --suite CONFORMANCE_DIR --out OUT wrong [--part 1/6] [--jobs 2] [--only NAME ...]
    python run.py --out OUT table
    python run.py --out OUT check | check-strict

base  runs the shop in its five settings and writes base.json: every test with its outcome in each setting.
wrong runs one shop per entry of breaks.json and writes wrong_<part>.json: which tests failed that pass against the shop as it is.
A break is let through when no test fails besides those that fail against the shop as it is.
table reads the JSON files of both and prints them as Markdown.
check compares them with RESULT.json: the outcomes per setting, and the wrong shops that were let through. check-strict does
it for a suite with stricter.patch applied, against which only the shops of the first list are run.

Nothing is installed here: CONFORMANCE_DIR is a checkout of Universal-Commerce-Protocol/conformance after `uv sync`.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
SETTINGS = {"plain": ("2026-08-25", []), "slow": ("2026-08-25", ["--slow"]), "escalate": ("2026-08-25", ["--escalate"]), "gated": ("2026-08-25", ["--gated"]), "draft": ("2026-12-30", [])}


def outcomes(text):
    """{test: [outcome, reason]} from the suite's verbose output. Log lines may stand between a test's name and its outcome."""
    out, name = {}, None
    for line in text.split("\n"):
        m = re.match(r"^(test_\w+) \(([\w.]+)\)", line)
        if m:
            name = m.group(2)
            out.setdefault(name, ["no outcome", ""])
        if line.startswith("======"):
            name = None
        if name and out[name][0] == "no outcome":
            m = re.search(r"\.\.\. (skipped|ok|FAIL|ERROR)\b ?(.*)$", line) or re.match(r"^(skipped|ok|FAIL|ERROR)\b ?(.*)$", line)
            if m:
                out[name] = [m.group(1), m.group(2).strip().strip("'\"")]
    for m in re.finditer(r"^(FAIL|ERROR): test_\w+ \(([\w.]+)\)", text, re.M):
        out[m.group(2)] = [m.group(1), out.get(m.group(2), ["", ""])[1]]
    return out


def run(a, slot, setting, wrong, name):
    release, options = SETTINGS[setting]
    port, hook, agent = 8183 + 10 * slot, 8284 + 10 * slot, 8285 + 10 * slot
    given = json.loads((HERE / "fixtures/conformance_input.json").read_text(encoding="utf-8"))
    given["ucp_version"] = release
    if setting == "gated":
        given["identity_linking"] = {"request": {"path": "/catalog/search", "body": {"query": "a"}}}
    mine = a.out / f"input_{slot}.json"
    mine.write_text(json.dumps(given), encoding="utf-8", newline="\n")
    shop = subprocess.Popen([sys.executable, str(HERE / "shop.py"), "--port", str(port), "--version", release, "--cert", a.cert, "--key", a.key, *options, *(["--break", wrong] if wrong else [])], stdout=subprocess.DEVNULL, stderr=open(a.out / f"shop_{name}.log", "w", encoding="utf-8", newline="\n"))
    try:
        time.sleep(1.5)
        r = subprocess.run([str(a.suite / ".venv/bin/ucp-conformance"), f"--server_url=https://localhost:{port}", "--simulation_secret=super-secret-sim-key", f"--conformance_input={mine}", f"--fixture_config={HERE / 'fixtures/test_fixtures.json'}", f"--test_data_dir={HERE / 'fixtures'}", f"--mock_webhook_port={hook}", f"--mock_agent_port={agent}", f"--suite={a.tests}", "-v"], cwd=a.suite, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600, encoding="utf-8")
    finally:
        shop.kill()
        shop.wait()
    (a.out / f"suite_{name}.txt").write_text(r.stdout, encoding="utf-8", newline="\n")
    return outcomes(r.stdout)


def read_wrong(out):
    got = {}
    for f in sorted(out.rglob("wrong_*.json")):
        got.update(json.loads(f.read_text(encoding="utf-8")))
    return got


def summary(base):
    """{setting: {ok, skipped, other}} and the tests that passed in no setting."""
    count = {s: {"ok": 0, "skipped": 0, "other": 0} for s in base}
    for s, o in base.items():
        for x in o.values():
            count[s][x[0] if x[0] in ("ok", "skipped") else "other"] += 1
    return count, sorted(t for t in {t for o in base.values() for t in o} if not any(o.get(t, [""])[0] == "ok" for o in base.values()))


def check(out, strict):
    want, bad = json.loads((HERE / "RESULT.json").read_text(encoding="utf-8")), []
    bases = list(out.rglob("base.json"))
    bad += [] if bases else ["no base.json"]
    for f in bases:
        count, never = summary(json.loads(f.read_text(encoding="utf-8")))
        print(json.dumps(count), never)
        bad += [f"{f}: {k}" for k, x in (("base_with_stricter_patch" if strict else "base", count), ("in_no_setting", never)) if want[k] != x]
    got = read_wrong(out)
    through = sorted(n for n in got if not got[n]["failed"])
    names = want["let_through"] if strict else json.loads((HERE / "breaks.json").read_text(encoding="utf-8"))["breaks"]
    if set(got) != set(names) or through != want["let_through_with_stricter_patch" if strict else "let_through"]:
        bad.append(f"let through: {through}, not run: {sorted(set(names) - set(got))}")
    print("\n".join(bad) or f"as in RESULT.json: {len(got)} wrong shops, {len(through)} let through")
    sys.exit(bool(bad))


def table(out):
    breaks = json.loads((HERE / "breaks.json").read_text(encoding="utf-8"))["breaks"]
    got = read_wrong(out)
    through = [n for n in breaks if n in got and not got[n]["failed"]]
    print(f"{len(got)} of {len(breaks)} wrong shops were run, {len(through)} were let through.\n")
    print("| Left out | Rules | Failing tests |\n| --- | --- | --- |")
    for n in sorted((n for n in breaks if n in got), key=lambda n: (n not in through, n)):
        failed = [t.split(".")[-1] for t in got[n]["failed"]]
        print(f"| `{n}`: {breaks[n]['what']} | {', '.join(breaks[n]['rules'])} | {', '.join(failed[:3]) + (f' and {len(failed) - 3} more' if len(failed) > 3 else '') or 'none'} |")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--suite", type=lambda x: pathlib.Path(x).resolve())
    p.add_argument("--out", type=lambda x: pathlib.Path(x).resolve(), required=True)
    p.add_argument("--cert", default=os.environ.get("SHOP_CERT"))
    p.add_argument("--key", default=os.environ.get("SHOP_KEY"))
    p.add_argument("--tests", default="all")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--part", default="1/1")
    p.add_argument("--only", nargs="*")
    p.add_argument("what", choices=["base", "wrong", "table", "check", "check-strict"])
    a = p.parse_args()
    if a.what == "table":
        return table(a.out)
    if a.what.startswith("check"):
        return check(a.out, a.what == "check-strict")
    if not a.suite or not a.cert or not a.key:
        p.error("--suite, --cert and --key are needed (or SHOP_CERT and SHOP_KEY)")
    a.out.mkdir(parents=True, exist_ok=True)
    slots = queue.Queue()
    for i in range(a.jobs):
        slots.put(i)

    def one(setting, wrong=None):
        slot = slots.get()
        try:
            return run(a, slot, setting, wrong, wrong or f"base_{setting}")
        finally:
            slots.put(slot)

    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        if a.what == "base":
            got = dict(zip(SETTINGS, pool.map(one, SETTINGS)))
            (a.out / "base.json").write_text(json.dumps(got, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
            for s, o in got.items():
                n = [x[0] for x in o.values()]
                print(f"{s}: {len(n)} tests, {n.count('ok')} ok, {n.count('skipped')} skipped, {len(n) - n.count('ok') - n.count('skipped')} other")
            tests = sorted({t for o in got.values() for t in o})
            never = [t for t in tests if not any(o.get(t, [""])[0] == "ok" for o in got.values())]
            print(f"{len(tests)} tests, {len(tests) - len(never)} ran and passed in at least one setting")
            for t in never:
                print("  never passed:", t, {s: o[t] for s, o in got.items() if t in o})
            for t in tests:
                for s, o in got.items():
                    if o.get(t, ["ok"])[0] not in ("ok", "skipped") and s in ("plain", "draft"):
                        print("  failed:", s, t)
            return
        breaks = json.loads((HERE / "breaks.json").read_text(encoding="utf-8"))["breaks"]
        names = [n for n in breaks if not a.only or n in a.only]
        k, n = map(int, a.part.split("/"))
        names = sorted(names, key=lambda x: (breaks[x].get("setting", "plain"), x))[k - 1::n]
        used = sorted({breaks[x].get("setting", "plain") for x in names})
        base = dict(zip(used, pool.map(one, used)))
        out = {}
        for name, o in zip(names, pool.map(lambda x: one(breaks[x].get("setting", "plain"), x), names)):
            b = base[breaks[name].get("setting", "plain")]
            failed = sorted(t for t, x in o.items() if x[0] in ("FAIL", "ERROR") and b.get(t, [""])[0] not in ("FAIL", "ERROR"))
            quiet = sorted(t for t, x in o.items() if x[0] == "skipped" and b.get(t, [""])[0] == "ok")
            out[name] = {"rules": breaks[name]["rules"], "tests": len(o), "failed": failed, "now_skipped": quiet}
            print(f"{'caught     ' if failed else 'LET THROUGH'} {name} {' '.join(breaks[name]['rules'])} | {', '.join(t.split('.')[-1] for t in failed[:4])}{' and more' if len(failed) > 4 else ''}{' | now skipped: ' + ', '.join(t.split('.')[-1] for t in quiet[:3]) if quiet else ''}", flush=True)
        (a.out / f"wrong_{k}.json").write_text(json.dumps(out, indent=1, sort_keys=True), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
