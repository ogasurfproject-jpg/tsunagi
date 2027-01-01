"""Offline checks of the repeated exercise nosai-agentavow-2026-12-reveal: python3 -I tools/tsunagi/avow_corpus_test.py

No network and none of the author's code: the referee (avow_corpus.py) is given the published results, then results
broken one way at a time. The adapter (adapters/avow_batch.py) reads a transcript in the printed form of the release's
verifier, and is then run end to end on a made-up verifier of the same shape, packed in made-up zips standing for the
release's, as the control row and the current row would run it; verifiers broken on purpose must make the current row
fail on the case they break. The adapter's own way to the release (fetching the zip and the verifier by the release's
tag) is not run here: the pull request preview runs both rows. The control gate in run_board.py and the two registry
rows are checked last. Needs node.
"""
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "nosai-agentavow-2026-12-reveal"
ADAPTER = os.path.join(HERE, "adapters", "avow_batch.py")
CONTROL, CURRENT = "agentavow-nosai-2026-12-control", "agentavow-nosai-2026-12-current"
IDS = ["AV-01", "AV-02", "AV-03", "AV-04", "AV-05", "AV-06"]
FAILS = []
COUNT = [0]


def check(what, cond, detail=""):
    COUNT[0] += 1
    print(("ok  " if cond else "NG  ") + what + ("" if cond else "  " + str(detail)[-800:]))
    if not cond:
        FAILS.append(what)


def by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def published(cases):
    """The results the author published, in the shape the adapter writes."""
    out = {}
    for k, c in cases.items():
        out[k] = {"inputs": {"matched": c["inputs"], "failed": 0}, "signature": dict(c["signature"]),
                  "artifact_correspondence": copy.deepcopy(c["artifact_correspondence"]),
                  "claims": {x["claim_id"]: {"outcome": x["outcome"], "reason_codes": list(x["reason_codes"])} for x in c["claims"]},
                  "own_comparison": {"pass": 2 + len(c["claims"]), "fail": 0}, "commitment": c["commitment"],
                  "result": c["result_line"], "exits": {"verify.mjs": 0}}
    return out


def transcript(cases, commitment):
    """What the release's verifier prints, in its own form (its console.log lines), for the published results."""
    L = ["manifest.json sha256 " + "3" * 64, "1. Input files against manifest.json"]
    for k, c in cases.items():
        for i in range(c["inputs"]):
            L.append("  PASS  %s/file-%d.json %s... %d bytes" % (k, i, "a" * 16, 100 + i))
    L.append("  PASS  INSTRUCTIONS.md %s... 3166 bytes" % ("b" * 16))
    L.append("2. Evaluation of each case from its inputs alone")
    for k, c in cases.items():
        s, a = c["signature"], c["artifact_correspondence"]
        L.append("  %s  issuer did:example:x  kid k-1  evaluation_time 2026-12-12T12:00:00Z" % k)
        L.append("        signature: cryptographic=%s key_status=%s thumbprint=%s" % (s["cryptographic"], s["key_status"],
                                                                                   s["key_thumbprint"] or "null"))
        L.append("          note: verifies only under a JWKS key (thumbprint T) that is not pinned; header kid \"k\" is shared with pinned keys: true")
        L.append("        attestation: subject npm:@x/y@1.0.0; issuedAt 2026-12-12T04:00:00Z; expiresAt 2026-12-13T04:00:00Z; scoringRulesVersion scoring-v2; decision review")
        L.append("        artifact_correspondence: %s [%s]" % (a["outcome"], ", ".join(a["reason_codes"])))
        L.append("          signed subject npm:@x/y@1.0.0 equals the requested subject: true")
        L.append("          npm.registry: matched [dist.integrity]")
        for x in c["claims"]:
            L.append("        %s: %s [%s]%s" % (x["claim_id"], x["outcome"], ", ".join(x["reason_codes"]), " (a note)" if x["reason_codes"] else ""))
    L.append("3. Computed results against expected-results.json")
    L.append("  PASS  expected-results.json names this manifest (manifest_sha256)")
    for k, c in cases.items():
        s, a = c["signature"], c["artifact_correspondence"]
        L.append("  PASS  %s signature %s/%s" % (k, s["cryptographic"], s["key_status"]))
        L.append("  PASS  %s artifact_correspondence %s" % (k, a["outcome"]))
        for x in c["claims"]:
            L.append("  PASS  %s %s [%s]" % (x["claim_id"], x["outcome"], ", ".join(x["reason_codes"])))
    L.append("4. Commitment")
    L.append("  PASS  SHA-256(salt || JCS(expected-results)) = " + commitment)
    L += ["", "RESULT: PASS"]
    return L


