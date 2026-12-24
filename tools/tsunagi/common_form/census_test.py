#!/usr/bin/env python3
"""census.py on a small registry made here, served from this machine, with stand-ins for the SDKs. Offline; no SDK runs.
Needs the Python package cryptography."""
import base64
import contextlib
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
    pages = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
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
    serve("extended", lambda c: c.update(supportsAuthenticatedExtendedCard=True), under="js")   # three: python writes a member in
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

    folder = os.path.join(tempfile.mkdtemp(prefix="census-test-"), "out")
    said = io.StringIO()
    foreseen = {}

    def stand_in(version, cards, show=3000):
        names = json.load(open(os.path.join(os.path.dirname(cards), "foreseen.json")))
        foreseen.update(names)
        results = []
        for n in sorted(names):
            card = json.load(open(os.path.join(cards, n + ".json")))["served_card"]
            r = {"id": n, "admitted": names[n][version]}
            if card["name"].endswith("wrong-type") and version == "python":
                r = {"id": n, "error": "ParseDict: Secret name"}
            if card["name"].endswith("empty-required") and version == "dotnet":
                r["admitted"] = not r["admitted"]   # an SDK that does not do what the function says
            results.append(r)
        return {"results": results}, 0, {"version": version, "repo": "r", "commit": "c" * 40, "measured_at": "now"}
    measure.ask = stand_in
    with contextlib.redirect_stdout(said):
        census.main(["fetch", folder, "--registry", base + "/api"])
        census.main(["make", folder])
        codes = [census.main(["ask", folder, s]) for s in census.SDKS]
        code = census.main(["report", folder, "--out", os.path.join(folder, "counts.json")])
    text = said.getvalue()
    doc = json.load(open(os.path.join(folder, "counts.json")))
    a, b, s = doc["version_1_0"], doc["version_1_0_signed"], doc["signatures_as_served"]
    t("the steps end well", codes == [0, 0, 0, 0] and code == 0)
    t("every address once", doc["listed"] == len(urls))
    t("what was not fetched, by reason", doc["not_fetched"] == {"address": 4, "http 404": 1, "redirects": 1, "too big": 1})
    t("kinds", doc["kinds"] == {"0.3 only": 1, "1.0": 16, "neither": 1, "not one JSON object": 2, "signed, 0.3 only": 1, "signed, neither": 0, "signed, not one JSON object": 0})
    t("cards and signed cards", (a["cards"], b["cards"]) == (16, 12))
    t("byte strings among the four", b["byte_strings"] == {"1": 8, "2": 3, "3": 1})
    t("one signature serves all four", (a["one_signature_serves_all_four"], b["one_signature_serves_all_four"]) == (10, 8))
    t("in common form", (a["in_common_form"], b["in_common_form"], a["in_common_form_and_not_served_by_one"]) == (10, 8, 0))
    t("reasons", b["reasons"] == {"undefined": 3, "empty": 1} and a["reasons"]["type"] == 1)
    t("a key was found for all but one", s["cards_with_a_key"] == 11)
    t("the signatures as served", s["fit_under"] == {"python": 7, "js": 8, "go": 8, "dotnet": 7} and s["fit_under_all_four"] == 6 and s["fit_under_none"] == 1)
    t("answers that are not the function's are counted", doc["answers"]["cards_with_another_answer"] == 2 and doc["answers"]["of_them_with_a_wrong_type"] == 1)
    t("an SDK that cannot read a card, and one that admits no copy of it", (a["an_sdk_cannot_read_it"], a["an_sdk_admitted_no_copy"]) == (1, 1))
    t("nothing that names a card leaves", not any(x in text + json.dumps(doc) for x in ("Secret", "127.0.0.1:%d/cards" % server.server_port, "example.com")))
    t("few cards share these members, so none is named", doc["undefined_members_at_the_top_of_10_cards_or_more"] == {})
    t("the copies carry the test key's signature and nothing else of the card's own", all(
        json.load(open(os.path.join(folder, "cards", n + ".json")))["served_card"]["signatures"][0]["protected"] == mk.signer()(b"")["protected"] for n in foreseen))
    server.shutdown()
    print("%s (%d failed)" % ("FAILED" if FAILED else "ALL PASS", len(FAILED)))
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
