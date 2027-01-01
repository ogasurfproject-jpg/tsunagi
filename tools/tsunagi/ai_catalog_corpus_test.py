"""Offline checks of ai_catalog_corpus.py, the board's referee for the AI Catalog trust manifests:
python3 -I tools/tsunagi/ai_catalog_corpus_test.py

No network. The corpus is rebuilt by its builder and must match the pinned copy byte for byte; both readers of this project are
run on every case; and the referee is given right answers, then answers broken one way at a time.
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "ai_catalog_trust")
FAILS = []


def check(what, cond, detail=""):
    print(("ok  " if cond else "NG  ") + what + ("" if cond else "  " + str(detail)[-800:]))
    if not cond:
        FAILS.append(what)


def referee():
    spec = importlib.util.spec_from_file_location("ai_catalog_corpus_under_test", os.path.join(HERE, "ai_catalog_corpus.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ac = referee()
    groups = {name: ac.load(name) for name in ac.CORPORA}
    check("the three groups hold 153 cases, and no batch carries an answer, a note or a section",
          sum(len(c) for c, _ in groups.values()) == 153
          and all(set(b) == {"name", "case"} and set(b["case"]) <= set(ac.SHOWN) for _, batch in groups.values() for b in batch))
    r = subprocess.run([sys.executable, os.path.join(TOOL, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    check("the pinned corpus is what build_corpus.py makes", r.returncode == 0, r.stdout + r.stderr)

    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        for name, (cases, batch) in groups.items():
            with open(src, "w", encoding="utf-8", newline="\n") as f:
                json.dump(batch, f)
            for label, cmd in (("Python", [sys.executable, "-I", "reader.py"]), ("JavaScript", ["node", "reader.mjs"])):
                p = subprocess.run(cmd + ["--batch", src, dst], cwd=TOOL, capture_output=True, text=True, encoding="utf-8")
                with open(dst, encoding="utf-8") as f:
                    s = ac.score(name, cases, json.load(f) if p.returncode == 0 else None, len(cases))
                check("the %s reader reproduces %d of %d of %s" % (label, len(cases), len(cases), name), s["reproduced"] == len(cases), p.stderr or s)

    for name, (cases, _) in groups.items():
        check("right answers score all of " + name, ac.score(name, cases, copy.deepcopy(cases), len(cases))["reproduced"] == len(cases))
    name = ac.NAME + "/endorsement"
    cases = groups[name][0]
    two = "publisher-and-assessor"

    def broken(key, value, name=name):
        cases = groups[name][0]
        res = copy.deepcopy(cases)
        if value is KeyError:
            del res[key]
        else:
            res[key] = value
        s = ac.score(name, cases, res, len(cases))
        return s["reproduced"] == len(cases) - 1 and not s["per_vector"][key]["ok"], s["per_vector"][key]

    for what, value in (("one word of two wrong", {"manifests": ["publisher", "none"]}), ("the words in another order", {"manifests": ["contributor", "publisher"]}),
                        ("a word too few", {"manifests": ["publisher"]}), ("a word nobody knows", {"manifests": ["publisher", "trusted"]}),
                        ("a word that is a list", {"manifests": ["publisher", ["contributor"]]}), ("a refused document that should count", {"manifests": "refused"}),
                        ("another shape", {"manifests": ["publisher", "contributor"], "why": "x"}), ("an error", {"error": "boom"}),
                        ("not an object", ["publisher", "contributor"]), ("a missing case", KeyError)):
        ok, cell = broken(two, value)
        check("%s is a miss" % what, ok, cell)
    res = copy.deepcopy(cases)
    refused = [k for k, w in cases.items() if set(w["manifests"]) == {"none"}]
    res.update({k: {"manifests": "refused"} for k in refused})
    check("a refused document reads as none for each of its manifests", ac.score(name, cases, res, len(cases))["reproduced"] == len(cases))
    check("a reader that refuses everything reproduces only the %d cases in which nothing counts" % len(refused),
          ac.score(name, cases, {k: {"manifests": "refused"} for k in cases}, len(cases))["reproduced"] == len(refused) < len(cases))
    policy = "https://ai-catalog.org/extensions/policy-urls"
    for what, value in (("an extension that did not match", {"manifests": ["publisher"], "extensions": {policy: "failed"}}),
                        ("no word about the extension", {"manifests": ["publisher"], "extensions": {}}),
                        ("no extensions at all", {"manifests": ["publisher"]}), ("a refused document", {"manifests": "refused", "extensions": "refused"})):
        ok, cell = broken("ext-match", value, ac.NAME + "/extensions")
        check("%s is a miss" % what, ok, cell)
    for what, value in (("none", {"catalog": "none"}), ("true", {"catalog": True}), ("a list", {"catalog": ["operator"]})):
        ok, cell = broken("cat-plain", value, ac.NAME + "/catalog")
        check("a catalog answered with %s is a miss" % what, ok, cell)
    for what, result in (("nothing", None), ("a list", []), ("a text", "publisher")):
        s = ac.score(name, cases, result, len(cases))
        check("an output file that holds %s reproduces nothing" % what, s["reproduced"] == 0 and s["problem"], s)
    s = ac.score(name, cases, dict(copy.deepcopy(cases), more={"manifests": []}), len(cases))
    check("a case nobody asked for is named", s["extra_cases"] == ["more"])
    print("%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
