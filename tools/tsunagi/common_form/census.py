#!/usr/bin/env python3
"""Real Agent Cards: how many could carry one signature that all four official SDKs accept?

    census.py fetch DIR [--registry URL] [--frame FILE]   every card a public registry lists (or the URLs in FILE), once
    census.py make DIR                                    each 1.0 card signed again with the public test key
    census.py ask DIR VERSION                             what that SDK's own verifier says of those copies
    census.py report DIR [--out FILE]                     counts, and nothing else

The published test vectors and make_cards.py use cards made for the purpose. This asks the same question of cards that
people serve. For every card with a supportedInterfaces list, the functions in readings.py give the bytes each SDK would
have signed. One copy of the card is made per distinct byte string, its own signatures taken off and one by the published
test key put on, and the SDKs are asked about every copy, called as measure.py calls them. Where every SDK admits one copy
and no copy is admitted by all four, no single signature on that card can be, whoever holds the key. The signatures the
cards came with are checked too, against the bytes of each reading, with the key their header names.

Only counts leave this program: no name, no address, no card. DIR stays on the machine that ran it. A key is fetched to see
whether the bytes fit; nothing here says whose key it is, or whether a card is true. Each address is asked at most twice,
over the network's public addresses only. Needs the Python package cryptography; ask also needs what measure.py needs.
"""
import argparse
import base64
import collections
import concurrent.futures
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common_form as cf      # noqa: E402
import make_cards as mk       # noqa: E402
import measure                # noqa: E402
import readings               # noqa: E402

REGISTRY = "https://a2aregistry.org/api/agents"
SDKS = ("python", "js", "go", "dotnet")
AGENT = "tsunagi-card-census (+https://github.com/ogasurfproject-jpg/tsunagi/tree/main/tools/tsunagi/common_form)"
LOCAL = os.environ.get("CENSUS_TEST_HOST")   # the test's own server; never set in the workflow
MAX_CARDS = 5000


# ---- the network ----------------------------------------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_OPEN = urllib.request.build_opener(_NoRedirect)
_BUSY = collections.defaultdict(lambda: threading.Semaphore(2))   # at most two at a time to one host


def public(url):
    """https (or http) to an address on the public internet."""
    u = urllib.parse.urlsplit(url)
    if LOCAL and u.netloc == LOCAL:
        return True
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.port not in (None, 80, 443, 8080, 8443):
        return False
    try:
        found = {a[4][0] for a in socket.getaddrinfo(u.hostname, None)}
    except (OSError, UnicodeError):
        return False
    return bool(found) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found)


def get(url, cap=cf.MAX_BYTES):
    """(the body, "") or (None, why in one word)"""
    why = "address"
    for _ in range(4):   # the address itself and up to three redirects
        try:
            if not public(url):
                return None, "address"
            host = urllib.parse.urlsplit(url).netloc
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json", "A2A-Version": "1.0"})
            with _BUSY[host], _OPEN.open(req, timeout=20) as r:
                body = r.read(cap + 1)
            return (body, "") if len(body) <= cap else (None, "too big")
        except urllib.error.HTTPError as e:
            where = e.headers.get("Location")
            if e.code not in (301, 302, 303, 307, 308) or not where:
                return None, "http %d" % e.code
            url, why = urllib.parse.urljoin(url, where), "redirects"
        except (OSError, ValueError, http.client.HTTPException) as e:
            return None, "timeout" if "timed out" in str(e) else "network"
    return None, why


def twice(url):
    body, why = get(url)
    if body is None and why in ("timeout", "network", "http 429", "http 502", "http 503", "http 504"):
        time.sleep(5)
        body, why = get(url)
    return body, why


def listed(registry):
    out, offset = [], 0
    while len(out) < MAX_CARDS:
        body, why = twice("%s?limit=100&offset=%d" % (registry, offset))
        if body is None:
            raise SystemExit("the registry did not answer: " + why)
        page = json.loads(body)
        agents = page.get("agents") or []
        out += [a["wellKnownURI"] for a in agents if isinstance(a.get("wellKnownURI"), str)]
        offset += 100
        if not agents or offset >= page.get("total", 0):
            break
    return sorted(set(out))


