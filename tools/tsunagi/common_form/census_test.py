#!/usr/bin/env python3
"""census.py on a small registry made here, served from this machine, with stand-ins for the SDKs. Offline; no SDK runs.
Needs the Python package cryptography."""
import base64
import collections
import contextlib
import hashlib
import http.server
import io
import json
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FAILED = []
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def t(name, ok):
    print(("ok   " if ok else "NG   ") + name)
    if not ok:
        FAILED.append(name)


def signers():
    """{alg: (sign(bytes), the public JWK, PEM)} with keys made on the spot"""
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    n = lambda x, size: b64(x.to_bytes(size, "big"))
    e, d, r = ec.generate_private_key(ec.SECP256R1()), ed25519.Ed25519PrivateKey.generate(), rsa.generate_private_key(65537, 2048)
    en, rn = e.public_key().public_numbers(), r.public_key().public_numbers()

    def es(m):
        a, b = decode_dss_signature(e.sign(m, ec.ECDSA(hashes.SHA256())))
        return a.to_bytes(32, "big") + b.to_bytes(32, "big")
    pem = e.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo).decode()
    return {"ES256": (es, {"kty": "EC", "crv": "P-256", "x": n(en.x, 32), "y": n(en.y, 32)}, pem),
            "EdDSA": (d.sign, {"kty": "OKP", "crv": "Ed25519", "x": b64(d.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw))}, None),
            "PS256": (lambda m: r.sign(m, padding.PSS(padding.MGF1(hashes.SHA256()), 32), hashes.SHA256()),
                      {"kty": "RSA", "n": n(rn.n, 256), "e": "AQAB"}, None)}


