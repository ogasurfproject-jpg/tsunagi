#!/usr/bin/env python3
"""Real Agent Cards: how many could carry one signature that all four official SDKs accept?

    census.py fetch DIR [--registry URL] [--frame FILE] [--lists FILE]
                                                          every card a public registry lists (or the URLs in FILE), and
                                                          every address on the fixed lists in fixed_lists.json, once;
                                                          with --frame the URLs in FILE only, and no fixed list
    census.py make DIR                                    each 1.0 card signed again with the public test key
    census.py prepare VERSION ROOT                        that SDK fetched and set up in ROOT/sdk, before any card is there
    census.py ask DIR VERSION [--impl FOLDER]             what that SDK's own verifier says of those copies (with --impl,
                                                          the SDK that prepare set up there, and no network is needed)
    census.py report DIR [--out FILE] [--previous FILE]   counts, and nothing else; with --previous, one line on what moved
    census.py week FETCHED COUNTED [--now TIME]           whether this run may fetch (once in six days), and last week's run

The published test vectors and make_cards.py use cards made for the purpose. This asks the same question of cards that
people serve. For every card with a supportedInterfaces list, the functions in readings.py give the bytes each SDK would
have signed. One copy of the card is made per distinct byte string, its own signatures taken off and one by the published
test key put on, and the SDKs are asked about every copy, called as measure.py calls them. Where every SDK admits one copy
and no copy is admitted by all four, no single signature on that card can be, whoever holds the key. The signatures the
cards came with are checked too, against the bytes of each reading, with the key their header names.

Only counts leave this program: no name, no address, no card. DIR stays on the machine that ran it. A key is fetched to see
whether the bytes fit; nothing here says whose key it is, or whether a card is true. Each address is asked at most twice,
over the network's public addresses only. Needs the Python package cryptography; ask also needs what measure.py needs.

The workflow counts once a week. week reads the lists of the workflow's artifacts (GitHub's API, saved by the workflow)
and says no when any card was fetched in the last six days, so no host is asked more than once a week whoever starts the
run. When the registry cannot be read, fetch says so and the other steps count nothing: that week is not counted, and the
run is not a failure.

Besides the registry of the week, the cards are counted on lists of addresses that others fixed and published, so that
the same addresses can be followed week by week and counted beside the counts their makers published. fixed_lists.json
says where each list is, at a fixed revision, with its sha256 and its number of addresses; the lists themselves are not
copied into this repository. The addresses of the registry and of the lists are fetched together, each once, and each
part is counted on its own. A list that cannot be fetched, or whose bytes are not the ones named, is not counted that
week, and the registry is counted all the same; a week when the registry cannot be read, the lists are counted.
"""
import argparse
import base64
import calendar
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
LISTS = os.path.join(HERE, "fixed_lists.json")
NOT_COUNTED = "not_counted.json"   # in DIR when neither the registry nor any fixed list could be read
FETCHED = "fetched.json"           # in DIR when the cards were fetched; the workflow keeps it as soon as they are
WEEK = 6 * 24 * 3600               # no card is fetched again within this many seconds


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


class Unread(Exception):
    """The registry could not be read; the one word why is the argument."""


def listed(registry):
    out, offset = [], 0
    while len(out) < MAX_CARDS:
        body, why = twice("%s?limit=100&offset=%d" % (registry, offset))
        if body is None:
            raise Unread(why)
        try:
            page = json.loads(body)
            agents = page.get("agents") or []
            if not isinstance(agents, list) or not all(isinstance(a, dict) for a in agents):
                raise TypeError
            page.get("total", 0) + 0
        except (ValueError, RecursionError, AttributeError, TypeError):
            raise Unread("not the registry's list")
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
            signature, protected = b64(e["signature"]), e["protected"]
        except (KeyError, TypeError, ValueError):
            continue
        for s, payload in covered.items():
            if payload is not None and s not in good:
                signed = ("%s.%s" % (protected, base64.urlsafe_b64encode(payload).rstrip(b"=").decode())).encode()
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


def read_list(entry):
    """(the addresses of a fixed list, "") or (None, why): its bytes must be the ones fixed_lists.json names."""
    body, why = twice(entry["url"])
    if body is None:
        return None, "it could not be fetched: " + why
    if hashlib.sha256(body).hexdigest() != entry["sha256"]:
        return None, "its bytes are not the ones named (sha256)"
    try:
        urls = [x for x in body.decode("utf-8").split("\n") if x]
    except UnicodeDecodeError:
        return None, "not UTF-8"
    if len(urls) != entry["addresses"] or len(set(urls)) != len(urls):
        return None, "not %d distinct addresses" % entry["addresses"]
    return urls, ""