# ---- the cards ------------------------------------------------------------------------------------------------------
def value(raw):
    """The card as a plain JSON value, or None when it is not one JSON object in UTF-8."""
    try:
        cf.read(raw)
        return json.loads(raw)
    except (ValueError, RecursionError):
        return None


def version_1(v):
    return isinstance(v.get("supportedInterfaces"), list) and bool(v["supportedInterfaces"])


def entries(v):
    s = v.get("signatures")
    return [x for x in s if isinstance(x, dict)] if isinstance(s, list) else []


def forms(v):
    """{SDK: the bytes a signature covers there, or None}"""
    def canonical(x):
        try:
            return mk.canonical(x)
        except (ValueError, OverflowError):   # not a number JSON readers agree on, or half a surrogate pair
            return None
    return {s: readings.signed_bytes(readings.SDKS[s], v, canonical) for s in SDKS}


def header(entry):
    try:
        text = entry["protected"]
        h = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
        return h if isinstance(h, dict) else {}
    except (KeyError, TypeError, ValueError):
        return {}


def key_addresses(card_url, entry):
    h, loose = header(entry), entry.get("header") if isinstance(entry.get("header"), dict) else {}
    named = [x.get("jku") for x in (h, loose) if isinstance(x.get("jku"), str)]
    return named or [urllib.parse.urljoin(card_url, "/.well-known/jwks.json")]


# ---- signatures the cards came with ---------------------------------------------------------------------------------
def b64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def public_keys(h, sets):
    """The keys a header may mean: its own jwk, the one with its kid, or the only one there is."""
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    found = [h["jwk"]] if isinstance(h.get("jwk"), dict) else []
    for s in sets:
        if not isinstance(s, dict):
            continue
        keys = [k for k in s["keys"] if isinstance(k, dict)] if isinstance(s.get("keys"), list) else [s] if "kty" in s else []
        found += [k for k in keys if k.get("kid") == h.get("kid")] or (keys if len(keys) == 1 else [])
        if isinstance(h.get("kid"), str) and isinstance(s.get(h["kid"]), str):   # {kid: PEM}, as an SDK sample serves it
            found.append(s[h["kid"]])
    out, n = [], lambda x: int.from_bytes(b64(x), "big")
    for k in found:
        try:
            if isinstance(k, str):
                out.append(load_pem_public_key(k.encode()))
            elif k["kty"] == "EC":
                curve = {"P-256": ec.SECP256R1, "P-384": ec.SECP384R1, "P-521": ec.SECP521R1, "secp256k1": ec.SECP256K1}[k["crv"]]
                out.append(ec.EllipticCurvePublicNumbers(n(k["x"]), n(k["y"]), curve()).public_key())
            elif k["kty"] == "OKP" and k["crv"] == "Ed25519":
                out.append(ed25519.Ed25519PublicKey.from_public_bytes(b64(k["x"])))
            elif k["kty"] == "RSA":
                out.append(rsa.RSAPublicNumbers(n(k["e"]), n(k["n"])).public_key())
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def fits(key, alg, signed, signature):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    sha = {"256": hashes.SHA256, "384": hashes.SHA384, "512": hashes.SHA512}.get(str(alg)[2:5])
    try:
        if isinstance(key, ed25519.Ed25519PublicKey) and alg in ("EdDSA", "Ed25519"):
            key.verify(signature, signed)
        elif isinstance(key, ec.EllipticCurvePublicKey) and str(alg)[:2] == "ES" and sha:
            half = len(signature) // 2
            if half != (key.curve.key_size + 7) // 8 or len(signature) % 2:
                return False
            key.verify(encode_dss_signature(int.from_bytes(signature[:half], "big"), int.from_bytes(signature[half:], "big")), signed, ec.ECDSA(sha()))
        elif isinstance(key, rsa.RSAPublicKey) and str(alg)[:2] in ("RS", "PS") and sha:
            pad = padding.PKCS1v15() if alg[0] == "R" else padding.PSS(padding.MGF1(sha()), sha().digest_size)
            key.verify(signature, signed, pad, sha())
        else:
            return False
        return True
    except (InvalidSignature, ValueError):
        return False


