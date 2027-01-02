"""Self-test for ai-catalog-trust-v0: both readers answer every case as the corpus expects, both give the same answers on
damaged cases, and each of the plausible wrong readers below is caught by at least one case. Run from the repository root:

    python3 tools/ai_catalog_trust/selftest.py
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_corpus  # noqa: E402
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "ai-catalog-trust-v0.json")
FAILS = 0
FETCH = 'body = served.get("https://%s/.well-known/did.json" % root_did_web(signer))'
# a plausible mistake: what it does, the place of reader.py it changes, and one case that has to catch it
WRONG = (
    ("the first of two equal names counts", '        need(len(out) == len(pairs), "a member stands twice")\n', '        out = dict(reversed(pairs))\n', "duplicate-last-counts"),
    ("the first of two equal names in the header counts", '        need(len(out) == len(pairs), "a member stands twice")\n', '        out = dict(reversed(pairs))\n', "typ-twice"),
    ("half a surrogate pair is replaced", 'need(not any(0xD800 <= ord(c) <= 0xDFFF for c in s), "half a surrogate pair")',
     's = s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")', "lone-surrogate"),
    ("a number too large becomes null", 'need(value - value == 0, "a number that is not a finite double")', 'if value - value != 0:\n        return "null"', "number-too-large"),
    ("numbers stay as Python prints them", "    return number(v)\n", "    return repr(v)\n", "numbers"),
    ("numbers lose their last digits", "value = float(x) if", 'value = float("%.15g" % x) if', "numbers-full-precision"),
    ("members are sorted by code point", 'k.encode("utf-16-be"))[1]', 'k)[1]', "utf16-key-order"),
    ("base64url may hold a line break", 'BASE64URL = re.compile(r"[A-Za-z0-9_-]+\\Z")', 'BASE64URL = re.compile(r"[A-Za-z0-9_-]+$")', "jws-newline"),
    ("times are compared as text", "need(issued < expires and now < expires", 'need(sig["expiresAt"] > "2026-12-27T00:00:00Z"', "offset-ahead"),
    ("the offset of a time is ignored", "- offset * 60", "", "offset-behind"),
    ("a fraction of a second is not a time", r"(\.\d+)?([Zz]", r"()([Zz]", "fraction"),
    ("only a capital T and Z are a time", "[Tt]", "T", "lowercase-t-z"),
    ("an hour may have one digit", r"[Tt](\d\d)", r"[Tt](\d\d?)", "issued-short-hour"),
    ("an empty expiresAt is no expiresAt", 'if "expiresAt" in sig:', 'if sig.get("expiresAt") != "" and "expiresAt" in sig:', "expires-empty"),
    ("a null expiresAt is no expiresAt", 'if "expiresAt" in sig:', 'if sig.get("expiresAt") is not None:', "expires-null"),
    ("a time without an offset is UTC", r"([Zz]|([+-])(\d\d):(\d\d))\Z", r"([Zz]?|([+-])(\d\d):(\d\d))\Z", "issued-no-offset"),
    ("an endorsement may end in this second", "now < expires", "now <= expires", "expires-now"),
    ("an endorsement issued in this second is too early", "need(issued <= now", "need(issued < now", "issued-now"),
    ("issuedAt is not looked at", 'need(issued <= now, "not yet issued")', "", "not-yet"),
    ("a time that cannot be read does not matter", 'expires = instant(text_member(sig, "expiresAt"))',
     'try:\n            expires = instant(text_member(sig, "expiresAt"))\n        except No:\n            expires = (float("inf"), "")', "expires-not-a-time"),
    ("SHA-1 is good enough", 'DIGEST = re.compile(r"(', 'DIGEST = re.compile(r"(sha1:[0-9a-f]{40}|', "sha1"),
    ("only SHA-256 is known", '|sha384:[0-9a-f]{96}|sha512:[0-9a-f]{128}', "", "sha512"),
    ("a DID may have a path, as did:web allows", FETCH, 'body = resolve(served, signer)', "did-path"),
    ("a DID may have a port, as did:web allows", FETCH, 'body = resolve(served, signer)', "did-port"),
    ("a DID may be of another method", FETCH, 'body = resolve(served, signer)', "did-key"),
    ("a DID may be an IP address", r"""and not re.search(r"(^|\.)(\d+|0x[0-9a-f]*)\Z", domain)""", "", "did-ip"),
    ("the case of a domain does not matter", "need(DOMAIN.match(domain)", "need(DOMAIN.match(domain.lower())", "did-capital"),
    ("the dot of the root does not matter", "need(DOMAIN.match(domain)", 'need(DOMAIN.match(domain.rstrip("."))', "did-root-dot"),
    ("the publisher is anything after urn:air:", 'len(parts) not in (4, 5) or "" in parts', "len(parts) < 3", "five-parts"),
    ("an identifier without a name is fine", "len(parts) not in (4, 5)", "len(parts) not in (3, 4, 5)", "no-name"),
    ("a kind is required", "len(parts) not in (4, 5)", "len(parts) != 5", "no-kind"),
    ("a parent domain may sign for its subdomain", 'return "publisher" if publisher_of(entry["identifier"]) == signer',
     'return "publisher" if (publisher_of(entry["identifier"]) or "").endswith(signer[len("did:web:"):])', "subdomain"),
    ("the case of the publisher does not matter", 'parts = identifier.split(":")', 'parts = identifier.lower().split(":")', "capital-publisher"),
    ("everyone who signs is the publisher", 'if publisher_of(entry["identifier"]) == signer else "contributor"', 'if True else "contributor"', "assessor"),
    ("a missing DID document is not a reason to refuse", 'need(body is not None, "the DID document cannot be fetched")',
     'body = body if body is not None else json.dumps(build.did_doc(signer))', "did-gone"),
    ("the id of the DID document is not looked at", 'and doc.get("id") == signer', "", "did-other-id"),
    ("ids in a DID document are always written in full", 'return signer + ref if isinstance(ref, str) and ref.startswith("#") else ref', "return ref", "did-relative"),
    ("a key only counts under verificationMethod", "for m in listed + inside if", "for m in listed if", "did-embedded"),
    ("any key in the document may sign", 'need(any(absolute(a) == kid for a in', 'need(True or any(absolute(a) == kid for a in', "key-listed-only"),
    ("a key that may authenticate may sign", 'doc.get("assertionMethod", [])', 'doc.get("assertionMethod", doc.get("authentication", []))', "key-authentication-only"),
    ("the first key with the id counts", "need(len(found) == 1,", "need(found,", "two-methods-one-id"),
    ("the controller is not looked at", 'need(found[0].get("controller") == signer, "somebody else controls the key")', "", "foreign-controller"),
    ("a published private key does not matter", 'and "d" not in k', "", "key-private"),
    ("the algorithm of a key is not looked at", 'k.get("alg", "ES256") == "ES256" and', "", "key-alg-es384"),
    ("the use of a key is not looked at", 'and k.get("use", "sig") == "sig"', "", "key-use-enc"),
    ("key_ops is not looked at", 'need("key_ops" not in k or', "need(True or", "key-ops-sign"),
    ("a key that says what it is for is refused", 'need("key_ops" not in k or', 'need("key_ops" not in k and "use" not in k or 0 and', "jwk-allows"),
    ("the profile is compared without its case", 'sig.get("profile") == PROFILE', 'str(sig.get("profile")).lower() == PROFILE', "profile-case"),
    ("an unknown profile falls back to did-web-v1", 'need(sig.get("profile") == PROFILE, "another profile")', "", "profile-unknown"),
    ("a payload inside the JWS is ignored", 'need(len(parts) == 3 and parts[1] == ""', "need(len(parts) == 3", "payload-attached"),
    ("alg is not looked at", 'header.get("alg") == "ES256" and', "", "alg-es384"),
    ("typ is not looked at", 'and header.get("typ") == TYP[kind]', "", "typ-catalog"),
    ("a missing typ is fine", 'header.get("typ") == TYP[kind]', 'header.get("typ", TYP[kind]) == TYP[kind]', "typ-missing"),
    ("typ may have application/ in front", 'header.get("typ") == TYP[kind]', 'str(header.get("typ")).removeprefix("application/") == TYP[kind]', "typ-prefixed"),
    ("b64 is ignored", '("b64", "crit",', '("crit",', "b64-true"),
    ("crit is ignored", '("b64", "crit",', '("b64",', "crit-unknown"),
    ("a key in the header is ignored", '"jku", "jwk",', '"jku",', "header-jwk"),
    ("a key set in the header is ignored", '"jku", "jwk",', '"jwk",', "header-jku"),
    ("every header parameter it does not know is refused", '        need(name not in header, name + " in the header")',
     '        need(set(header) <= {"alg", "kid", "typ"}, "more")', "header-extra"),
    ("the kid may be only a fragment", 'kid = header.get("kid")', 'kid = header.get("kid")\n    kid = signer + kid if str(kid).startswith("#") else kid', "kid-relative"),
    ("a fragment may be empty", "and len(kid) > len(signer) + 1", "", "kid-empty-fragment"),
    ("a kid of the same host will do", 'kid.startswith(signer + "#") and len(kid) > len(signer) + 1 and "#" not in kid[len(signer) + 1:]',
     'kid.startswith(signer) and "#" in kid', "kid-with-path"),
    ("additionalSignatures is part of what is signed", 'if k != "additionalSignatures"}', "}", "additional-signatures"),
    ("only known members are part of what is signed", 'if k != "additionalSignatures"}',
     'if k in ("contributor", "subject", "signature", "attestations", "provenance", "trustSchema", "extensions", "specVersion", "host", "entries")}', "unknown-member-added"),
    ("names further down are left out as well", "canonical(payload).encode", "canonical(strip(payload)).encode", "nested-names-stay"),
    ("the manifest is signed as it is written", "canonical(payload).encode", "json.dumps(payload, indent=1).encode", "written-differently"),
    ("the 64 bytes may also be DER", 'need(len(raw) == 64, "not 64 bytes")\n', 'raw = raw if len(raw) == 64 else undo(raw)\n', "der-signature"),
    ("a large s is refused", 'need(len(raw) == 64, "not 64 bytes")', 'need(len(raw) == 64 and raw[32] < 0x80, "large s")', "high-s"),
    ("the signature is not checked", "raise No(\"the signature does not verify\") from e", "pass", "claim-changed"),
    ("the signer is not compared with the contributor", 'need(signer == m.get("contributor"), "signed by somebody else than the contributor")', "", "signer-not-contributor"),
    ("a manifest without a subject endorses the entry", 'subject = obj_member(m, "subject")', 'subject = m.get("subject") or {k: entry[k] for k in ("identifier", "type", "digest")}', "no-subject"),
    ("the case of a type does not matter", "need(text_member(subject, name) == text_member(entry, name)", "need(text_member(subject, name).lower() == text_member(entry, name).lower()", "type-case"),
    ("an entry without a type has nothing to compare", 'need(text_member(subject, name) == text_member(entry, name)', 'need(name not in entry or text_member(subject, name) == text_member(entry, name)', "entry-no-type"),
    ("the identifier is not compared", 'for name in ("identifier", "type"):', 'for name in ("type",):', "identifier-differs"),
    ("the version is not compared", 'for name in ("version", "digest"):', 'for name in ("digest",):', "version-differs"),
    ("a version on one side only does not matter", 'need(text_member(subject, name, False) == text_member(entry, name, False)',
     'need(name == "version" and (name not in subject or name not in entry) or text_member(subject, name, False) == text_member(entry, name, False)', "version-entry-only"),
    ("an empty version is no version", 'need(text_member(subject, name, False) == text_member(entry, name, False)',
     'need((subject.get(name) or "") == (entry.get(name) or "")', "version-empty"),
    ("a digest on one side only does not matter when the URL holds", 'need(text_member(subject, name, False) == text_member(entry, name, False)',
     'need(name == "digest" and "url" in subject and not (name in subject and name in entry) or text_member(subject, name, False) == text_member(entry, name, False)', "digest-entry-only"),
    ("a digest is always required", 'need("digest" in subject or "url" in subject, "bound to nothing")', 'need("digest" in subject, "bound to nothing")', "url-only"),
    ("the bound URL is not compared when there is a digest", 'if "url" in subject:', 'if "url" in subject and "digest" not in subject:', "url-differs"),
    ("a bound URL is read, not compared", 'subject["url"] == entry.get("url")', 'subject["url"].replace(":443/", "/") == entry.get("url")', "url-spelled-differently"),
    ("a bound URL need not be https", 'text_member(subject, "url").startswith("https://") and', "", "url-not-https"),
    ("nothing has to be bound", 'need("digest" in subject or "url" in subject, "bound to nothing")', "", "nothing-bound"),
    ("the artifact is not looked at", '    if "digest" in subject:\n        artifact_holds(entry, served)\n', "", "bytes-swapped"),
    ("the artifact is fetched although nothing is bound to its content", '    if "digest" in subject:\n        artifact_holds(entry, served)\n',
     '    need("url" not in entry or entry["url"] in served, "gone")\n    if "digest" in subject:\n        artifact_holds(entry, served)\n', "url-only-unfetched"),
    ("a URL that holds excuses the digest", '    if "digest" in subject:\n        artifact_holds', '    if "url" not in subject:\n        artifact_holds', "bytes-swapped-url-holds"),
    ("an artifact that cannot be fetched is not a problem", 'need(body is not None, "the artifact cannot be fetched")', 'if body is None:\n            return', "artifact-gone"),
    ("inline data is hashed as it is written", 'canonical(entry["data"]).encode("utf-8")', 'json.dumps(entry["data"]).encode("utf-8")', "inline-data"),
    ("one bad manifest spoils the entry", '            words.append("none")', '            return {"manifests": ["none"] * len(entry["trustManifests"])}', "one-bad-one-good"),
    ("an extension that does not match spoils the endorsement", '    return {"manifests": words, "extensions": found}',
     '    return {"manifests": ["none"] if "failed" in found.values() else words, "extensions": found}', "ext-changed"),
    ("an extension counts although the manifest does not", 'if words[0] == "none":', "if False:", "ext-expired"),
    ("a null extension is missing", 'need(name in present,', "need(present.get(name) is not None,", "ext-null"),
    ("a missing extension was not selected", 'need(name in present, "the entry does not have it")', 'if name not in present:\n            return "not_selected"', "ext-missing"),
    ("the case of an extension's name does not matter", "    if name not in chosen:", "    chosen = {k.lower(): v for k, v in chosen.items()}\n    name = name.lower()\n    if name not in chosen:", "ext-key-case"),
    ("names inside an extension are left out before hashing", "canonical(present[name]).encode", "canonical(strip(present[name])).encode", "ext-nested-names"),
    ("the operator is not compared", 'need(obj_member(catalog, "host").get("identifier") == signer,', 'need(obj_member(catalog, "host"),', "cat-other-host"),
    ("a catalog need not say who operates it", '.get("identifier") == signer,', '.get("identifier", signer) == signer,', "cat-no-host-identifier"),
    ("the case of the operator does not matter", '.get("identifier") == signer,', '.get("identifier", "").lower() == signer,', "cat-host-case"),
)


def strip(v):
    """v without members named jws or additionalSignatures at any depth: one of the wrong readers does this."""
    if isinstance(v, dict):
        return {k: strip(x) for k, x in v.items() if k not in ("jws", "additionalSignatures")}
    return [strip(x) for x in v] if isinstance(v, list) else v


def resolve(served, did):
    """What a resolver of did:web in general, and of did:key, returns for did."""
    if did.startswith("did:key:"):
        k = build_corpus.key(build_corpus.PUB)
        return json.dumps(build_corpus.did_doc(did, [build_corpus.method(did, build_corpus.jwk(k), ident=did + "#" + did[8:])],
                                               assertionMethod=[did + "#" + did[8:]]))
    host, *path = did[len("did:web:"):].split(":")
    return served.get("https://%s/%s/did.json" % (host.replace("%3A", ":"), "/".join(path) or ".well-known"))


def undo(der):
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    r, s = decode_dss_signature(der)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def wrong(old, new):
    """reader.py's read with one place changed."""
    with open(os.path.join(HERE, "reader.py"), encoding="utf-8") as f:
        src = f.read()
    if src.count(old) != 1:
        raise ValueError("reader.py holds this %d times: %s" % (src.count(old), old))
    space = {"__name__": "wrong", "strip": strip, "undo": undo, "resolve": resolve, "build": build_corpus}
    exec(compile(src.replace(old, new), "wrong reader", "exec"), space)   # our own file, one place changed
    return space["read"]