def fetch(folder, registry, frame, lists=None):
    os.makedirs(os.path.join(folder, "raw"))
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    parts, by = {}, collections.defaultdict(set)   # {part: what it is, or why it is not counted}, {address: parts}
    if frame:
        with open(frame, encoding="utf-8") as f:
            ours = sorted({x.strip() for x in f if x.strip()})[:MAX_CARDS]
        parts["registry"] = {"from": "a list of addresses"}
    else:
        try:
            ours = listed(registry)
            parts["registry"] = {"from": registry}
        except Unread as e:
            ours, parts["registry"] = [], {"from": registry, "not_counted": str(e)}
    for u in ours:
        by[u].add("registry")
    for entry in load(lists)["lists"] if lists else []:
        got, why = read_list(entry)
        parts[entry["name"]] = dict({k: entry[k] for k in ("date", "addresses", "sha256", "their_counts") if k in entry},
                                    **({"not_counted": why} if got is None else {}))
        for u in got or []:
            by[u].add(entry["name"])
    for name, p in parts.items():
        if "not_counted" in p:
            print("not counted: %s (%s)" % ("the registry could not be read" if name == "registry" else "the fixed list " + name, p["not_counted"]))
    if all("not_counted" in p for p in parts.values()):
        save(os.path.join(folder, NOT_COUNTED), {"at": at, "parts": parts})
        print("no card was fetched")
        return 0
    urls = sorted(by)[:MAX_CARDS]   # the registry's addresses and the lists', each once
    save(os.path.join(folder, FETCHED), {"at": at, "addresses": len(urls)})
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
        index.append({"n": i, "url": url, "why": why, "sha256": hashlib.sha256(body).hexdigest() if body is not None else None,
                      "in": sorted(by[url])})
    wanted = sorted(wanted)
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        keys = {}
        for a, (body, _) in zip(wanted, pool.map(twice, wanted)):
            try:
                keys[a] = json.loads(body) if body is not None else None
            except (ValueError, RecursionError):
                keys[a] = None
    save(os.path.join(folder, "index.json"), {"at": at, "from": parts["registry"]["from"], "parts": parts, "cards": index})
    save(os.path.join(folder, "keys.json"), keys)
    print("%d addresses (%s), %d answered with a body, %d key sets asked for" % (
        len(urls), ", ".join("%s %d" % (p, sum(p in by[u] for u in urls)) for p in parts if "not_counted" not in parts[p]),
        sum(b is not None for b, _ in got), len(wanted)))
    return 0


def cards_of(folder):
    """(n, url, raw, the card or None) for every address that answered"""
    for c in load(os.path.join(folder, "index.json"))["cards"]:
        if c["sha256"]:
            with open(os.path.join(folder, "raw", "%05d" % c["n"]), "rb") as f:
                raw = f.read()
            yield c["n"], c["url"], raw, value(raw)


def inside(card, part):
    """Whether an entry of index.json is in that part: the registry, or a fixed list by its name."""
    return part in card.get("in", ["registry"])


def not_counted(folder):
    """What fetch saved when nothing could be read, or None."""
    path = os.path.join(folder, NOT_COUNTED)
    return load(path) if os.path.exists(path) else None


def make(folder):
    if not_counted(folder):
        print("not counted this week: nothing to make")
        return 0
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
    return 0


def prepare(version, root):
    """The SDK fetched at its commit and set up in root/sdk, as the board does it. The workflow runs this as a user of its
    own, with the network, before any card is where that user can read it."""
    impl, _ = measure.prepare(version, os.devnull, root=os.path.abspath(root))
    print("%s: %s" % (version, "set up" if impl else "could not be set up"))
    return 0 if impl else 1