def as_served(v, sets, covered):
    """(was a key found, the SDKs under whose bytes some signature of the card fits)"""
    had_key, good = False, set()
    for e in entries(v):
        h = header(e)
        keys = public_keys(h, sets)
        had_key |= bool(keys)
        try:
            signature = b64(e["signature"])
        except (KeyError, TypeError, ValueError):
            continue
        for s, payload in covered.items():
            if payload is not None and s not in good:
                signed = ("%s.%s" % (e["protected"], base64.urlsafe_b64encode(payload).rstrip(b"=").decode())).encode()
                if any(fits(k, h.get("alg"), signed, signature) for k in keys):
                    good.add(s)
    return had_key, good


# ---- the four steps -------------------------------------------------------------------------------------------------
def save(path, v):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(v, f, ensure_ascii=True, indent=1)
        f.write("\n")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fetch(folder, registry, frame):
    os.makedirs(os.path.join(folder, "raw"))
    if frame:
        with open(frame, encoding="utf-8") as f:
            urls = sorted({x.strip() for x in f if x.strip()})[:MAX_CARDS]
    else:
        urls = listed(registry)
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        got = list(pool.map(twice, urls))
    index, wanted = [], set()
    for i, (url, (body, why)) in enumerate(zip(urls, got)):
        if body is not None:
            with open(os.path.join(folder, "raw", "%05d" % i), "wb") as f:
                f.write(body)
            v = value(body)
            if v is not None and version_1(v):
                wanted |= {a for e in entries(v) for a in key_addresses(url, e)}
        index.append({"n": i, "url": url, "why": why, "sha256": hashlib.sha256(body).hexdigest() if body is not None else None})
    wanted = sorted(wanted)
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        keys = {}
        for a, (body, _) in zip(wanted, pool.map(twice, wanted)):
            try:
                keys[a] = json.loads(body) if body is not None else None
            except (ValueError, RecursionError):
                keys[a] = None
    save(os.path.join(folder, "index.json"), {"at": at, "from": "a list of addresses" if frame else registry, "cards": index})
    save(os.path.join(folder, "keys.json"), keys)
    print("%d addresses, %d answered with a body, %d key sets asked for" % (len(urls), sum(b is not None for b, _ in got), len(wanted)))


def cards_of(folder):
    """(n, url, raw, the card or None) for every address that answered"""
    for c in load(os.path.join(folder, "index.json"))["cards"]:
        if c["sha256"]:
            with open(os.path.join(folder, "raw", "%05d" % c["n"]), "rb") as f:
                raw = f.read()
            yield c["n"], c["url"], raw, value(raw)


