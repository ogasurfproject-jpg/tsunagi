"""A repeated exercise on the TSUNAGI board (parse "batch_avow_referee"): nosai-agentavow-2026-12-reveal.

The question each night: did the author's own program give, tonight, the answers its author published? The corpus is
what AgentAvow (AgentAvow/nosai-attestation-fixtures) published at the reveal of its six cases for the NOSAI blind round
of December 2026 (release v2.0.0-reveal): for AV-01 to AV-06, the signature's cryptographic result, key status and key
thumbprint, the artifact correspondence and its reason codes, and each claim's outcome and reason codes, copied from the
release's expected-results.json, with the number of input files of each case from its manifest.json. It is pinned beside
this file (expected/nosai-agentavow-2026-12-reveal.json, sha256 pinned below) and built by build(), which refuses files
that are not the ones the release publishes.

Two rows run it, over the inputs of the release's zip (nosai-blind-round-2026-12-reveal.zip, pinned by its sha256). The
control row runs the verify.mjs inside that zip, which shows that the job itself still works. The current row runs the
verify.mjs attached to the same release tonight, over the same pinned inputs, which shows whether the author's own answer
for this round has moved. Neither row follows the default branch (its verify.mjs belongs to the v1.0.0 fixtures) or the
newest release (the author's next round is another exercise, with other inputs, answers and verifier: it would be another
row). If the control row does not pass, run_board.py says nothing about the current row that night (control_gate).

The batch (@in) is [{"name": "AV-01"}, ..., {"name": "AV-06"}] and nothing about the answers. The board's adapter
(adapters/avow_batch.py) runs `node verify.mjs` in a copy of the pinned folder and writes, keyed by case (@out):
{"inputs": {"matched", "failed"}, "signature": {"cryptographic", "key_status", "key_thumbprint"},
 "artifact_correspondence": {"outcome", "reason_codes"}, "claims": {claim id: {"outcome", "reason_codes"}},
 "own_comparison": {"pass", "fail"}, "commitment", "result", "exits": {"verify.mjs": <exit code>}}
or {"error": "<why>"}. "evaluator" may also be there: recorded, not scored. The exit code must be 0. The board compares every finding
of a case with the corpus exactly (reason codes as a set); a case counts only when all of its findings match.

What a pass shows: that this program still gives the answers its author published for these inputs. Not that the answers
are right, and not anything about inputs the round does not hold. These rows detect changes; they are not an independent
assessment, a certification or a ranking.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "nosai-agentavow-2026-12-reveal"
CORPORA = {NAME: 6}
FILES = {NAME: ("nosai-agentavow-2026-12-reveal.json",
                  "6a5d5051bb01d006f61a428447921755b471e8ca934a398bb523c27602177058")}
SCHEMA = "hs-tsunagi-avow-corpus-v0"
REPO = "https://github.com/AgentAvow/nosai-attestation-fixtures"
RELEASE = "v2.0.0-reveal"
SOURCE = {
    "repository": REPO,
    "release": RELEASE,
    "release_commit": "7777f60e7da608598b2776216c4befbe304daa34",
    "zip": {"name": "nosai-blind-round-2026-12-reveal.zip",
            "url": REPO + "/releases/download/" + RELEASE + "/nosai-blind-round-2026-12-reveal.zip",
            "sha256": "77cead1197e68615093735a97b61cffffc4bd2600393afc00a559e7c206b5e26", "bytes": 144726},
    "release_verify_mjs": {"url": REPO + "/releases/download/" + RELEASE + "/verify.mjs",
                           "sha256_at_pin": "6ad391b143df168306a76976e8db2c4e82726aa5caab9d9916d1efbc1a58d924", "bytes_at_pin": 18528},
    "manifest_sha256": "372dce4ba987515c68f7d6929d1bad3deddde456314d5411fc39be50227ac785",
    "expected_results_sha256": "2de810eefcc80b92c715dec3e636074458c6f0c030d8135ad60478cb0f5bfce4",
    "commitment": "0147cf2a8a46018d022cae07277e9a997b1e84915d015950fb18af2cac2fc82e",
    "license": "the round's files CC-BY-4.0, verify.mjs MIT (the repository's LICENSE)",
}
RESULT_LINE = "RESULT: PASS"
# as the proposal in NOSAI-Federation/community#17 states them, in the project's words; build() refuses a file that differs
STATED = {"AV-01": ("valid", "key_not_in_trusted_set", "not_evaluated"), "AV-06": ("not_checked", "key_unavailable", "not_evaluated")}
KEPT = 160


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _codes(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def build(expected_results_path, manifest_path):
    """The corpus file's bytes, from the release's expected-results.json and the round's manifest.json, refused unless
    both are the files the release publishes."""
    er, mf = open(expected_results_path, "rb").read(), open(manifest_path, "rb").read()
    if sha(er) != SOURCE["expected_results_sha256"] or sha(mf) != SOURCE["manifest_sha256"]:
        raise ValueError("expected-results.json or manifest.json is not the file the release publishes")
    E, M = json.loads(er), json.loads(mf)
    if E.get("manifest_sha256") != SOURCE["manifest_sha256"] or [c["case_id"] for c in E["cases"]] != M["cases"]:
        raise ValueError("expected-results.json does not name this manifest and its six cases")
    count = {}
    for f in M["files"]:
        count[f["path"].split("/")[0]] = count.get(f["path"].split("/")[0], 0) + 1
    cases = []
    for c in E["cases"]:
        s, a = c["signature"], c["artifact_correspondence"]
        claims = [{"claim_id": x["claim_id"], "outcome": x["outcome"], "reason_codes": list(x["reason_codes"])} for x in c["claims"]]
        if c["case_id"] in STATED and (s["cryptographic"], s["key_status"], claims[0]["outcome"]) != STATED[c["case_id"]]:
            raise ValueError("%s is not as the proposal states it" % c["case_id"])
        cases.append({"name": c["case_id"], "inputs": count[c["case_id"]],
                      "signature": {"cryptographic": s["cryptographic"], "key_status": s["key_status"],
                                    "key_thumbprint": s["key_thumbprint"]},
                      "artifact_correspondence": {"outcome": a["outcome"], "reason_codes": list(a["reason_codes"])},
                      "claims": claims})
    corpus = {
        "schema": SCHEMA,
        "corpus": NAME,
        "what": "AgentAvow's six cases for the NOSAI blind round of December 2026 and the results it published at the reveal "
                "(release v2.0.0-reveal), for the question whether the author's program gives them again.",
        "source": SOURCE,
        "result_line": RESULT_LINE,
        "attribution": "AgentAvow, AgentAvow/nosai-attestation-fixtures release v2.0.0-reveal: the signature, correspondence "
                       "and claim results of expected-results.json and the file counts of manifest.json, CC BY 4.0. Copied "
                       "without change into cases[]; the explanations and alternatives are left in the release.",
        "cases": cases,
    }
    return (json.dumps(corpus, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def read_pinned(name):
    fn, pin = FILES[name]
    raw = open(os.path.join(HERE, "expected", fn), "rb").read()
    if sha(raw) != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def from_doc(C, count=None):
    """(cases {case: what the author published}, batch [{name}]) from a corpus document. The batch carries no answer."""
    if C.get("schema") != SCHEMA or not isinstance(C.get("cases"), list) or not isinstance(C.get("source"), dict):
        raise ValueError("not a %s document" % SCHEMA)
    src = C["source"]
    if not (isinstance(src.get("commitment"), str) and len(src["commitment"]) == 64 and isinstance(C.get("result_line"), str)):
        raise ValueError("%s: the commitment or the result line is malformed" % C.get("corpus"))
    cases, batch = {}, []
    for c in C["cases"]:
        n = c.get("name")
        if not isinstance(n, str) or n in cases:
            raise ValueError("%s names a case twice or not at all" % C.get("corpus"))
        s, a, cl = c.get("signature"), c.get("artifact_correspondence"), c.get("claims")
        ok = (isinstance(c.get("inputs"), int) and c["inputs"] > 0
              and isinstance(s, dict) and isinstance(s.get("cryptographic"), str) and isinstance(s.get("key_status"), str)
              and (s.get("key_thumbprint") is None or isinstance(s.get("key_thumbprint"), str))
              and isinstance(a, dict) and isinstance(a.get("outcome"), str) and _codes(a.get("reason_codes"))
              and isinstance(cl, list) and cl
              and all(isinstance(x, dict) and isinstance(x.get("claim_id"), str) and x["claim_id"].startswith(n + ".")
                      and isinstance(x.get("outcome"), str) and _codes(x.get("reason_codes")) for x in cl)
              and len({x["claim_id"] for x in cl}) == len(cl))
        if not ok:
            raise ValueError("%s: case %s is malformed" % (C.get("corpus"), n))
        cases[n] = dict(c, commitment=src["commitment"], result_line=C["result_line"])
        batch.append({"name": n})
    if count is not None and len(cases) != count:
        raise ValueError("%s holds %d cases, not %d" % (C.get("corpus"), len(cases), count))
    return cases, batch


def load(name):
    C = read_pinned(name)
    if C.get("corpus") != name:
        raise ValueError("the pinned file is not the corpus %s" % name)
    return from_doc(C, CORPORA[name])


def _txt(v):
    """An answer value as the board keeps it: short, and never anything but a string, a bool, a number or None."""
    if v is None or isinstance(v, bool) or (isinstance(v, int) and abs(v) < 1 << 53):
        return v
    return str(v)[:KEPT]


def _with_codes(d):
    """'outcome [code, code]' with the codes sorted, or None when the answer is not of that shape."""
    if not isinstance(d, dict) or not isinstance(d.get("outcome"), str) or not _codes(d.get("reason_codes")):
        return None
    return "%s [%s]" % (d["outcome"], ", ".join(sorted(d["reason_codes"])))


def _count(d, a, b):
    if not isinstance(d, dict) or not all(isinstance(d.get(k), int) and not isinstance(d.get(k), bool) for k in (a, b)):
        return None
    return "%s %d, %s %d" % (a, d[a], b, d[b])


def findings(want, a):
    """{finding: {ok, result, want}} for one case: its input files against the manifest, the signature's three results, the
    artifact correspondence, the claims listed and each claim, the verifier's own comparison for the case, the commitment
    it recomputed, its last line and its exit code."""
    out = {}

    def put(k, got, w):
        out[k] = {"ok": type(got) is type(w) and got == w, "result": _txt(got), "want": w}
    put("inputs", _count(a.get("inputs"), "matched", "failed"), "matched %d, failed 0" % want["inputs"])
    sig = a.get("signature") if isinstance(a.get("signature"), dict) else {}
    for k in ("cryptographic", "key_status", "key_thumbprint"):
        g = sig.get(k)
        put("signature " + k, g if g is None or isinstance(g, str) else str(g), want["signature"][k])
    put("artifact_correspondence", _with_codes(a.get("artifact_correspondence")), _with_codes(want["artifact_correspondence"]))
    claims = a.get("claims") if isinstance(a.get("claims"), dict) else {}
    put("claims listed", " ".join(sorted(str(k) for k in claims)), " ".join(sorted(x["claim_id"] for x in want["claims"])))
    for x in want["claims"]:
        put("claim " + x["claim_id"], _with_codes(claims.get(x["claim_id"])), _with_codes(x))
    put("own comparison", _count(a.get("own_comparison"), "pass", "fail"), "pass %d, fail 0" % (2 + len(want["claims"])))
    put("commitment", a.get("commitment"), want["commitment"])
    put("result", a.get("result"), want["result_line"])
    ex = a.get("exits") if isinstance(a.get("exits"), dict) else {}
    put("exit", ex.get("verify.mjs"), 0)
    return out


def score(name, cases, result, total):
    per, n = {}, 0
    ok_out = isinstance(result, dict)
    for k, want in cases.items():
        a = result.get(k) if ok_out else None
        e = {"reason": None}
        if not isinstance(a, dict):
            e.update({"ok": False, "result": None, "want": "every finding as published",
                      "problem": "missing" if a is None else "not an answer object"})
        elif "error" in a:
            e.update({"ok": False, "result": None, "want": "every finding as published",
                      "problem": "error: " + str(a["error"])[:KEPT]})
        else:
            fs = findings(want, a)
            bad = [f for f, v in fs.items() if not v["ok"]]
            e.update({"ok": not bad, "result": ("all %d findings match" % len(fs)) if not bad else "differs: " + ", ".join(bad),
                      "want": "all %d findings match" % len(fs), "findings": fs})
            for extra in ("evaluator", "exits"):   # recorded beside the findings, never scored
                if isinstance(a.get(extra), dict):
                    e[extra] = {str(x)[:40]: _txt(y) for x, y in list(a[extra].items())[:8]}
        n += e["ok"]
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by case"
    return out


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        print("python3 -I tools/tsunagi/avow_corpus.py expected-results.json manifest.json   (writes expected/%s)" % FILES[NAME][0])
        sys.exit(2)
    data = build(sys.argv[1], sys.argv[2])
    with open(os.path.join(HERE, "expected", FILES[NAME][0]), "wb") as fh:
        fh.write(data)
    print("expected/%s %d bytes sha256 %s" % (FILES[NAME][0], len(data), sha(data)))