# ---- a made-up verifier of the same shape (this test's own code, not the author's) -----------------------------------
VERIFY_MJS = r'''import { readFileSync } from "node:fs";
const A = JSON.parse(readFileSync("made-up-results.json", "utf8"));
const BREAK = %s;
let problems = 0;
const say = (s) => console.log(s);
say("manifest.json sha256 " + "3".repeat(64));
say("1. Input files against manifest.json");
for (const [id, c] of Object.entries(A.cases)) for (let i = 0; i < c.inputs; i++) {
  if (BREAK === "input-fails" && id === "AV-02" && i === 0) { problems++; say(`  FAIL  ${id}/file-${i}.json: sha256 ${"0".repeat(64)} size 1`); }
  else say(`  PASS  ${id}/file-${i}.json aaaaaaaaaaaaaaaa... 10 bytes`);
}
say("2. Evaluation of each case from its inputs alone");
const computed = {};
for (const [id, c0] of Object.entries(A.cases)) {
  const c = JSON.parse(JSON.stringify(c0));
  if (BREAK === "av01-trusted" && id === "AV-01") c.signature.key_status = "trusted";
  if (BREAK === "av06-invalid" && id === "AV-06") c.signature.cryptographic = "invalid";
  if (BREAK === "av03-drops-c3" && id === "AV-03") c.claims = c.claims.slice(0, 2);
  if (BREAK === "av05-one-code" && id === "AV-05") c.claims[0].reason_codes = c.claims[0].reason_codes.slice(0, 1);
  computed[id] = c;
  say(`  ${id}  issuer did:example:x  kid k  evaluation_time 2026-12-12T12:00:00Z`);
  say(`        signature: cryptographic=${c.signature.cryptographic} key_status=${c.signature.key_status} thumbprint=${c.signature.key_thumbprint}`);
  say(`        artifact_correspondence: ${c.artifact_correspondence.outcome} [${c.artifact_correspondence.reason_codes.join(", ")}]`);
  say(`          diagnostic text`);
  for (const x of c.claims) say(`        ${x.claim_id}: ${x.outcome} [${x.reason_codes.join(", ")}]`);
}
say("3. Computed results against expected-results.json");
const E = JSON.parse(readFileSync("expected-results.json", "utf8"));
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
const chk = (ok, msg) => { if (ok) say(`  PASS  ${msg}`); else { problems++; say(`  FAIL  ${msg}`); } };
for (const [id, c] of Object.entries(computed)) {
  const e = E.cases[id];
  chk(e.signature.cryptographic === c.signature.cryptographic && e.signature.key_status === c.signature.key_status, `${id} signature`);
  chk(e.artifact_correspondence.outcome === c.artifact_correspondence.outcome, `${id} artifact_correspondence`);
  for (const x of c.claims) { const y = e.claims.find((z) => z.claim_id === x.claim_id); chk(y && y.outcome === x.outcome && same(y.reason_codes, x.reason_codes), `${x.claim_id} ${x.outcome}`); }
}
say("4. Commitment");
const com = BREAK === "commitment" ? "e".repeat(64) : A.commitment;
chk(com === A.commitment, `SHA-256(salt || JCS(expected-results)) = ${com}`);
say("");
if (problems === 0) { say("RESULT: PASS"); process.exit(0); }
say(`RESULT: FAIL (${problems} problems)`);
process.exit(1);
'''


def made_up_folder(d, cases, commitment, brk=None):
    os.makedirs(d, exist_ok=True)
    res = {"commitment": commitment, "cases": {k: {"inputs": c["inputs"], "signature": c["signature"],
                                                   "artifact_correspondence": c["artifact_correspondence"], "claims": c["claims"]}
                                               for k, c in cases.items()}}
    raw = json.dumps(res, sort_keys=True).encode()
    open(os.path.join(d, "made-up-results.json"), "wb").write(raw)
    open(os.path.join(d, "expected-results.json"), "wb").write(raw)
    open(os.path.join(d, "manifest.json"), "wb").write(b'{"made_up": true}\n')
    open(os.path.join(d, "verify.mjs"), "w", encoding="utf-8", newline="\n").write(VERIFY_MJS % json.dumps(brk))
    return d


def make_zip(path, folder, extra=None):
    with zipfile.ZipFile(path, "w") as z:
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                full = os.path.join(root, f)
                z.write(full, os.path.join("blind-round-2026-12", os.path.relpath(full, folder)))
        for name, data in (extra or []):
            z.writestr(name, data)
    return path