def make(folder):
    sign, copies = mk.signer(), {}
    out = os.path.join(folder, "cards")
    os.makedirs(out)
    for n, _, raw, v in cards_of(folder):
        if v is None or not version_1(v):
            continue
        covered = forms(v)
        for k, payload in enumerate(sorted({x for x in covered.values() if x is not None})):
            name = "N%05d-%d" % (n, k)
            card = dict({a: b for a, b in v.items() if a != "signatures"}, signatures=[sign(payload)])
            copies[name] = {s: x == payload for s, x in covered.items()}
            with open(os.path.join(out, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
                f.write('{"id":"%s","served_card":%s}' % (name, json.dumps(card, ensure_ascii=True)))
    save(os.path.join(folder, "foreseen.json"), copies)
    print("%d copies of %d cards" % (len(copies), len({x[:6] for x in copies})))


def ask(folder, version):
    names = load(os.path.join(folder, "foreseen.json"))
    report, code, where = measure.ask(version, os.path.join(os.path.abspath(folder), "cards"), show=0)
    said = {}
    for r in (report or {}).get("results") or []:
        said[r["id"]] = "?" if r["id"] in said or r.get("error") or not isinstance(r.get("admitted"), bool) else "ny"[r["admitted"]]
    save(os.path.join(folder, "answers_%s.json" % version), dict(where or {"version": version}, answers={n: said.get(n, "-") for n in names}))
    count = collections.Counter(said.get(n, "-") for n in names)
    print("%s: %d admitted, %d refused, %d the SDK could not read, %d without an answer" % (version, *(count[k] for k in "yn?-")))
    return 1 if report is None or count["-"] else 0


def tally(folder):
    index = load(os.path.join(folder, "index.json"))
    keys, foreseen = load(os.path.join(folder, "keys.json")), load(os.path.join(folder, "foreseen.json"))
    answers = {s: load(os.path.join(folder, "answers_%s.json" % s)) for s in SDKS}
    copies = collections.defaultdict(list)
    for name in foreseen:
        copies[int(name[1:6])].append(name)
    members, rows, seen = collections.Counter(), [], collections.Counter()
    for n, url, raw, v in cards_of(folder):
        kind = "not one JSON object" if v is None else "1.0" if version_1(v) else "0.3 only" if isinstance(v.get("url"), str) else "neither"
        seen[kind] += 1
        if kind != "1.0":
            seen["signed, " + kind] += bool(v and entries(v))
            continue
        found = cf.findings(raw)
        said = [{s: answers[s]["answers"].get(c, "-") for s in SDKS} for c in copies[n]]
        row = {"signed": bool(entries(v)), "reasons": sorted({w for _, w in found}), "forms": len(copies[n]),
               "one": any(all(x[s] == "y" for s in SDKS) for x in said),
               "unread": sorted({s for x in said for s in SDKS if x[s] in "?-"}),
               "missing": [s for s in SDKS if not any(x[s] == "y" for x in said)],
               "off": sum(("y" if foreseen[c][s] else "n") != x[s] for c, x in zip(copies[n], said) for s in SDKS)}
        members.update({p.split("/")[1] for p, w in found if w == "undefined" and p.count("/") == 1})
        if row["signed"]:
            sets = [keys.get(a) for a in sorted({a for e in entries(v) for a in key_addresses(url, e)})]
            row["key"], good = as_served(v, sets, forms(v))
            row["fits"] = [s for s in SDKS if s in good]
        rows.append(row)
    return index, answers, members, rows, seen


def share(rows):
    c = lambda f: sum(1 for r in rows if f(r))
    small = {"undefined", "empty", "default"}
    return {"cards": len(rows), "one_signature_serves_all_four": c(lambda r: r["one"]), "in_common_form": c(lambda r: not r["reasons"]),
            "in_common_form_and_not_served_by_one": c(lambda r: not r["reasons"] and not r["one"]),
            "byte_strings": {str(k): c(lambda r: r["forms"] == k) for k in range(0, 5) if c(lambda r: r["forms"] == k)},
            "an_sdk_cannot_read_it": c(lambda r: bool(r["unread"])), "an_sdk_admitted_no_copy": c(lambda r: bool(r["missing"])),
            "reasons": {w: c(lambda r: w in r["reasons"]) for w in cf.SAY if c(lambda r: w in r["reasons"])},
            "only_undefined_members": c(lambda r: r["reasons"] == ["undefined"]),
            "only_empty_or_default": c(lambda r: bool(r["reasons"]) and set(r["reasons"]) <= {"empty", "default"}),
            "in_common_form_once_such_members_are_left_out": c(lambda r: set(r["reasons"]) <= small)}


def report(folder, out):
    index, answers, members, rows, seen = tally(folder)
    signed = [r for r in rows if r["signed"]]
    frame = hashlib.sha256("".join("%s %s\n" % (c["url"], c["sha256"]) for c in index["cards"] if c["sha256"]).encode()).hexdigest()
    asked = sum(r["forms"] for r in rows) * len(SDKS)
    keyed = [r for r in signed if r["key"]]
    doc = {"what": "Counts over the Agent Cards that a public registry lists. No card is named. census.py says how each number is made.",
           "fetched_at": index["at"], "from": index["from"], "listed": len(index["cards"]),
           "not_fetched": dict(sorted(collections.Counter(c["why"] for c in index["cards"] if not c["sha256"]).items())),
           "fetched": sum(bool(c["sha256"]) for c in index["cards"]), "frame_sha256": frame, "kinds": dict(sorted(seen.items())),
           "sdks": {s: {k: answers[s].get(k) for k in ("repo", "commit", "measured_at")} for s in SDKS},
           "version_1_0": share(rows), "version_1_0_signed": share(signed),
           "answers": {"asked": asked, "as_the_functions_say": asked - sum(r["off"] for r in rows),
                       "cards_with_another_answer": sum(bool(r["off"]) for r in rows),
                       "of_them_with_a_wrong_type": sum(bool(r["off"]) and "type" in r["reasons"] for r in rows)},
           "signatures_as_served": {"cards_with_a_key": len(keyed), "fit_under": {s: sum(s in r["fits"] for r in keyed) for s in SDKS},
                                    "fit_under_all_four": sum(len(r["fits"]) == 4 for r in keyed), "fit_under_none": sum(not r["fits"] for r in keyed)},
           "undefined_members_at_the_top_of_10_cards_or_more": {k: n for k, n in members.most_common() if n >= 10 and re.fullmatch(r"[A-Za-z_]{1,60}", k)}}
    if out:
        save(out, doc)
    a, b, s = doc["version_1_0"], doc["version_1_0_signed"], doc["signatures_as_served"]
    print("### Agent Cards listed by %s, fetched %s\n" % (doc["from"], doc["fetched_at"]))
    print("%d listed, %d fetched, %d written for 1.0 (a supportedInterfaces list), %d of those signed.\n" % (doc["listed"], doc["fetched"], a["cards"], b["cards"]))
    print("| | cards of version 1.0 | of them signed |\n|---|---|---|")
    for label, key in (("cards", "cards"), ("**one signature can be admitted by all four SDKs**", "one_signature_serves_all_four"),
                       ("in common form as served", "in_common_form"), ("in common form, and still not admitted by all four", "in_common_form_and_not_served_by_one"),
                       ("an SDK cannot read the card", "an_sdk_cannot_read_it"),
                       ("an SDK admitted no copy, so its bytes are not known", "an_sdk_admitted_no_copy"), ("in common form once undefined, empty and default members are left out", "in_common_form_once_such_members_are_left_out")):
        print("| %s | %d | %d |" % (label, a[key], b[key]))
    for k in sorted(set(a["byte_strings"]) | set(b["byte_strings"])):
        print("| %s byte string(s) among the four | %d | %d |" % (k, a["byte_strings"].get(k, 0), b["byte_strings"].get(k, 0)))
    for w in cf.SAY:
        if w in a["reasons"]:
            print("| reason `%s` | %d | %d |" % (w, a["reasons"][w], b["reasons"].get(w, 0)))
    print("\nThe signatures the cards came with: a key was found for %d of the %d. %s; all four: %d; none: %d."
          % (s["cards_with_a_key"], b["cards"], ", ".join("%s %d" % x for x in s["fit_under"].items()), s["fit_under_all_four"], s["fit_under_none"]))
    print("\nThe four SDKs gave %d answers, %d of them as the functions in readings.py say (%d cards with another answer, %d of them holding a value of a wrong type)."
          % (asked, doc["answers"]["as_the_functions_say"], doc["answers"]["cards_with_another_answer"], doc["answers"]["of_them_with_a_wrong_type"]))
    print("\nUndefined members at the top of ten cards or more: " + (", ".join("`%s` %d" % x for x in doc["undefined_members_at_the_top_of_10_cards_or_more"].items()) or "none"))
    return 0 if rows and doc["fetched"] * 2 >= doc["listed"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("folder")
    p.add_argument("--registry", default=REGISTRY)
    p.add_argument("--frame")
    sub.add_parser("make").add_argument("folder")
    p = sub.add_parser("ask")
    p.add_argument("folder")
    p.add_argument("version", choices=SDKS)
    p = sub.add_parser("report")
    p.add_argument("folder")
    p.add_argument("--out")
    a = ap.parse_args(argv)
    if a.step == "fetch":
        return fetch(a.folder, a.registry, a.frame)
    return make(a.folder) if a.step == "make" else ask(a.folder, a.version) if a.step == "ask" else report(a.folder, a.out)


if __name__ == "__main__":
    sys.exit(main())
