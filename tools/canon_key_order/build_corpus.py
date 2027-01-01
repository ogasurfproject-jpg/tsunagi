#!/usr/bin/env python3
"""Builds tools/tsunagi/expected/canon-key-order-v0.json: the member order of RFC 8785 (JCS), section 3.2.3.

    python3 -I tools/canon_key_order/build_corpus.py [--check]

Each case is one JSON text. Its expected bytes are written by this project's two writers, writer.py (Python) and
writer.mjs (Node), each from RFC 8785 alone; the build stops unless both give the same bytes for every case, and unless the
sample of RFC 8785 section 3.2.3 comes out in the order the RFC lists. --check builds again and compares with the file.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tsunagi", "expected", "canon-key-order-v0.json")
NAME = "canon-key-order-v0"

# (name, the JSON text, where it comes from)
CASES = (
    ("rfc8785-3.2.3-sample",
     '{"\\u20ac":"Euro Sign","\\r":"Carriage Return","\\ufb33":"Hebrew Letter Dalet With Dagesh","1":"One",'
     '"\\ud83d\\ude00":"Emoji: Grinning Face","\\u0080":"Control","\\u00f6":"Latin Small Letter O With Diaeresis"}',
     "RFC 8785 section 3.2.3, its test data for the sorting scheme"),
    ("rfc8785-3.2.3-plain-english", '{"ab":1,"aa":2,"a":3,"":4}', "RFC 8785 section 3.2.3, its plain English order"),
    ("names-like-numbers-top", '{"b":1,"10":"ten","2":"two","a":3}', "names that are array indices, at the top"),
    ("names-like-numbers-nested", '{"a":{"3":3,"20":2,"100":1}}', "names that are array indices, one level down"),
    ("names-like-numbers-in-array", '[{"10":1,"9":2}]', "names that are array indices, in an object in an array"),
    ("not-quite-indices", '{"01":1,"1":2,"-1":3,"1.5":4,"0":5}', "names that look like numbers but are not array indices"),
    ("index-boundary-2-32", '{"4294967295":1,"4294967294":2,"a":3}', "the last array index and the first name past it"),
    ("above-ffff-beside-e000", '{"\\ue000":1,"\\ud83d\\ude00":2}', "a name above U+FFFF beside one at U+E000"),
    ("nested-three-levels", '{"z":{"10":{"b":1,"2":2,"a":3},"9":[1,2]},"1":{"y":0,"0":{"11":1,"1":2}}}',
     "names that are array indices and others, three levels deep"),
    ("objects-in-arrays", '[{"b":1,"a":2},{"20":1,"3":2},[{"y":1,"x":2}],{"":1}]',
     "objects in an array and in an array in an array; the arrays keep their order"),
    ("above-ffff-several",
     '{"\\ud83d\\ude00":1,"\\uffff":2,"\\ue000":3,"\\ud800\\udc00":4,"a":5,"\\uff5e":6}',
     "names above U+FFFF among names from U+E000 to U+FFFF, where code point order and UTF-16 order differ"),
    ("above-ffff-nested-in-array", '[{"x":{"\\ud83d\\ude00":1,"\\ue000":2}}]', "the same, two levels down in an array"),
    ("numbers-and-names-mixed", '{"a":1,"0":2,"b":3,"1":4,"10":5,"A":6,"_":7," ":8,"9":9}',
     "names that are array indices mixed with letters, an underscore and a space"),
    ("empty-name", '{"":1,"a":2,"0":3}', "the empty name beside an array index"),
    ("empty-name-nested", '{"a":{"":{"":0}},"":[{"":1,"b":2}]}', "the empty name at three levels and in an array"),
    ("index-4294967294-beside-5", '{"4294967294":1,"5":2}', "the last array index beside a small one"),
    ("not-index-4294967295-beside-5", '{"5":1,"4294967295":2,"4294967294":3}',
     "the first name past the last array index, beside two indices"),
    ("past-the-last-index", '{"4294967296":1,"4294967295":2,"4294967294":3,"a":4}', "names past the last array index"),
)
RFC_ORDER = ["Carriage Return", "One", "Control", "Latin Small Letter O With Diaeresis", "Euro Sign", "Emoji: Grinning Face",
             "Hebrew Letter Dalet With Dagesh"]


def _writer():
    spec = importlib.util.spec_from_file_location("canon_key_order_writer", os.path.join(HERE, "writer.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def node_bytes(cases):
    """{name: hex} from writer.mjs, through its batch form."""
    with tempfile.TemporaryDirectory() as t:
        i, o = os.path.join(t, "in.json"), os.path.join(t, "out.json")
        json.dump([{"name": n, "input": x} for n, x, _ in cases], open(i, "w", encoding="utf-8", newline="\n"))
        subprocess.run(["node", os.path.join(HERE, "writer.mjs"), "--batch", i, o], check=True)
        out = json.load(open(o, encoding="utf-8"))
    return {n: a["canonical_hex"] for n, a in out.items()}


def build():
    w = _writer()
    py = {n: w.canonical(x).hex() for n, x, _ in CASES}
    js = node_bytes(CASES)
    differ = sorted(n for n in py if js.get(n) != py[n])
    if differ or len(js) != len(py):
        raise SystemExit("build_corpus: the two writers differ on %s" % (", ".join(differ) or "the number of cases"))
    if len({n for n, _, _ in CASES}) != len(CASES):
        raise SystemExit("build_corpus: a case name is used twice")
    sample = json.loads(bytes.fromhex(py["rfc8785-3.2.3-sample"]).decode("utf-8"))
    if list(sample.values()) != RFC_ORDER:
        raise SystemExit("build_corpus: the sample of RFC 8785 3.2.3 is not in the order the RFC lists")
    if list(json.loads(bytes.fromhex(py["rfc8785-3.2.3-plain-english"]).decode("utf-8"))) != ["", "a", "aa", "ab"]:
        raise SystemExit("build_corpus: the plain English order of RFC 8785 3.2.3 does not come out")
    corpus = {
        "schema": "hs-tsunagi-canonical-v0",
        "corpus": NAME,
        "profile": "rfc8785 section 3.2.3 (member order), with strings as RFC 8785 3.2.2.2 writes them and integers below 2^53",
        "what_this_is": ("The member order of RFC 8785 (JCS), section 3.2.3: the names of every object sorted by their UTF-16 "
                         "code units, at every level, an array keeping its order. The board gives an implementation each case's "
                         "JSON text without the expected bytes, and compares the canonical bytes it writes with these, exactly. "
                         "The cases are where writers part: a JavaScript object lists the names that are array indices ('0' to "
                         "'4294967294') first, in number order, so sorting names into a new object and calling JSON.stringify is "
                         "not RFC 8785; Python's json.dumps(sort_keys=True) and Go's encoding/json sort by code point, which "
                         "differs only above U+FFFF. Every value is a string or an integer below 2^53, so only the member order "
                         "is tested here."),
        "source": {"rfc": "RFC 8785, section 3.2.3 (and 3.2.2.2 for strings)",
                   "made_by": "tools/canon_key_order/build_corpus.py: writer.py and writer.mjs, each written from RFC 8785 alone, "
                              "must give the same bytes, and the RFC's own sample must come out in the order it lists"},
        "answer": {"accepted": {"canonical_hex": "<the canonical UTF-8 bytes, lower case hex>"},
                   "refused": {"rejected": True, "why": "<optional, recorded, not scored>"}},
        "cases": [{"name": n, "input": x, "from": f, "expect": {"canonical_hex": py[n]}} for n, x, f in CASES],
    }
    return (json.dumps(corpus, indent=1, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")


def main(argv):
    data = build()
    if argv[1:] == ["--check"]:
        same = os.path.exists(OUT) and open(OUT, "rb").read() == data
        print("build_corpus: %s is %s" % (os.path.relpath(OUT), "up to date" if same else "NOT what the writers give"))
        return 0 if same else 1
    if argv[1:]:
        raise SystemExit(__doc__)
    with open(OUT, "wb") as f:
        f.write(data)
    print("build_corpus: wrote %s (%d cases)" % (os.path.relpath(OUT), len(CASES)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