def main():
    ac = by_path("avow_corpus_under_test", os.path.join(HERE, "avow_corpus.py"))
    ab = by_path("avow_batch_under_test", ADAPTER)
    rb = by_path("run_board_under_test", os.path.join(HERE, "run_board.py"))

    # ---- the pinned corpus ----
    cases, batch = ac.load(NAME)
    C = ac.read_pinned(NAME)
    check("six cases, AV-01 to AV-06, each named once", list(cases) == IDS and ac.CORPORA == {NAME: 6})
    check("AV-01 as the proposal states it: signature valid, key key_not_in_trusted_set, claim not_evaluated",
          cases["AV-01"]["signature"]["cryptographic"] == "valid" and cases["AV-01"]["signature"]["key_status"] == "key_not_in_trusted_set"
          and [x["outcome"] for x in cases["AV-01"]["claims"]] == ["not_evaluated"])
    check("AV-06 as the proposal states it: signature not_checked, key key_unavailable, no thumbprint, claim not_evaluated",
          cases["AV-06"]["signature"] == {"cryptographic": "not_checked", "key_status": "key_unavailable", "key_thumbprint": None}
          and [x["outcome"] for x in cases["AV-06"]["claims"]] == ["not_evaluated"])
    check("ten claims in all, and 52 input files counted from the manifest",
          sum(len(c["claims"]) for c in cases.values()) == 10 and sum(c["inputs"] for c in cases.values()) == 52)
    check("AV-05's first claim keeps both reason codes and AV-03 keeps three claims",
          cases["AV-05"]["claims"][0]["reason_codes"] == ["artifact_digest_mismatch", "subject_mismatch"] and len(cases["AV-03"]["claims"]) == 3)
    src = C["source"]
    check("the pin names the release, its commit, the zip by sha256 and length, and the commitment",
          src["release"] == "v2.0.0-reveal" and src["release_commit"] == "7777f60e7da608598b2776216c4befbe304daa34"
          and src["zip"]["sha256"] == "77cead1197e68615093735a97b61cffffc4bd2600393afc00a559e7c206b5e26" and src["zip"]["bytes"] == 144726
          and src["zip"]["url"].endswith("/releases/download/v2.0.0-reveal/nosai-blind-round-2026-12-reveal.zip")
          and src["release_verify_mjs"]["url"].endswith("/releases/download/v2.0.0-reveal/verify.mjs")
          and src["commitment"] == "0147cf2a8a46018d022cae07277e9a997b1e84915d015950fb18af2cac2fc82e")
    check("the batch carries the case names and nothing about the answers", batch == [{"name": n} for n in IDS])
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, "expected"))
        raw = open(os.path.join(HERE, "expected", ac.FILES[NAME][0]), "rb").read()
        open(os.path.join(t, "expected", ac.FILES[NAME][0]), "wb").write(raw.replace(b"key_revoked", b"trusted", 1))
        saved = ac.HERE
        ac.HERE = t
        try:
            ac.load(NAME)
            refused = False
        except ValueError:
            refused = True
        ac.HERE = saved
        check("a pinned file changed by one word is refused before anything runs", refused)
        f1, f2 = os.path.join(t, "er.json"), os.path.join(t, "m.json")
        open(f1, "w", encoding="utf-8", newline="\n").write("{}")
        open(f2, "w", encoding="utf-8", newline="\n").write("{}")
        try:
            ac.build(f1, f2)
            refused = False
        except ValueError:
            refused = True
        check("build() refuses files that are not the ones the release publishes", refused)

        def fake_release(av01_status):
            """expected-results.json and manifest.json of the release's shape, made up here, with ac.SOURCE pointed at them."""
            er = {"manifest_sha256": None, "cases": []}
            mf = {"cases": IDS, "files": [{"path": k + "/case.json"} for k in IDS]}
            for k in IDS:
                st = {"AV-01": ("valid", av01_status), "AV-06": ("not_checked", "key_unavailable")}.get(k, ("valid", "trusted"))
                er["cases"].append({"case_id": k, "signature": {"cryptographic": st[0], "key_status": st[1], "key_thumbprint": None},
                                    "artifact_correspondence": {"outcome": "not_evaluated", "reason_codes": []},
                                    "claims": [{"claim_id": k + ".c1", "outcome": "not_evaluated", "reason_codes": []}]})
            mb = json.dumps(mf).encode()
            er["manifest_sha256"] = hashlib.sha256(mb).hexdigest()
            eb = json.dumps(er).encode()
            open(f1, "wb").write(eb)
            open(f2, "wb").write(mb)
            return dict(ac.SOURCE, expected_results_sha256=hashlib.sha256(eb).hexdigest(), manifest_sha256=er["manifest_sha256"])
        saved = ac.SOURCE
        try:
            ac.SOURCE = fake_release("key_not_in_trusted_set")
            built = json.loads(ac.build(f1, f2))
            ok = len(ac.from_doc(built, 6)[0]) == 6 and built["cases"][0]["inputs"] == 1
            ac.SOURCE = fake_release("trusted")
            try:
                ac.build(f1, f2)
                refused = False
            except ValueError as e:
                refused = "as the proposal states it" in str(e)
        finally:
            ac.SOURCE = saved
        check("build() makes a corpus from the release's two files, and refuses one where AV-01 is not as the proposal states it",
              ok and refused)

    # ---- the referee ----
    right = published(cases)
    res = ac.score(NAME, cases, right, 6)
    check("the published results reproduce 6 of 6, every finding matching",
          res["reproduced"] == res["of"] == 6 and all(v["ok"] for v in res["per_vector"].values()), res)
    check("findings per case: inputs, three of the signature, correspondence, claims listed, each claim, own comparison, commitment, result, exit",
          [len(res["per_vector"][k]["findings"]) for k in IDS] == [11, 12, 13, 11, 12, 11], [len(res["per_vector"][k]["findings"]) for k in IDS])
    check("AV-06's missing thumbprint matches only as none",
          res["per_vector"]["AV-06"]["findings"]["signature key_thumbprint"] == {"ok": True, "result": None, "want": None})

    def broken(fn):
        a = copy.deepcopy(right)
        fn(a)
        return ac.score(NAME, cases, a, 6)
    r = broken(lambda a: a["AV-01"]["signature"].update(key_status="trusted"))
    check("a verifier that trusts AV-01's key fails AV-01 on the key status, and only AV-01",
          r["reproduced"] == 5 and r["per_vector"]["AV-01"]["result"] == "differs: signature key_status", r)
    r = broken(lambda a: a["AV-06"]["signature"].update(cryptographic="invalid"))
    check("a verifier that calls AV-06's signature invalid fails AV-06", r["per_vector"]["AV-06"]["result"] == "differs: signature cryptographic")
    r = broken(lambda a: a["AV-06"]["signature"].update(key_thumbprint="null"))
    check("the word null is not the absence of a thumbprint", not r["per_vector"]["AV-06"]["ok"])
    r = broken(lambda a: a["AV-02"]["signature"].update(key_thumbprint="x" + cases["AV-02"]["signature"]["key_thumbprint"][1:]))
    check("another key thumbprint fails the case", r["per_vector"]["AV-02"]["result"] == "differs: signature key_thumbprint")
    r = broken(lambda a: a["AV-05"]["claims"]["AV-05.c1"].update(reason_codes=["subject_mismatch", "artifact_digest_mismatch"]))
    check("reason codes compare as a set: the same codes in another order still match", r["reproduced"] == 6, r)
    r = broken(lambda a: a["AV-05"]["claims"]["AV-05.c1"].update(reason_codes=["subject_mismatch"]))
    check("a reason code dropped fails the claim", r["per_vector"]["AV-05"]["result"] == "differs: claim AV-05.c1")
    r = broken(lambda a: a["AV-05"]["claims"]["AV-05.c2"].update(outcome="supported"))
    check("AV-05.c2 supported instead of insufficient_evidence fails the case", r["per_vector"]["AV-05"]["result"] == "differs: claim AV-05.c2")
    r = broken(lambda a: a["AV-03"]["claims"].pop("AV-03.c3"))
    check("a claim not answered fails the list and the claim",
          r["per_vector"]["AV-03"]["result"] == "differs: claims listed, claim AV-03.c3", r["per_vector"]["AV-03"]["result"])
    r = broken(lambda a: a["AV-03"]["claims"].update({"AV-03.c4": {"outcome": "supported", "reason_codes": []}}))
    check("a claim the case does not hold fails the list", r["per_vector"]["AV-03"]["result"] == "differs: claims listed")
    r = broken(lambda a: a["AV-04"]["artifact_correspondence"].update(outcome="established", reason_codes=[]))
    check("another correspondence fails the case", r["per_vector"]["AV-04"]["result"] == "differs: artifact_correspondence")
    r = broken(lambda a: a["AV-02"]["inputs"].update(matched=12, failed=1))
    check("an input file that does not match the manifest fails its case", r["per_vector"]["AV-02"]["result"] == "differs: inputs")
    r = broken(lambda a: a["AV-03"]["own_comparison"].update(fail=1))
    check("the verifier's own comparison failing for a case fails it", r["per_vector"]["AV-03"]["result"] == "differs: own comparison")
    r = broken(lambda a: [x.update(commitment="0" * 64) for x in a.values()])
    check("another commitment fails every case", r["reproduced"] == 0)
    r = broken(lambda a: [x.update(result="RESULT: FAIL (1 problem)") for x in a.values()])
    check("a last line other than RESULT: PASS fails every case", r["reproduced"] == 0)
    r = broken(lambda a: [x.update(exits={"verify.mjs": 1}) for x in a.values()])
    check("the same lines from a verifier that exits 1 fail every case on the exit", r["reproduced"] == 0
          and r["per_vector"]["AV-01"]["result"] == "differs: exit")
    r = broken(lambda a: [x.pop("exits") for x in a.values()])
    check("no exit code recorded fails every case", r["reproduced"] == 0)
    r = broken(lambda a: a["AV-01"]["inputs"].update(matched=True, failed=0))
    check("a count must be a number, not true", not r["per_vector"]["AV-01"]["ok"])
    r = broken(lambda a: a.pop("AV-04"))
    check("a missing case counts against the program", r["reproduced"] == 5 and r["per_vector"]["AV-04"]["problem"] == "missing")
    r = broken(lambda a: a.update({"AV-02": {"error": "boom"}}))
    check("an error is recorded as the problem", r["per_vector"]["AV-02"]["problem"] == "error: boom")
    r = broken(lambda a: a.update({"AV-07": a["AV-01"]}))
    check("an extra case is listed", r.get("extra_cases") == ["AV-07"])
    check("no output, or one that is not an object, reproduces nothing and says why",
          ac.score(NAME, cases, None, 6)["reproduced"] == 0 and "problem" in ac.score(NAME, cases, [1], 6))

    # ---- reading what the verifier prints, in the release verifier's own form ----
    got, com, last = ab.read_output(transcript(cases, src["commitment"]), IDS)
    for k in IDS:
        got[k].update(commitment=com, result=last, exits={"verify.mjs": 0})
    res = ac.score(NAME, cases, got, 6)
    check("the adapter reads the release verifier's printed form back into the published results, 6 of 6",
          res["reproduced"] == 6, [res["per_vector"][k]["result"] for k in IDS])
    lines = transcript(cases, src["commitment"])
    lines[lines.index("4. Commitment") + 1] = "  FAIL  SHA-256(salt || JCS(expected-results)) = " + src["commitment"]
    _, com, _ = ab.read_output(lines, IDS)
    check("a commitment line that failed gives no commitment", com is None)
    lines = [ln for ln in transcript(cases, src["commitment"]) if not ln.startswith("2. ")]
    got, _, _ = ab.read_output(lines, IDS)
    check("without its section heading, section 2 is not read into section 1's cases", got["AV-01"]["signature"] == {})

    # ---- the adapter, end to end, on a made-up verifier in made-up zips ----
    have = shutil.which("node")
    check("node is there to run verify.mjs (the preview and the nightly board have it)", bool(have))
    if have:
        with tempfile.TemporaryDirectory() as t:
            commitment = "c" * 64
            good = made_up_folder(os.path.join(t, "good"), cases, commitment)
            zp = make_zip(os.path.join(t, "pinned.zip"), good)
            zb = open(zp, "rb").read()
            doc = copy.deepcopy(C)
            doc["corpus"] = "test-made-up"
            doc["source"]["commitment"] = commitment
            doc["source"]["zip"].update(sha256=hashlib.sha256(zb).hexdigest(), bytes=len(zb))
            doc["source"]["manifest_sha256"] = hashlib.sha256(open(os.path.join(good, "manifest.json"), "rb").read()).hexdigest()
            doc["source"]["expected_results_sha256"] = hashlib.sha256(open(os.path.join(good, "expected-results.json"), "rb").read()).hexdigest()
            cpath = os.path.join(t, "corpus.json")
            json.dump(doc, open(cpath, "w", encoding="utf-8", newline="\n"))
            tc, _ = ac.from_doc(doc, 6)

            def verifier(brk):
                p = os.path.join(t, "verify-%s.mjs" % brk)
                open(p, "w", encoding="utf-8", newline="\n").write(VERIFY_MJS % json.dumps(brk))
                return p

            def adapter(tag, mode, zpath=zp, rv=None, corpus=cpath):
                cwd = os.path.join(t, "checkout-" + tag)
                os.makedirs(cwd)
                open(os.path.join(cwd, "README.md"), "w", encoding="utf-8", newline="\n").write("the row's checkout")
                a = [sys.executable, "-I", "-B", ADAPTER, "setup", corpus, mode, "--from-zip", zpath] + (["--release-verify", rv] if rv else [])
                s = subprocess.run(a, cwd=cwd, capture_output=True, text=True, timeout=600, encoding="utf-8")
                if s.returncode != 0:
                    return s.returncode, s.stdout + s.stderr, None, "", cwd
                inp, out = os.path.join(t, tag + "-in.json"), os.path.join(t, tag + "-out.json")
                json.dump([{"name": n} for n in IDS], open(inp, "w", encoding="utf-8", newline="\n"))
                r = subprocess.run([sys.executable, "-I", "-B", ADAPTER, "run", corpus, inp, out], cwd=cwd, capture_output=True,
                                   text=True, timeout=600, encoding="utf-8")
                got = json.load(open(out, encoding="utf-8")) if r.returncode == 0 and os.path.exists(out) else None
                return 0, s.stdout, got, r.stderr, cwd

            code, said, got, err, cwd = adapter("control", "zip")
            res = ac.score(doc["corpus"], tc, got, 6)
            check("control row: the zip's verifier over the zip's inputs gives the published results, 6 of 6",
                  code == 0 and res["reproduced"] == 6, (said, err, res.get("per_vector", {}).get("AV-01")))
            check("control row: the adapter records the verifier's sha256, where it came from, and its exit code",
                  got and got["AV-01"]["evaluator"] == {"verify.mjs": hashlib.sha256((VERIFY_MJS % "null").encode()).hexdigest(), "from": "the zip"}
                  and got["AV-01"]["exits"] == {"verify.mjs": 0}, got and got["AV-01"].get("evaluator"))
            check("control row: the adapter adds only its own folder to the row's checkout",
                  sorted(os.listdir(cwd)) == [".tsunagi-avow", "README.md"], os.listdir(cwd))
            code, said, got, err, _ = adapter("current-same", "release", rv=verifier(None))
            res = ac.score(doc["corpus"], tc, got, 6)
            check("current row: the release's verifier, unchanged, over the pinned inputs: 6 of 6",
                  code == 0 and res["reproduced"] == 6 and got["AV-01"]["evaluator"]["from"] == "the release tonight", (said, err))
            for brk, case, finding, own in (("av01-trusted", "AV-01", "signature key_status, own comparison", True),
                                            ("av06-invalid", "AV-06", "signature cryptographic, own comparison", True),
                                            ("av03-drops-c3", "AV-03", "claim AV-03.c3", False),
                                            ("av05-one-code", "AV-05", "claim AV-05.c1, own comparison", True),
                                            ("input-fails", "AV-02", "differs: inputs, result", True)):
                code, said, got, err, _ = adapter("current-" + brk, "release", rv=verifier(brk))
                res = ac.score(doc["corpus"], tc, got, 6)
                pv = res["per_vector"]
                others = [k for k in IDS if k != case]
                check("current row, verifier broken on purpose (%s): %s fails on %s%s" % (
                          brk, case, finding, "; its own comparison fails too, so every case shows its last line" if own else
                          "; it passes its own comparison, the board still sees the claim it dropped, and only that case fails"),
                      code == 0 and not pv[case]["ok"] and finding in pv[case]["result"]
                      and got[case]["exits"] == {"verify.mjs": 1 if own else 0}
                      and (all(not pv[k]["findings"]["result"]["ok"] for k in others) if own else
                           all(pv[k]["ok"] for k in others) and res["reproduced"] == 5),
                      (said, err, pv[case].get("result")))
            code, said, got, err, _ = adapter("current-commitment", "release", rv=verifier("commitment"))
            res = ac.score(doc["corpus"], tc, got, 6)
            check("current row, a verifier that recomputes another commitment fails every case on it",
                  res["reproduced"] == 0 and all("commitment" in res["per_vector"][k]["result"] for k in IDS), res["per_vector"]["AV-01"]["result"])
            code, said, got, err, _ = adapter("current-missing", "release", rv=os.path.join(t, "no-such-file"))
            check("current row: a verifier the release no longer carries stops the setup: not checked",
                  code != 0 and got is None and "not checked: verify.mjs could not be fetched" in said, said)

            other = os.path.join(t, "other.zip")
            shutil.copyfile(zp, other)
            with zipfile.ZipFile(other, "a") as z:
                z.writestr("blind-round-2026-12/extra.txt", "x")
            code, said, got, _, _ = adapter("refused", "zip", zpath=other)
            check("setup refuses a zip that is not the pinned one: that night is not checked",
                  code != 0 and got is None and "not checked: the release's zip is not the pinned one" in said, said)
            same_len = os.path.join(t, "same-length.zip")
            b = bytearray(zb)
            b[len(b) // 2] ^= 1
            open(same_len, "wb").write(bytes(b))
            code, said, got, _, _ = adapter("same-length", "zip", zpath=same_len)
            check("setup refuses a zip of the pinned length with one byte changed, before unpacking it",
                  code != 0 and "not checked: the release's zip is not the pinned one" in said, said)

            def pinned_doc(tag, zpath):
                d = copy.deepcopy(doc)
                b = open(zpath, "rb").read()
                d["source"]["zip"].update(sha256=hashlib.sha256(b).hexdigest(), bytes=len(b))
                p = os.path.join(t, tag + ".json")
                json.dump(d, open(p, "w", encoding="utf-8", newline="\n"))
                return p
            for what, extra in (("a path that climbs out", [("../outside.txt", "x")]),
                                ("a path that climbs out from inside the folder", [("blind-round-2026-12/../../outside.txt", "x")])):
                evil = make_zip(os.path.join(t, "evil-%d.zip" % len(what)), good, extra)
                code, said, got, _, _ = adapter("evil-%d" % len(what), "zip", zpath=evil, corpus=pinned_doc("evil-%d" % len(what), evil))
                check("setup refuses a pinned zip holding %s, and writes nothing there" % what,
                      code != 0 and "not checked: the pinned zip was not unpacked" in said and not os.path.exists(os.path.join(t, "outside.txt")), said)
            link = os.path.join(t, "link.zip")
            make_zip(link, good)
            with zipfile.ZipFile(link, "a") as z:
                info = zipfile.ZipInfo("blind-round-2026-12/link")
                info.external_attr = 0o120777 << 16
                z.writestr(info, "/etc/passwd")
            code, said, got, _, _ = adapter("link", "zip", zpath=link, corpus=pinned_doc("link", link))
            check("setup refuses a link in the pinned zip", code != 0 and "symbolic link" in said, said)
            twice = os.path.join(t, "twice.zip")
            make_zip(twice, good)
            with zipfile.ZipFile(twice, "a") as z:
                for f in ("manifest.json", "expected-results.json"):
                    z.write(os.path.join(good, f), "copy/" + f)
            code, said, got, _, _ = adapter("twice", "zip", zpath=twice, corpus=pinned_doc("twice", twice))
            check("setup refuses a zip with two folders that could be the pinned one", code != 0 and "one folder" in said, said)
            nover = os.path.join(t, "nover.zip")
            with zipfile.ZipFile(nover, "w") as z:
                for f in ("manifest.json", "expected-results.json", "made-up-results.json"):
                    z.write(os.path.join(good, f), "blind-round-2026-12/" + f)
            code, said, got, _, _ = adapter("nover", "zip", zpath=nover, corpus=pinned_doc("nover", nover))
            check("control row: a pinned folder without verify.mjs stops the setup", code != 0 and "holds no verify.mjs" in said, said)
            code, said, got, _, _ = adapter("nover-current", "release", zpath=nover, rv=verifier(None), corpus=pinned_doc("nover", nover))
            res = ac.score(doc["corpus"], tc, got, 6)
            check("current row: the release's verifier runs even where the zip had none", code == 0 and res["reproduced"] == 6, said)
            d = os.path.join(t, "no-setup")
            os.makedirs(d)
            out = os.path.join(t, "no-setup-out.json")
            subprocess.run([sys.executable, "-I", "-B", ADAPTER, "run", cpath, os.devnull, out], cwd=d, capture_output=True, timeout=60)
            got = json.load(open(out, encoding="utf-8"))
            check("run without setup answers every case with not checked", all(got[k]["error"].startswith("not checked") for k in IDS))

            # the whole board, run_board() itself, on the two rows: the made-up corpus pinned in place of the real one
            os.makedirs(os.path.join(t, "board", "expected"))
            raw = open(cpath, "rb").read()
            open(os.path.join(t, "board", "expected", "made-up.json"), "wb").write(raw)
            saved = (rb.AVOW.HERE, rb.AVOW.FILES, rb.AVOW.CORPORA)
            rb.AVOW.HERE = os.path.join(t, "board")
            rb.AVOW.FILES = {"test-made-up": ("made-up.json", hashlib.sha256(raw).hexdigest())}
            rb.AVOW.CORPORA = {"test-made-up": 6}

            def board(tag, ctl_zip, cur_brk):
                def impl(iid, mode, zpath, extra, rv=None):
                    d = os.path.join(t, "b-" + tag + "-" + mode)
                    os.makedirs(d)
                    a = [sys.executable, "-I", "-B", "@board/adapters/avow_batch.py"]
                    corpus = cpath if zpath == zp else pinned_doc("b-" + tag, zpath)
                    return dict({"id": iid, "ours": False, "author": "a", "repo": None, "language": "JavaScript",
                                 "runs": [{"corpus": "test-made-up", "cwd": d,
                                           "setup": a + ["setup", corpus, mode, "--from-zip", zpath] + (["--release-verify", rv] if rv else []),
                                           "cmd": a + ["run", corpus, "@in", "@out"], "parse": "batch_avow_referee", "total": 6}]}, **extra)
                spec_t = {"implementations": [impl(CONTROL, "zip", ctl_zip, {}),
                                              impl(CURRENT, "release", zp, {"control": CONTROL}, rv=verifier(cur_brk))], "pairs": []}
                return rb.run_board(spec_t, os.path.join(t, "ext-" + tag))[0]
            try:
                rows = board("good", zp, None)
                check("run_board: both rows pass 6 of 6, scored by the board",
                      [(r["status"], r.get("passed"), r.get("reproduced"), r["scored_by"]) for r in rows] == [("ran", True, 6, "board")] * 2, rows)
                rows = board("cur-broken", zp, "av01-trusted")
                check("run_board: a current verifier that trusts AV-01's key is a FAIL beside a passing control, with the value it gave",
                      rows[0]["passed"] and rows[1]["status"] == "ran" and rows[1]["passed"] is False
                      and rows[1]["per_vector"]["AV-01"]["findings"]["signature key_status"]["result"] == "trusted",
                      (rows[0].get("passed"), rows[1]["status"], rows[1].get("reproduced")))
                bad_ctl = os.path.join(t, "bad-ctl.zip")
                bdir = made_up_folder(os.path.join(t, "bad-ctl"), cases, commitment, "av06-invalid")
                make_zip(bad_ctl, bdir)
                rows = board("ctl-broken", bad_ctl, None)
                check("run_board: when the control fails, the current row is not checked, though its own run matched",
                      rows[0]["passed"] is False and rows[1]["status"] == "not_run" and "per_vector" not in rows[1]
                      and rows[1]["reason"].startswith("not checked: the control row"), rows)
                rows = board("ctl-refused", link, None)
                check("run_board: a control whose zip is refused is not run, and the current row is not checked",
                      [r["status"] for r in rows] == ["not_run", "not_run"] and "not checked" in rows[0]["reason"]
                      and rows[1]["reason"].startswith("not checked: the control row"), rows)
            finally:
                rb.AVOW.HERE, rb.AVOW.FILES, rb.AVOW.CORPORA = saved

    # ---- the board: the registry rows, the gate, the table ----
    check("run_board scores the corpus itself", "batch_avow_referee" in rb.BOARD_SCORED and NAME in rb.AVOW.CORPORA)
    spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
    reg = {i["id"]: i for i in spec["implementations"]}
    c, u = reg.get(CONTROL), reg.get(CURRENT)
    check("two registry rows: the control pinned at the release's commit, the current at the default head naming its control",
          c and u and c.get("pin") == src["release_commit"] and "pin" not in u and u.get("control") == CONTROL
          and c["repo"] == u["repo"] == src["repository"] + ".git" and "control" not in c)
    runs = [r for i in (c or {}, u or {}) for r in i.get("runs", [])]
    check("both run the corpus through the board's adapter, the control with the zip's verifier and the current with the release's",
          len(runs) == 2 and all(r["corpus"] == NAME and r["parse"] == "batch_avow_referee" and r["total"] == 6
                                 and r["cmd"][:5] == ["python3", "-I", "-B", "@board/adapters/avow_batch.py", "run"]
                                 and r["setup"][4] == "setup" for r in runs)
          and [r["setup"][-1] for r in runs] == ["zip", "release"])
    words = ((c or {}).get("note", "") + " " + (u or {}).get("note", "")).lower()
    check("the rows' notes ask the author's question and say what a pass does not show",
          "gives, tonight, the answers its author published" in words and "not a certification or a ranking" in words
          and "another row" in words and "newest release" in words
          and not any(w in words.replace("a certification or a ranking", "") for w in ("proof", "certif", "rank", "endorse")))
    other = [i["id"] for i in spec["implementations"] if any(r["corpus"] == NAME for r in i["runs"])]
    check("no other row runs this corpus", sorted(other) == sorted([CONTROL, CURRENT]))

    def row(iid, status="ran", passed=True):
        r = {"implementation": iid, "ours": False, "corpus": NAME, "commit": "a" * 40, "pinned": iid == CONTROL, "mode": "rerun",
             "scored_by": "board", "expected_total": 6, "status": status}
        if status == "ran":
            r.update({"passed": passed, "reproduced": 6 if passed else 5, "of": 6, "per_vector": {}, "exit": 0, "seconds": 1.0})
        else:
            r["reason"] = "setup failed"
        return r
    rows = rb.control_gate(spec, [row(CONTROL), row(CURRENT, passed=False)])
    check("gate: with the control passing, the current row keeps its own result, a failure included",
          rows[1]["status"] == "ran" and rows[1]["passed"] is False)
    rows = rb.control_gate(spec, [row(CONTROL, passed=False), row(CURRENT)])
    check("gate: with the control failing, the current row is not checked and says why",
          rows[1]["status"] == "not_run" and rows[1]["reason"].startswith("not checked: the control row " + CONTROL))
    board_doc = {"board_sha256": "0" * 64, "measured_at": "2026-12-25T00:00:00Z",
                 "summary": {"passed": 1, "runs": 1, "outside_passed": 1}, "pairs": [],
                 "implementations": {CONTROL: {"author": "AgentAvow", "repo": c["repo"] if c else ""}},
                 "runs": [row(CONTROL)]}
    md = rb.to_md(board_doc)
    check("the table shows the control row as pass 6/6", "pass 6/6" in md and CONTROL in md, md[-600:])

    print("")
    if FAILS:
        print("FAIL %d of %d (avow corpus)" % (len(FAILS), COUNT[0]))
        return 1
    print("ALL PASS (avow corpus: %d checks)" % COUNT[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