def ask(folder, version, impl=None):
    if not_counted(folder):
        print("%s: not counted this week, not asked" % version)
        return 0
    names = load(os.path.join(folder, "foreseen.json"))
    cards = os.path.join(os.path.abspath(folder), "cards")
    if impl is None:
        report, code, where = measure.ask(version, cards, show=0)
    elif os.path.isdir(os.path.join(impl, ".git")):
        report, code, where = measure.run(version, cards, os.path.abspath(impl), show=0)
    else:
        report, code, where = None, 1, None
    said = {}
    for r in (report or {}).get("results") or []:
        said[r["id"]] = "?" if r["id"] in said or r.get("error") or not isinstance(r.get("admitted"), bool) else "ny"[r["admitted"]]
    save(os.path.join(folder, "answers_%s.json" % version), dict(where or {"version": version}, answers={n: said.get(n, "-") for n in names}))
    count = collections.Counter(said.get(n, "-") for n in names)
    print("%s: %d admitted, %d refused, %d the SDK could not read, %d without an answer" % (version, *(count[k] for k in "yn?-")))
    return 1 if report is None or count["-"] else 0


def tally(folder, part="registry"):
    index = load(os.path.join(folder, "index.json"))
    mine = {c["n"] for c in index["cards"] if inside(c, part)}
    keys, foreseen = load(os.path.join(folder, "keys.json")), load(os.path.join(folder, "foreseen.json"))
    answers = {s: load(os.path.join(folder, "answers_%s.json" % s)) for s in SDKS}
    copies = collections.defaultdict(list)
    for name in foreseen:
        copies[int(name[1:6])].append(name)
    members, rows, seen = collections.Counter(), [], collections.Counter()
    for n, url, raw, v in cards_of(folder):
        if n not in mine:
            continue
        kind = "not one JSON object" if v is None else "1.0" if version_1(v) else "0.3 only" if isinstance(v.get("url"), str) else "neither"
        seen[kind] += 1
        if kind != "1.0":
            seen["signed, " + kind] += bool(v and entries(v))
            continue
        found = cf.findings(raw)
        said = [{s: answers[s]["answers"].get(c, "-") for s in SDKS} for c in copies[n]]
        to_1_0, _, left = cf.written(raw, drop_undefined=True)
        row = {"signed": bool(entries(v)), "reasons": sorted({w for _, w in found}), "forms": len(copies[n]),
               "written": cf.written(raw)[0] is not None, "written_1_0": to_1_0 is not None,
               "old_security": any(p.endswith("/security") and cf.because(p, w) != cf.SAY[w] for p, w in left),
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
            "in_common_form_once_such_members_are_left_out": c(lambda r: set(r["reasons"]) <= small),
            "written_in_common_form": c(lambda r: r["written"]), "written_without_undefined_members": c(lambda r: r["written_1_0"]),
            "written_with_security_only_under_its_0_3_name": c(lambda r: r["old_security"])}


def numbers(doc, at=""):
    """{dotted key: count} for every count in a report, in its order; the fixed lists' counts are not the registry's"""
    out = {}
    for k, v in doc.items():
        if isinstance(v, dict) and not (at == "" and k == "lists"):
            out.update(numbers(v, at + k + "."))
        elif isinstance(v, int) and not isinstance(v, bool) and -10 ** 12 < v < 10 ** 12:
            out[at + k] = v
    return out