def answer(read, case):
    try:
        return read(copy.deepcopy(case))
    except Exception:
        return "error"


def same(a, b):
    """Whether two answers say the same: a refused document lets no manifest count."""
    def plain(x, n):
        return {"manifests": ["none"] * n} if x == {"manifests": "refused"} else x
    n = max(len(x["manifests"]) if isinstance(x, dict) and isinstance(x.get("manifests"), list) else 1 for x in (a, b))
    return plain(a, n) == plain(b, n)


def javascript(batch):
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            json.dump(batch, f)
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            print(r.stderr[-2000:])
            return {}
        with open(dst, encoding="utf-8") as f:
            return json.load(f)


def damaged(cases, rnd):
    """A case with one to three members of its catalog or of a DID document replaced, dropped or taken from another case, or
    with a few characters of a signature, a time or a digest changed. Half of the manifests are then signed again."""
    c = copy.deepcopy(rnd.choice(cases))
    try:
        cat = reader.parse(c["catalog"])
    except reader.No:
        return None
    junk = (None, True, 0, 1.5, "", "x", "none", [], {}, "ES256", build_corpus.PUB, build_corpus.ASSESSOR, build_corpus.IDENT,
            build_corpus.URL, build_corpus.TYPE, "did-web-v1", "2026-12-27T00:00:00Z", "2026-12-27T00:00:01Z", "2026-12-26T23:59:60Z",
            "2026-12-27T09:00:00+09:00", "2026-12-26t19:00:00.000-05:00", build_corpus.sha("x"), build_corpus.sha(build_corpus.ARTIFACT))
    docs = {u: json.loads(b) for u, b in c["served"].items() if u.endswith("did.json") and b.startswith("{")}

    def places(v, out):
        for k in (list(v) if isinstance(v, dict) else range(len(v)) if isinstance(v, list) else ()):
            out.append((v, k))
            places(v[k], out)
        return out
    entry = cat["entries"][0]
    for _ in range(rnd.randint(1, 3)):
        spots = places(entry, []) * 2 + places(docs, []) + [(cat, k) for k in cat if k != "entries"]
        where, k = rnd.choice([s for s in spots if s[1] != "trustManifests" and not (s[0] is docs)])
        what = rnd.random()
        if what < 0.2 and isinstance(where, dict):
            del where[k]
        elif what < 0.6 and isinstance(where[k], str) and where[k]:
            i = rnd.randrange(len(where[k]))
            where[k] = where[k][:i] + rnd.choice(("", ".", "A", "z", "0", "#", ":", "\n", "=", where[k][i].swapcase())) + where[k][i + rnd.randint(0, 1):]
        elif where is not entry or k not in ("identifier", "type"):
            where[k] = copy.deepcopy(rnd.choice(junk))
    entry.setdefault("trustManifests", [])
    for i, m in enumerate(entry["trustManifests"]):
        who = m.get("contributor") if isinstance(m, dict) else None
        if rnd.random() < 0.5 and isinstance(m, dict) and isinstance(m.get("signature"), dict) and isinstance(who, str):
            try:
                entry["trustManifests"][i] = resigned(m, who)
            except (UnicodeEncodeError, OverflowError):   # half a surrogate pair or 1e400 cannot be signed
                pass
    c["catalog"] = json.dumps(cat)
    c["served"].update({u: json.dumps(d) for u, d in docs.items()})
    if not all(isinstance(m, dict) for m in entry["trustManifests"]) or not entry["trustManifests"]:
        return None
    if c["group"] == "extensions" and not isinstance(entry["trustManifests"][0].get("subject"), dict):
        return None
    return c