def main():
    pages, hits = {}, collections.Counter()

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits[self.path] += 1
            body = pages.get(self.path)
            if isinstance(body, str):
                self.send_response(302)
                self.send_header("Location", body)
                self.end_headers()
                return
            self.send_response(200 if body is not None else 404)
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = "127.0.0.1:%d" % server.server_port
    os.environ["CENSUS_TEST_HOST"] = host
    import census
    import make_cards as mk
    import measure
    import readings

    base, made = "http://" + host, signers()
    jwk = {a: dict(k, kid="k-" + a) for a, (_, k, _) in made.items()}
    pages["/keys"] = json.dumps({"keys": list(jwk.values())}).encode()
    pages["/one-key"] = json.dumps({"keys": [dict(jwk["ES256"], kid="renamed")]}).encode()
    pages["/pem"] = json.dumps({"k-ES256": made["ES256"][2]}).encode()
    urls = []

    def serve(name, change=None, under=None, alg="ES256", head=None, raw=None, loose=None):
        c = mk.minimal()
        c["name"] = "Secret name " + name
        if change:
            change(c)
        if under:
            h = dict({"alg": alg, "kid": "k-" + alg, "typ": "JOSE"}, **({"jku": base + "/keys"} if head is None else head))
            p = b64(json.dumps(h).encode())
            s = made[alg][0]((p + "." + b64(mk.canonical(readings.SDKS[under](c)))).encode())
            c["signatures"] = [dict({"protected": p, "signature": b64(s)}, **({"header": loose} if loose else {}))]
        pages["/cards/" + name] = raw if raw is not None else json.dumps(c).encode()
        urls.append(base + "/cards/" + name)

    old = lambda c: c.update(url="https://example.com", protocolVersion="0.3.0")
    serve("plain", under="go")                                               # one signature serves all
    serve("plain-unsigned")
    serve("ed", under="js", alg="EdDSA")
    serve("rsa", under="python", alg="PS256")
    serve("own-key", under="go", head={"jwk": made["ES256"][1]})
    serve("renamed-key", under="go", head={"jku": base + "/one-key"})
    serve("pem", under="go", head={}, loose={"jku": base + "/pem"})
    serve("no-key", under="go", head={"jku": base + "/nowhere"})
    serve("both-versions", old, under="python")                              # two byte strings: python and js, go and .NET
    serve("both-versions-go", old, under="go")
    serve("extended", lambda c: c.update(supportsAuthenticatedExtendedCard=True, security=[{"k": ["a"]}]), under="js")   # three: python writes a member in
    serve("empty-optional", lambda c: c["skills"][0].update(examples=[]), under="go")           # two: go alone keeps it
    serve("empty-required", lambda c: c.update(description=""))              # .NET and go keep it
    serve("wrong-type", lambda c: c.update(version=1))
    serve("changed", under="go")
    pages["/cards/changed"] = pages["/cards/changed"].replace(b"Answers a probe", b"Answers a prober")
    serve("only-old", lambda c: (old(c), c.pop("supportedInterfaces")), under="go")
    serve("neither", lambda c: c.pop("supportedInterfaces"))
    serve("not-json", raw=b"<html>hello</html>")
    serve("list", raw=b"[]")
    serve("huge", raw=b" " * (1 << 20) + b"{}")
    pages["/moved"] = "/cards/plain-unsigned"
    pages["/loop"] = "/loop"
    urls += [base + "/moved", base + "/loop", base + "/missing", "http://10.0.0.1/card", "http://127.0.0.1:1/card", "file:///etc/passwd", "https://user@example.com/x"]
    items = [{"wellKnownURI": u, "name": "Secret name"} for u in urls + urls[:3]] + [{"name": "no address"}]
    for o in range(0, 200, 100):   # the registry pages by 100
        pages["/api?limit=100&offset=%d" % o] = json.dumps({"agents": items[o:o + 100], "total": len(items)}).encode()

    # a fixed list: three of the registry's addresses, one card it does not list, and an address with no card
    serve("listed-elsewhere", under="go")
    only = urls.pop()
    fixed = [urls[0], urls[1], urls[2], only, base + "/cards/gone"]
    pages["/lists/one.txt"] = "".join(u + "\n" for u in fixed).encode()
    entry = lambda name, path, sha=None: {"name": name, "url": base + path, "addresses": len(fixed), "date": "2026-12-21",
                                          "sha256": sha or hashlib.sha256(pages["/lists/one.txt"]).hexdigest(),
                                          "their_counts": {"from": "their table", "row": "2026-12-21", "counts": {"a2a_cards": 4, "a2a_signed": 2}}}
    lists = os.path.join(tempfile.mkdtemp(prefix="census-lists-"), "fixed_lists.json")
    with open(lists, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"lists": [entry("one", "/lists/one.txt"), entry("changed", "/lists/one.txt", "0" * 64), entry("away", "/lists/away.txt")]}, f)

    folder = os.path.join(tempfile.mkdtemp(prefix="census-test-"), "out")
    said = io.StringIO()
    foreseen = {}

    def stand_in(version, cards, show=3000):
        names = json.load(open(os.path.join(os.path.dirname(cards), "foreseen.json"), encoding="utf-8"))
        foreseen.update(names)
        results = []
        for n in sorted(names):
            card = json.load(open(os.path.join(cards, n + ".json"), encoding="utf-8"))["served_card"]
            r = {"id": n, "admitted": names[n][version]}
            if card["name"].endswith("wrong-type") and version == "python":
                r = {"id": n, "error": "ParseDict: Secret name"}
            if card["name"].endswith("empty-required") and version == "dotnet":
                r["admitted"] = not r["admitted"]   # an SDK that does not do what the function says
            results.append(r)
        return {"results": results}, 0, {"version": version, "repo": "r", "commit": "c" * 40, "measured_at": "now"}
    measure.ask = stand_in
    with contextlib.redirect_stdout(said):
        census.main(["fetch", folder, "--registry", base + "/api", "--lists", lists])
        census.main(["make", folder])
        codes = [census.main(["ask", folder, s]) for s in census.SDKS]
        code = census.main(["report", folder, "--out", os.path.join(folder, "counts.json")])
    text = said.getvalue()
    doc = json.load(open(os.path.join(folder, "counts.json"), encoding="utf-8"))
    a, b, s = doc["version_1_0"], doc["version_1_0_signed"], doc["signatures_as_served"]
    t("the steps end well", codes == [0, 0, 0, 0] and code == 0)
    t("every address once", doc["listed"] == len(urls))
    t("each address asked once, though it is on the registry and on the list (the registry's /moved leads to plain-unsigned too)",
      all(hits[u[len(base):]] == (2 if u.endswith("plain-unsigned") else 1) for u in fixed) and hits["/lists/one.txt"] == 2)
    t("the fetch was noted with the addresses of all the parts together", json.load(open(os.path.join(folder, census.FETCHED), encoding="utf-8"))["addresses"] == len(urls) + 2)
    one = doc["lists"]["one"]
    t("the fixed list is counted on its own", (one["listed"], one["fetched"], one["not_fetched"], one["kinds"].get("1.0")) == (5, 4, {"http 404": 1}, 4))
    t("the fixed list: what it is, and no address", {k: one[k] for k in ("date", "addresses")} == {"date": "2026-12-21", "addresses": 5}
      and one["sha256"] == hashlib.sha256(pages["/lists/one.txt"]).hexdigest() and "url" not in one)
    t("the fixed list beside its makers' counts", one["beside"]["theirs"]["counts"] == {"a2a_cards": 4, "a2a_signed": 2}
      and one["beside"]["here"]["answered_with_a_body"] == 4 and one["beside"]["here"]["carrying_signatures"] == 3)
    t("a list whose bytes are not the ones named is not counted, and says so", doc["lists"]["changed"] == dict(
        {k: v for k, v in entry("changed", "", "0" * 64).items() if k in ("date", "addresses", "sha256")}, not_counted="its bytes are not the ones named (sha256)"))
    t("a list that cannot be fetched is not counted, and says so", doc["lists"]["away"]["not_counted"] == "it could not be fetched: http 404")
    t("the summary has each list under its own heading, the uncounted ones too", "### The fixed list one (5 addresses, 2026-12-21, sha256 " in text
      and "### The fixed list changed\n\n**Not counted this week:** its bytes" in text and "| carrying signatures | 2 | 3 |" in text)
    t("no list's address leaves", "/lists/" not in text + json.dumps(doc) and "/cards/gone" not in text + json.dumps(doc))
    t("what was not fetched, by reason", doc["not_fetched"] == {"address": 4, "http 404": 1, "redirects": 1, "too big": 1})
    t("kinds", doc["kinds"] == {"0.3 only": 1, "1.0": 16, "neither": 1, "not one JSON object": 2, "signed, 0.3 only": 1, "signed, neither": 0, "signed, not one JSON object": 0})
    t("cards and signed cards", (a["cards"], b["cards"]) == (16, 12))
    t("byte strings among the four", b["byte_strings"] == {"1": 8, "2": 3, "3": 1})
    t("one signature serves all four", (a["one_signature_serves_all_four"], b["one_signature_serves_all_four"]) == (10, 8))
    t("in common form", (a["in_common_form"], b["in_common_form"], a["in_common_form_and_not_served_by_one"]) == (10, 8, 0))
    t("what --write gives in common form, and with --drop-undefined", [x[k] for x in (a, b) for k in (
        "written_in_common_form", "written_without_undefined_members", "written_with_security_only_under_its_0_3_name")] == [11, 13, 1, 9, 11, 1] and "`common_form.py --write` gives the card in common form | 11 | 9 |" in text)
    t("reasons", b["reasons"] == {"undefined": 3, "empty": 1} and a["reasons"]["type"] == 1)
    t("a key was found for all but one", s["cards_with_a_key"] == 11)
    t("the signatures as served", s["fit_under"] == {"python": 7, "js": 8, "go": 8, "dotnet": 7} and s["fit_under_all_four"] == 6 and s["fit_under_none"] == 1)
    t("answers that are not the function's are counted", doc["answers"]["cards_with_another_answer"] == 2 and doc["answers"]["of_them_with_a_wrong_type"] == 1)
    t("an SDK that cannot read a card, and one that admits no copy of it", (a["an_sdk_cannot_read_it"], a["an_sdk_admitted_no_copy"]) == (1, 1))
    t("nothing that names a card leaves", not any(x in text + json.dumps(doc) for x in ("Secret", "127.0.0.1:%d/cards" % server.server_port, "example.com")))
    t("few cards share these members, so none is named", doc["undefined_members_at_the_top_of_10_cards_or_more"] == {})
    t("the copies carry the test key's signature and nothing else of the card's own", all(
        json.load(open(os.path.join(folder, "cards", n + ".json"), encoding="utf-8"))["served_card"]["signatures"][0]["protected"] == mk.signer()(b"")["protected"] for n in foreseen))
    t("a report without --previous has no line on the week before", doc["changed_since"] is None)

    # the week before: one line on what moved
    old = json.loads(json.dumps(doc))
    old["fetched_at"] = "2026-12-21T22:41:07Z"
    old["version_1_0"]["cards"] -= 2
    old["version_1_0_signed"]["reasons"]["empty"] = 3
    old["sdks"]["go"]["commit"] = "d" * 40
    old["frame_sha256"] = "0" * 64
    old["lists"]["one"]["version_1_0"]["cards"] -= 1
    del old["version_1_0"]["written_in_common_form"]   # a report from before this was counted: not a count that moved
    prev = os.path.join(os.path.dirname(folder), "previous.json")
    census.save(prev, old)
    with contextlib.redirect_stdout(said):
        code = census.main(["report", folder, "--out", os.path.join(folder, "counts2.json"), "--previous", prev])
    line = json.load(open(os.path.join(folder, "counts2.json"), encoding="utf-8"))["changed_since"]
    t("the week's line names the counts that moved, the frame and the commit", code == 0 and line == (
        "since 2026-12-21: 2 counts changed: version_1_0.cards 14->16; version_1_0_signed.reasons.empty 3->1; "
        "another frame (SDK commits moved: go dddddddd->cccccccc)"))
    t("the week's line is in the summary", "**" + line + "**" in said.getvalue())
    line2 = json.load(open(os.path.join(folder, "counts2.json"), encoding="utf-8"))["lists"]["one"]["changed_since"]
    t("each fixed list has its own line, and the registry's counts are not in it", line2 == (
        "since 2026-12-21: 1 counts changed: version_1_0.cards 3->4; the same frame (SDK commits moved: go dddddddd->cccccccc)"))
    odd = json.loads(json.dumps(old))
    odd["sdks"]["python"]["commit"] = "<b>x</b>"
    odd["version_1_0"]["a name; with $(x)"] = 7
    odd["version_1_0"]["a_plain.name"] = 7
    census.save(prev, odd)
    line3 = census.since(prev, doc)
    t("of the week before, only plain names and hex commits leave", "$(x)" not in line3 and "<b>" not in line3
      and "a_plain.name 7->0" in line3 and "python ?->cccccccc" in line3)
    odd["fetched_at"] = "<img src=x> 2026"
    census.save(prev, odd)
    t("a week before whose date is not a date is not compared", census.since(prev, doc) == "no previous week to compare with")
    t("the week's line with nothing moved", census.since(os.path.join(folder, "counts.json"), doc) == "since %s: no count changed; the same frame" % doc["fetched_at"][:10])
    t("the week's line without a week before", census.since(os.path.join(folder, "none.json"), doc) == "no previous week to compare with")
    census.save(prev, {"what": "not a report"})
    t("the week's line when the week before is not a report", census.since(prev, doc) == "no previous week to compare with")
    t("still nothing that names a card leaves", not any(x in said.getvalue() + line for x in ("Secret", "/cards/", "example.com")))
    t("the fetch was noted, with no address", json.load(open(os.path.join(folder, census.FETCHED), encoding="utf-8")).keys() == {"at", "addresses"})

    # a week when the registry cannot be read: not counted, and not a failure
    pages["/bad?limit=100&offset=0"] = b"<html>maintenance</html>"
    for name, registry, why in (("gone", base + "/no-registry", "http 404"), ("bad", base + "/bad", "not the registry's list")):
        f2 = os.path.join(os.path.dirname(folder), name)
        out2 = io.StringIO()
        with contextlib.redirect_stdout(out2):
            codes = [census.main(["fetch", f2, "--registry", registry]), census.main(["make", f2])]
            codes += [census.main(["ask", f2, v]) for v in census.SDKS]
            codes.append(census.main(["report", f2, "--out", os.path.join(f2, "counts.json")]))
        t("registry %s: every step ends well" % why, codes == [0] * 7)
        t("registry %s: no counts are written, no card fetched" % why, not os.path.exists(os.path.join(f2, "counts.json"))
          and os.listdir(os.path.join(f2, "raw")) == [] and not os.path.exists(os.path.join(f2, census.FETCHED)))
        t("registry %s: the summary says it was not counted, and why" % why, "**Not counted this week:**" in out2.getvalue() and "(%s)" % why in out2.getvalue())

    # a week when the registry cannot be read, and a fixed list can: the list is counted
    f3 = os.path.join(os.path.dirname(folder), "list-only")
    out3 = io.StringIO()
    with contextlib.redirect_stdout(out3):
        codes = [census.main(["fetch", f3, "--registry", base + "/no-registry", "--lists", lists]), census.main(["make", f3])]
        codes += [census.main(["ask", f3, v]) for v in census.SDKS]
        codes.append(census.main(["report", f3, "--out", os.path.join(f3, "counts.json"), "--previous", os.path.join(folder, "counts.json")]))
    d3 = json.load(open(os.path.join(f3, "counts.json"), encoding="utf-8"))
    t("registry unread, list read: every step ends well, the list is counted and the registry is not", codes == [0] * 7
      and d3["registry_not_counted"] == "http 404" and "listed" not in d3 and d3["lists"]["one"]["fetched"] == 4 and d3["changed_since"] is None)
    t("registry unread, list read: the list is compared with the week before", d3["lists"]["one"]["changed_since"].endswith("no count changed; the same frame"))
    t("registry unread, list read: the summary says both", "**Not counted this week:** the registry could not be read" in out3.getvalue()
      and "### The fixed list one (5 addresses" in out3.getvalue())

    # a trial with a list of one's own asks that list only (on 30 December 2026 it asked the fixed lists as well)
    asked, real, local = [], census.fetch, census.LOCAL
    census.fetch, census.LOCAL = (lambda *a: asked.append(a[2:]) or 0), None
    try:
        for more in ([], ["--frame", "own.json"], ["--frame", "own.json", "--lists", "l.json"], ["--lists", "l.json"]):
            census.main(["fetch", "d"] + more)
    finally:
        census.fetch, census.LOCAL = real, local
    t("fetch: the fixed lists are asked by default, not beside a list of one's own unless they are named",
      asked == [(None, census.LISTS), ("own.json", None), ("own.json", "l.json"), (None, "l.json")])

    # once a week: what the artifacts API answered
    def api(*rows):
        path = os.path.join(os.path.dirname(folder), "api-%d.json" % len(os.listdir(os.path.dirname(folder))))
        census.save(path, {"total_count": len(rows), "artifacts": [
            {"name": "x", "created_at": r[2], "expired": r[3], "workflow_run": dict(
                {"id": r[0], "head_branch": r[1]}, **({"repository_id": 1, "head_repository_id": 1} if len(r) < 5 else r[4]))} for r in rows]})
        return path
    fork = {"repository_id": 1, "head_repository_id": 2}

    def week(fetched, counted, now="2026-12-28T22:41:00Z"):
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            code = census.main(["week", fetched, counted, "--now", now])
        d = dict(x.split("=", 1) for x in o.getvalue().splitlines())
        return code, d["fetch"], d["previous"], d["why"]
    none = api()
    t("no run before: fetch, nothing to compare", week(none, none)[:3] == (0, "yes", ""))
    t("a run last week: fetch, and compare with it", week(api((7, "main", "2026-12-21T22:58:00Z", False)), api((7, "main", "2026-12-21T23:30:00Z", False)))[:3] == (0, "yes", "7"))
    c = week(api((8, "main", "2026-12-26T01:00:00Z", False)), api((7, "main", "2026-12-21T23:30:00Z", False)))
    t("fetched by hand three days ago: no fetch, and the reason says until when", c[:3] == (0, "no", "7") and "run 8" in c[3] and "2027-01-01T01:00Z" in c[3])
    t("counts from before the marker existed also count as a fetch", week(none, api((5, "main", "2026-12-24T00:12:00Z", False)))[1] == "no")
    t("a run of this repository on another branch counts as a fetch and as last week's", week(api((9, "tsunagi/x", "2026-12-27T00:00:00Z", False)), api((9, "tsunagi/x", "2026-12-27T00:10:00Z", False)))[:3] == (0, "no", "9"))
    t("a fork's main: neither its marker nor its counts are believed", week(api((50, "main", "2026-12-27T00:00:00Z", False, fork)),
                                                                          api((51, "main", "2026-12-27T00:10:00Z", False, fork)))[:3] == (0, "yes", ""))
    t("a fork's counts are not last week's", week(none, api((7, "main", "2026-12-21T23:30:00Z", False), (52, "main", "2026-12-22T00:00:00Z", False, fork)))[:3] == (0, "yes", "7"))
    t("a run that does not say its repository is not believed", week(api((53, "main", "2026-12-27T00:00:00Z", False, {})), none)[:3] == (0, "yes", ""))
    t("six days and a minute: fetch", week(api((7, "main", "2026-12-22T22:40:00Z", False)), none)[1] == "yes")
    t("expired artifacts are left out", week(api((7, "main", "2026-12-27T00:00:00Z", True)), none)[1] == "yes")
    broken = os.path.join(os.path.dirname(folder), "broken.json")
    open(broken, "w", encoding="utf-8", newline="\n").write("{")
    t("an answer that cannot be read: no fetch, and not a failure", week(broken, none)[:2] == (0, "no"))
    server.shutdown()
    print("%s (%d failed)" % ("FAILED" if FAILED else "ALL PASS", len(FAILED)))
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