def since(previous, doc, part=None):
    """One line: the counts that differ from the previous week's report, whether the frame is the same, and whether an
    SDK's commit moved (then the answers of that week are not only the cards' doing). part names a fixed list; without
    it, the registry. The previous report is only read: of it, only a date, counts, member names of a plain form and
    commits as hex leave."""
    try:
        old = load(previous)
        when = old["fetched_at"][:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
            raise ValueError
        was, cur = (old, doc) if part is None else (old["lists"][part], doc["lists"][part])
        if "listed" not in was:
            raise KeyError
        before = numbers(was)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "no previous week to compare with"
    now, frames = numbers(cur), (was.get("frame_sha256"), cur.get("frame_sha256"))
    keys = list(now) + [k for k in before if k not in now and re.fullmatch(r"[A-Za-z0-9_.]{1,80}", k)]
    keys = [k for k in keys if k in before or ".written_" not in k]   # a report from before these were counted has none to compare
    moved = ["%s %d->%d" % (k, before.get(k, 0), now.get(k, 0)) for k in keys if before.get(k, 0) != now.get(k, 0)]
    hexed = lambda x: x if re.fullmatch(r"[0-9a-f]{8}", x) else "?"
    commit = lambda d, s: hexed(str(((d.get("sdks") or {}).get(s) or {}).get("commit") or "?")[:8])
    heads = ["%s %s->%s" % (s, commit(old, s), commit(doc, s)) for s in SDKS if commit(old, s) != commit(doc, s)]
    frame = "the same frame" if frames[0] == frames[1] else "another frame"
    return "since %s: %s; %s%s" % (when, ("%d counts changed: %s" % (len(moved), "; ".join(moved))) if moved else "no count changed",
                                    frame, (" (SDK commits moved: %s)" % ", ".join(heads)) if heads else "")


def counted(folder, part, sdks=SDKS):
    """The counts of one part (the registry, or a fixed list by its name), and its rows."""
    index, answers, members, rows, seen = tally(folder, part)
    cards = [c for c in index["cards"] if inside(c, part)]
    signed = [r for r in rows if r["signed"]]
    frame = hashlib.sha256("".join("%s %s\n" % (c["url"], c["sha256"]) for c in cards if c["sha256"]).encode()).hexdigest()
    asked = sum(r["forms"] for r in rows) * len(sdks)
    keyed = [r for r in signed if r["key"]]
    return {"listed": len(cards),
            "not_fetched": dict(sorted(collections.Counter(c["why"] for c in cards if not c["sha256"]).items())),
            "fetched": sum(bool(c["sha256"]) for c in cards), "frame_sha256": frame, "kinds": dict(sorted(seen.items())),
            "version_1_0": share(rows), "version_1_0_signed": share(signed),
            "answers": {"asked": asked, "as_the_functions_say": asked - sum(r["off"] for r in rows),
                        "cards_with_another_answer": sum(bool(r["off"]) for r in rows),
                        "of_them_with_a_wrong_type": sum(bool(r["off"]) and "type" in r["reasons"] for r in rows)},
            "signatures_as_served": {"cards_with_a_key": len(keyed), "fit_under": {s: sum(s in r["fits"] for r in keyed) for s in sdks},
                                     "fit_under_all_four": sum(len(r["fits"]) == 4 for r in keyed), "fit_under_none": sum(not r["fits"] for r in keyed)},
            "undefined_members_at_the_top_of_10_cards_or_more": {k: n for k, n in members.most_common() if n >= 10 and re.fullmatch(r"[A-Za-z_]{1,60}", k)}}, rows


def beside(d, theirs):
    """The counts a fixed list's makers published, and the same cuts here, on the same addresses. Each side counts by its
    own rule, so the two are set side by side, not taken for one another."""
    k = d["kinds"]
    here = {"answered_with_a_body": d["fetched"], "written_for_1_0": k.get("1.0", 0), "written_for_0_3_only": k.get("0.3 only", 0),
            "carrying_signatures": d["version_1_0_signed"]["cards"] + sum(n for w, n in k.items() if w.startswith("signed, ")),
            "one_signature_can_be_admitted_by_all_four": d["version_1_0"]["one_signature_serves_all_four"]}
    return {"theirs": theirs, "here": here}


def show(d):
    """The table and the lines under a part's heading."""
    a, b, s = d["version_1_0"], d["version_1_0_signed"], d["signatures_as_served"]
    if d.get("changed_since"):
        print("**%s**\n" % d["changed_since"])
    print("%d listed, %d fetched, %d written for 1.0 (a supportedInterfaces list), %d of those signed.\n" % (d["listed"], d["fetched"], a["cards"], b["cards"]))
    print("| | cards of version 1.0 | of them signed |\n|---|---|---|")
    for label, key in (("cards", "cards"), ("**one signature can be admitted by all four SDKs**", "one_signature_serves_all_four"),
                       ("in common form as served", "in_common_form"), ("in common form, and still not admitted by all four", "in_common_form_and_not_served_by_one"),
                       ("an SDK cannot read the card", "an_sdk_cannot_read_it"),
                       ("an SDK admitted no copy, so its bytes are not known", "an_sdk_admitted_no_copy"), ("in common form once undefined, empty and default members are left out", "in_common_form_once_such_members_are_left_out"),
                       ("`common_form.py --write` gives the card in common form", "written_in_common_form"),
                       ("the same with `--drop-undefined`", "written_without_undefined_members"),
                       ("asking for security only under its 0.3 name, which 1.0 does not define", "written_with_security_only_under_its_0_3_name")):
        print("| %s | %d | %d |" % (label, a[key], b[key]))
    for k in sorted(set(a["byte_strings"]) | set(b["byte_strings"])):
        print("| %s byte string(s) among the four | %d | %d |" % (k, a["byte_strings"].get(k, 0), b["byte_strings"].get(k, 0)))
    for w in cf.SAY:
        if w in a["reasons"]:
            print("| reason `%s` | %d | %d |" % (w, a["reasons"][w], b["reasons"].get(w, 0)))
    print("\nThe signatures the cards came with: a key was found for %d of the %d. %s; all four: %d; none: %d."
          % (s["cards_with_a_key"], b["cards"], ", ".join("%s %d" % x for x in s["fit_under"].items()), s["fit_under_all_four"], s["fit_under_none"]))
    print("\nThe four SDKs gave %d answers, %d of them as the functions in readings.py say (%d cards with another answer, %d of them holding a value of a wrong type)."
          % (d["answers"]["asked"], d["answers"]["as_the_functions_say"], d["answers"]["cards_with_another_answer"], d["answers"]["of_them_with_a_wrong_type"]))
    print("\nUndefined members at the top of ten cards or more: " + (", ".join("`%s` %d" % x for x in d["undefined_members_at_the_top_of_10_cards_or_more"].items()) or "none"))


def show_beside(d):
    t, h = d["beside"]["theirs"], d["beside"]["here"]
    if not t:
        return
    c = t.get("counts") or {}
    print("\nOn the same addresses: the counts its makers published (%s, row %s) beside the counts of this run. Each side counts by its own rule."
          % (t.get("from", "?"), t.get("row", "?")))
    print("\n| | theirs, %s | this run |\n|---|---|---|" % t.get("row", "?"))
    for label, theirs, here in (("came back (theirs: a card; here: a body)", "a2a_cards", "answered_with_a_body"),
                                ("schema 1.0", "a2a_schema_1_0", "written_for_1_0"), ("schema 0.3", "a2a_schema_0_3", "written_for_0_3_only"),
                                ("carrying signatures", "a2a_signed", "carrying_signatures"),
                                ("one signature can be admitted by all four SDKs", None, "one_signature_can_be_admitted_by_all_four")):
        print("| %s | %s | %d |" % (label, c.get(theirs, "not counted there") if theirs else "not counted there", h[here]))


def report(folder, out, previous=None):
    gone = not_counted(folder)
    if gone:
        whys = ["the registry %s could not be read (%s)" % (p.get("from", ""), p["not_counted"]) if k == "registry"
                else "the fixed list %s was not counted (%s)" % (k, p["not_counted"]) for k, p in gone["parts"].items()]
        print("### Agent Cards\n\n**Not counted this week:** at %s, %s. No card was fetched, and nothing is compared." % (gone["at"], "; ".join(whys)))
        return 0
    index = load(os.path.join(folder, "index.json"))
    parts = index.get("parts") or {"registry": {"from": index["from"]}}
    answers = {s: load(os.path.join(folder, "answers_%s.json" % s)) for s in SDKS}
    doc = {"what": "Counts over the Agent Cards that a public registry lists, and over fixed lists of addresses. No card is named. census.py says how each number is made.",
           "fetched_at": index["at"], "from": index["from"]}
    bad = False
    if "not_counted" in parts["registry"]:
        doc["registry_not_counted"] = parts["registry"]["not_counted"]
    else:
        d, rows = counted(folder, "registry")
        doc.update(d)
        bad |= not rows or d["fetched"] * 2 < d["listed"]
    doc["sdks"] = {s: {k: answers[s].get(k) for k in ("repo", "commit", "measured_at")} for s in SDKS}
    doc["lists"] = {}
    for name, p in parts.items():
        if name == "registry":
            continue
        d = {k: p[k] for k in ("date", "addresses", "sha256") if k in p}
        if "not_counted" in p:
            d["not_counted"] = p["not_counted"]
        else:
            c, rows = counted(folder, name)
            d.update(c)
            d["beside"] = beside(d, p.get("their_counts"))
            bad |= not rows or c["fetched"] * 2 < c["listed"]
        doc["lists"][name] = d
    doc["changed_since"] = since(previous, doc) if previous and "listed" in doc else None
    for name, d in doc["lists"].items():
        if "not_counted" not in d:
            d["changed_since"] = since(previous, doc, name) if previous else None
    if out:
        save(out, doc)
    if "listed" in doc:
        print("### Agent Cards listed by %s, fetched %s\n" % (doc["from"], doc["fetched_at"]))
        show(doc)
    else:
        print("### Agent Cards listed by %s\n\n**Not counted this week:** the registry could not be read at %s (%s). The fixed lists below "
              "are counted all the same." % (doc["from"], doc["fetched_at"], doc["registry_not_counted"]))
    for name, d in doc["lists"].items():
        if "not_counted" in d:
            print("\n### The fixed list %s\n\n**Not counted this week:** %s. The registry above is counted all the same." % (name, d["not_counted"]))
            continue
        print("\n### The fixed list %s (%d addresses, %s, sha256 %s), fetched %s\n" % (name, d["addresses"], d["date"], d["sha256"][:12], doc["fetched_at"]))
        show(d)
        show_beside(d)
    return 1 if bad else 0


def week(fetched, counted, now):
    """(may this run fetch, why, the run whose counts are last week's or None). fetched and counted are what the artifacts
    API answered for the artifact names tsunagi-card-census-fetched and tsunagi-card-census: [{run, branch, at}]."""
    stamp = lambda x: calendar.timegm(time.strptime(x["at"], "%Y-%m-%dT%H:%M:%SZ"))
    try:
        rows = [dict(x, t=stamp(x)) for x in fetched + counted]
        mine = sorted(counted, key=stamp)   # artifacts() has left out what a fork's run uploaded
    except (KeyError, TypeError, ValueError):
        return False, "the list of the earlier runs could not be read, so the cards are not fetched", None
    recent = [x for x in rows if now - WEEK < x["t"] <= now + 3600]
    last = mine[-1]["run"] if mine else None
    if recent:
        x = max(recent, key=lambda y: y["t"])
        return False, "the cards were fetched at %s (run %s); not again before %s" % (
            x["at"], x["run"], time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(x["t"] + WEEK))), last
    return True, "no card was fetched in the last six days", last