def resigned(m, who):
    m = copy.deepcopy(m)
    m["signature"].pop("jws", None)
    m["signature"]["jws"] = build_corpus.jws(build_corpus.jcs(build_corpus.payload_of(m)), who, build_corpus.MANIFEST_TYP)
    return m


def main():
    with open(CORPUS, encoding="utf-8") as f:
        corpus = json.load(f)
    t("the corpus on disk is what build_corpus.py builds", json.loads(json.dumps(build_corpus.build())) == corpus)
    cases = {c["id"]: c for c in corpus["cases"]}
    batch = [{"name": k, "case": {x: c[x] for x in c if x not in ("expected", "note", "section", "id")}} for k, c in cases.items()]
    asked = {b["name"]: b["case"] for b in batch}
    js = javascript(batch)
    for name, got in (("Python", {k: answer(reader.read, c) for k, c in asked.items()}), ("JavaScript", js)):
        off = [k for k, c in cases.items() if k not in got or got[k] == "error" or not same(got[k], c["expected"])]
        t("the %s reader answers all %d cases as expected%s" % (name, len(cases), " but " + ", ".join(off) if off else ""), not off)

    caught = set()
    for what, old, new, witness in WRONG:
        read = wrong(old, new)
        off = [k for k, c in asked.items() if answer(read, c) == "error" or not same(answer(read, c), cases[k]["expected"])]
        caught.update(off if len(off) == 1 else ())
        t("caught by %s%s: %s" % (witness, " and %d more" % (len(off) - 1) if len(off) > 1 else "", what), witness in off)

    rnd = random.Random(20261227)
    bad = [x for x in (damaged(list(asked.values()), rnd) for _ in range(4000)) if x]
    js = javascript([{"name": str(i), "case": c} for i, c in enumerate(bad)])
    py = {str(i): answer(reader.read, c) for i, c in enumerate(bad)}
    off = [i for i in py if i not in js or py[i] == "error" or not same(py[i], js[i])]
    counts = sum(1 for a in py.values() if a != "error" and set(a.get("manifests", [])) & {"publisher", "contributor"})
    t("both readers give the same answer on %d damaged cases, %d of which still hold a manifest that counts" % (len(bad), counts), not off and counts > 200)
    for i in off[:3]:
        print("   ", py[i], js.get(i), bad[int(i)]["catalog"][:3000])
    print("%d wrong readers, %d failures" % (len(WRONG), FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
