"""ReceiptOS N3, rule 5, draft 2, on the TSUNAGI board (parse "batch_n3_referee"): nosai-kvrm-n3-rule5-draft2-5e3d8de1.

Six receipts, C to H, that differ only in the runtime_config they carry (and in the IDs and descriptors that follow from
it), from the packet nosai-kvrm-receiptos-n3-rule5-draft2 of
pipavlo82/erc8373-independent-review at commit 5e3d8de1, pinned beside this file (expected/, sha256 below) and built by
tools/n3_rule5_draft2/build_corpus.py. The question: does a reader of the five files of a case give the record that the
packet expects, byte for byte?

The batch (@in) is [{"name": "C", "files": {"claim.json": its text, "config.json", "evidence.json", "receipt.json",
"registry.json"}}] and says nothing about the answers. An implementation writes one JSON object keyed by case (@out). Each
value is {"exit": 0, "record": the text it gave} or {"error": "<why>"}. A reader that takes the five paths, prints its
record and exits runs unchanged through adapters/record_files_batch.py.

A case counts when the exit is 0 and the record is the expected one, byte for byte. The cell shows the outcome, its reason
code and the two booleans of configurationBinding of the record that was given, because the booleans say which of the two
comparisons failed. They are shown, and the bytes decide.

What a pass shows: that the reader gives the packet's record for these six inputs. All six get past rules 1, 3 and 4 (the
descriptors, the pin, the receipt ID), so a reader that leaves out rules 1 and 3, and the comparisons of rule 4, passes too
(it still has to compute the receipt ID, which the record shows): the inputs on which they stop are not in this corpus, and
the packet's own check.py runs them. The six are derived from one receipt. Nothing here says
that a decision was right, or that the draft is.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"nosai-kvrm-n3-rule5-draft2-5e3d8de1": 6}
FILES = {"nosai-kvrm-n3-rule5-draft2-5e3d8de1": ("nosai-kvrm-n3-rule5-draft2-5e3d8de1.json",
                                                "dc0f87f0eb6217cb8bdc144bf916cb6ac93176a6304d432b2e5e2fc1e7ccce7c")}
SCHEMA = "hs-tsunagi-n3-corpus-v0"
INPUTS = ("claim.json", "config.json", "evidence.json", "receipt.json", "registry.json")
FLAGS = ("embeddedEqualsPinned", "storedDigestEqualsRecomputed")
KEPT = 160


def read_pinned(name):
    fn, pin = FILES[name]
    with open(os.path.join(HERE, "expected", fn), "rb") as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def from_doc(C, count=None):
    """(cases {name: what is wanted}, batch [{name, files}]) from a corpus document. The batch carries no answer."""
    if C.get("schema") != SCHEMA or not isinstance(C.get("cases"), list):
        raise ValueError("not a %s document" % SCHEMA)
    cases, batch = {}, []
    for c in C["cases"]:
        n, files, want = c.get("name"), c.get("files"), c.get("want")
        if not isinstance(n, str) or n in cases:
            raise ValueError("%s names a case twice or not at all" % C.get("corpus"))
        if not (isinstance(files, dict) and tuple(sorted(files)) == INPUTS and all(isinstance(t, str) for t in files.values())
                and isinstance(want, dict) and set(want) == {"exit", "record"} and want["exit"] == 0
                and type(want["exit"]) is int and isinstance(want["record"], str)):
            raise ValueError("%s: case %s is malformed" % (C.get("corpus"), n))
        cases[n] = dict(want)
        batch.append({"name": n, "files": dict(files)})
    if count is not None and len(cases) != count:
        raise ValueError("%s holds %d cases, not %d" % (C.get("corpus"), len(cases), count))
    return cases, batch


def load(name):
    C = read_pinned(name)
    if C.get("corpus") != name:
        raise ValueError("the pinned file is not the corpus %s" % name)
    return from_doc(C, CORPORA[name])


def _short(v):
    if v is None or isinstance(v, bool):
        return json.dumps(v)
    return v[:60].replace("/", "|") if isinstance(v, str) else "?"  # a slash stands between two of them only


def word(record):
    """outcome/reasonCode/embeddedEqualsPinned/storedDigestEqualsRecomputed of a record's text, for the cell. A text that
    does not hold them is shown as what it is: not a record."""
    try:
        r = json.loads(record)
        b = r["configurationBinding"]
        return "/".join(_short(v) for v in (r["outcome"], r["reasonCode"], b[FLAGS[0]], b[FLAGS[1]]))
    except (ValueError, KeyError, TypeError, RecursionError):
        return "not a record of this draft"


def _answer(a):
    """(answer, None) for a well-formed answer, otherwise (None, what is wrong with it)."""
    if not isinstance(a, dict):
        return None, ("missing" if a is None else "not an answer object")
    if "error" in a:
        return None, "error: " + str(a["error"])[:KEPT]
    if set(a) != {"exit", "record"}:
        return None, "not {exit, record}"
    if type(a["exit"]) is not int or not 0 <= a["exit"] <= 255:
        return None, "exit is not a whole number from 0 to 255"
    if not isinstance(a["record"], str):
        return None, "record is not a text"
    return a, None


def score(name, cases, result, total):
    per, n = {}, 0
    ok_out = isinstance(result, dict)
    for k, want in cases.items():
        got, problem = _answer(result.get(k) if ok_out else None)
        good = got is not None and got["exit"] == want["exit"] and got["record"] == want["record"]
        e = {"ok": good, "result": None, "reason": None, "want": word(want["record"])}
        if got is None:
            e["problem"] = problem
        else:
            e["result"] = word(got["record"])
            if got["exit"] != 0:
                e["problem"] = "exit %d, which gives no record" % got["exit"]
            elif not good:
                e["problem"] = "the bytes of the record are not the expected ones"
        n += good
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by case name"
    return out