def artifacts(path):
    """[{run, branch, at}] from a saved answer of GET /repos/{repo}/actions/artifacts?name=..., the expired left out, and
    what a run from another repository uploaded: a pull request from a fork runs the fork's workflow, so it could upload
    an artifact of the same name, as if the cards had been fetched or counted. Only a run whose head repository is this
    repository is believed; one that does not say is not."""
    out = []
    for a in load(path)["artifacts"]:
        w = a.get("workflow_run") or {}
        mine = isinstance(w.get("repository_id"), int) and w.get("head_repository_id") == w["repository_id"]
        if mine and not a.get("expired") and isinstance(w.get("id"), int) and not isinstance(w["id"], bool):
            out.append({"run": w["id"], "branch": w.get("head_branch"), "at": a["created_at"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("folder")
    p.add_argument("--registry", default=REGISTRY)
    p.add_argument("--frame")
    p.add_argument("--lists", help="the fixed lists (default fixed_lists.json; none with --frame, which asks its own addresses and no other, and none in the test)")
    sub.add_parser("make").add_argument("folder")
    p = sub.add_parser("prepare")
    p.add_argument("version", choices=SDKS)
    p.add_argument("root", help="an empty folder; the SDK is set up in ROOT/sdk")
    p = sub.add_parser("ask")
    p.add_argument("folder")
    p.add_argument("version", choices=SDKS)
    p.add_argument("--impl", help="the folder ROOT/sdk that prepare set up; without it the SDK is fetched and set up here")
    p = sub.add_parser("report")
    p.add_argument("folder")
    p.add_argument("--out")
    p.add_argument("--previous", help="last week's counts.json")
    p = sub.add_parser("week")
    p.add_argument("fetched", help="the artifacts API's answer for tsunagi-card-census-fetched")
    p.add_argument("counted", help="the artifacts API's answer for tsunagi-card-census")
    p.add_argument("--now", help="for the test: the time, as 2026-12-28T22:41:00Z")
    a = ap.parse_args(argv)
    if a.step == "fetch":
        return fetch(a.folder, a.registry, a.frame, a.lists or (None if LOCAL or a.frame else LISTS))
    if a.step == "week":
        now = calendar.timegm(time.strptime(a.now, "%Y-%m-%dT%H:%M:%SZ")) if a.now else time.time()
        try:
            ok, why, last = week(artifacts(a.fetched), artifacts(a.counted), now)
        except (OSError, ValueError, KeyError, TypeError):
            ok, why, last = False, "the list of the earlier runs could not be read, so the cards are not fetched", None
        print("fetch=%s\nprevious=%s\nwhy=%s" % ("yes" if ok else "no", last or "", why))
        return 0
    if a.step == "prepare":
        return prepare(a.version, a.root)
    return make(a.folder) if a.step == "make" else ask(a.folder, a.version, a.impl) if a.step == "ask" else report(a.folder, a.out, a.previous)


if __name__ == "__main__":
    sys.exit(main())
