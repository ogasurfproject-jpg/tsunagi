#!/usr/bin/env python3
"""Step 11 of octa_vlc.py (the drand beacon in a journal's EPOCH_START), offline. The beacon is the real one of OCTA's
sample day (vlc-1 c3799e9, examples/beacon-sample/, MIT), and the previous signature drand's round 6746005. The BLS is
an oracle that holds for exactly that round, and py_ecc as well when it is installed (TSUNAGI_DRAND_REQUIRED=1 makes
py_ecc required, as the workflows that install requirements/drand.txt set it).
From 2026-12-23 also the beacon of all four logs from 2026-12-22, in five words: the first records of the office's journal
and witness of 2026-12-22 as committed on live-anchors (v1, round 6750589, the previous signature drand's round 6750588),
the first record of vlc-1 543a966 examples/beacon-sample-v2/ (v2, MIT), and made-up days: beacon_unavailable, a v2
beacon without previous_signature or with one digit changed, nothing or v1 from 2026-12-28, journal and witness on
different rounds, a day before 2026-12-22 without a beacon (silent, as before), and nights that could not be checked (the
relay down, no py_ecc, another network), which say not checked, never NOT held."""
import hashlib, importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


OV = _load("tsunagi_octa_vlc", "octa_vlc.py")
KB = _load("tsunagi_keep_board", "keep_board.py")
DB, LV = OV.DB, OV.LV
FAILS = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


BEACON = {"chain_hash": "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce",
          "randomness": "39c5de73c0773a91a7ae55a696f584aae5885da1e371095db1eeddf4dce00130", "round": 6746006,
          "round_time": 1797811200, "v": "octa.beacon.drand.v1",
          "signature": "a8a1ca9b71625822f61ba8f6b13b92d702510390c00bca4090d8869f97346ae84346ca698c875de3d7fdbc34ac4b0900"
                       "01424e1e64becda3595ed85b083a0563e202bd7ebedc9a2be45d002e37bcd7bc16edb96667b931cd915bf1712260bc4a"}
PREV = ("986e7f6fddf387f75b75dcece1cf69f40a6c6b34172eb3b371a8e9611bbb8234b524b3d58acb0e639eb06bdf6773a5a0"
        "05c2eb10558df067709909402ff8b9b5c92ddd5d10287124980022e96040a384907a45f2fc7a7bedbdf4b5e2ff4537ec")


def journal(beacon):
    first = {"class": "EPOCH_START", "chain": "octa-chain.v2", "day": "2026-12-21", "producer": "octa-edge", "hash": "0" * 64}
    if beacon is not None:
        first["beacon"] = beacon
    return (json.dumps(first) + "\n" + json.dumps({"class": "END", "hash": "1" * 64}) + "\n").encode()


def oracle():
    info = json.loads(OV.DRAND_INFO_JSON)
    real = (bytes.fromhex(info["public_key"]), DB.message(bytes.fromhex(PREV), BEACON["round"]), bytes.fromhex(BEACON["signature"]))
    return lambda p, m, s: (p, m, s) == real


def getter(answers, calls):
    def get(url, limit):
        calls.append(url)
        a = answers.get(url)
        if isinstance(a, Exception):
            raise a
        return a if a is not None else (404, b"")
    return get


def no_links(o):
    if isinstance(o, dict):
        return all(KB.no_link(k) and no_links(v) for k, v in o.items())
    if isinstance(o, list):
        return all(no_links(v) for v in o)
    return KB.no_link(o) if isinstance(o, str) else True


with open(os.path.join(HERE, "drand_beacon.py"), "rb") as f:
    check("drand_beacon.py is the copy octa_vlc.py pins (sha256 %s...)" % OV.DRAND_BEACON_SHA256[:12],
          hashlib.sha256(f.read()).hexdigest() == OV.DRAND_BEACON_SHA256)
info = json.loads(OV.DRAND_INFO_JSON)
check("the pinned information hashes to the pinned chain hash (drand's chain.Info.Hash)", DB.chain_hash(info) == OV.DRAND_CHAIN == BEACON["chain_hash"])

O = oracle()
calls = []
B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, calls), O)
check("previous signature in the beacon: held, nothing read from the network", B["check"]["ok"] and B["previous_signature_from"] == "the beacon itself" and not calls)

relay = json.dumps({"round": 6746005, "randomness": hashlib.sha256(bytes.fromhex(PREV)).hexdigest(), "signature": PREV}).encode()
calls = []
B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: (200, relay)}, calls), O)
check("previous signature from the relay: held, and kept in the row so the round can be checked again offline",
      B["check"]["ok"] and B["previous_signature"] == PREV and calls == ["https://api.drand.sh/public/6746005"]
      and B["relay_answer_sha256"] == hashlib.sha256(relay).hexdigest() and B["previous_signature_from"].endswith("round 6746005"))
check("the row's beacon carries no link (keep_board would refuse one)", no_links(B))

B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: (200, relay.replace(b'{', b'{"signature": "", ', 1))}, []), O)
check("a relay answer that names its signature twice is not used", B["previous_signature"] is None and B["says"] == OV.BEACON_SAYS["not_checked"])
wrong = json.dumps({"round": 6746004, "signature": PREV}).encode()
B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: (200, wrong)}, []), O)
check("a relay answer for another round is not used", not B["check"]["ok"] and B["previous_signature"] is None
      and "no_previous_signature" in B["check"]["problems"] and any("not round 6746005" in p for p in B["problems"]))

B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: LV.NetError("down")}, []), O)
check("the relay down: written down, not checked (not NOT held)", not B["check"]["ok"] and any("could not be read" in p for p in B["problems"])
      and B["says"] == OV.BEACON_SAYS["not_checked"])

B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV[:-2] + ("00" if PREV[-2:] != "00" else "01"))), getter({}, []), O)
check("a wrong previous signature in the beacon: the signature does not hold, NOT held", B["check"]["signature_checked"] and B["check"]["signature_valid"] is False and not B["check"]["ok"]
      and B["says"] == OV.BEACON_SAYS["not_held"])

B = OV.beacon_step(journal(dict(BEACON, chain_hash="ab" * 32)), getter({}, []), O)
check("another network: not checked, said so", B["check"] is None and B["problems"] and "not drand's default network" in B["problems"][0]
      and B["says"] == OV.BEACON_SAYS["not_checked"])

check("a journal without a beacon has no step 11", OV.beacon_step(journal(None), getter({}, []), O) is None)

keep, OV.DRAND_VERIFY = OV.DRAND_VERIFY, None
B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []))
OV.DRAND_VERIFY = keep
check("without py_ecc the signature is never said to hold", not B["check"]["ok"] and not B["check"]["signature_checked"]
      and B["check"]["signature_valid"] is None and "signature_not_checked:install nenrin-verify[drand]" in B["check"]["problems"])

row = {"status": "ran", "beacon": {"journal": OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []), O)}}
check("the summary names the version, the round and that it held", "journal beacon v1 round 6746006: held" in (OV._beacon_word(row) or ""))


# ---- from 2026-12-22: all four logs, five words, v2 from 2026-12-28 ----
J22 = '{"beacon":{"chain_hash":"8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce","randomness":"eba26b90d4524df58b6aef6b806fb8de9cb957971042a4555da4f524f1b38dce","round":6750589,"round_time":1797948690,"signature":"9643b602af786a2136e8bf981a488ba038d9a1c5e8214077912961cede153521dfcc524a10b26f0f2fdd2b055094467b0325f6c5d2c22187b8e179187a5dab3131be62de940af2023f537af03035cd7afe82d99d83cab2dc57f5d0c23f720fa1","v":"octa.beacon.drand.v1"},"chain":"octa-chain.v2","class":"EPOCH_START","day":"2026-12-22","hash":"f381cd9528f4d5a378f9bae070bd53149670f76a2e5f851a755fe6fea22baf16","policy_digest":"d7329f194e564b9bb51129186af28b9dc967e5305c9bba787e2a39d221820ef7","producer":"octa-edge","started_at":1797948700}'   # live-anchors live/2026-12-22/journal.jsonl, first line
W22 = '{"beacon":{"chain_hash":"8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce","randomness":"eba26b90d4524df58b6aef6b806fb8de9cb957971042a4555da4f524f1b38dce","round":6750589,"round_time":1797948690,"signature":"9643b602af786a2136e8bf981a488ba038d9a1c5e8214077912961cede153521dfcc524a10b26f0f2fdd2b055094467b0325f6c5d2c22187b8e179187a5dab3131be62de940af2023f537af03035cd7afe82d99d83cab2dc57f5d0c23f720fa1","v":"octa.beacon.drand.v1"},"chain":"octa-chain.v2","class":"EPOCH_START","day":"2026-12-22","hash":"d79312b8f3180d1f5c682b417b58b25d8bb6151807de1257b40f492d88e812ba","policy_digest":"1078664da539c0f14669d5555683ed54c75cd2dc67e359e9ad2a20653eb53d1e","producer":"octa-edge-witness","started_at":1797948701}'   # live-anchors live/2026-12-22/witness.jsonl, first line
S2 = '{"beacon":{"chain_hash":"8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce","previous_signature":"986e7f6fddf387f75b75dcece1cf69f40a6c6b34172eb3b371a8e9611bbb8234b524b3d58acb0e639eb06bdf6773a5a005c2eb10558df067709909402ff8b9b5c92ddd5d10287124980022e96040a384907a45f2fc7a7bedbdf4b5e2ff4537ec","randomness":"39c5de73c0773a91a7ae55a696f584aae5885da1e371095db1eeddf4dce00130","round":6746006,"round_time":1797811200,"signature":"a8a1ca9b71625822f61ba8f6b13b92d702510390c00bca4090d8869f97346ae84346ca698c875de3d7fdbc34ac4b090001424e1e64becda3595ed85b083a0563e202bd7ebedc9a2be45d002e37bcd7bc16edb96667b931cd915bf1712260bc4a","v":"octa.beacon.drand.v2"},"chain":"octa-chain.v2","class":"EPOCH_START","day":"2026-12-21","hash":"cc5f08741befe118fd091ec5a78ede74bb8f79edce2c7dd4e46af6cb1b95d6db","policy_digest":"d7329f194e564b9bb51129186af28b9dc967e5305c9bba787e2a39d221820ef7","producer":"octa-edge","started_at":1797811290}'    # vlc-1 543a966 examples/beacon-sample-v2/2026-12-21-sample-v2-journal.jsonl, first line (MIT)
PREV22 = '92a964f390305ecb6661ce7024d20098a7291edef1933fe901ffcdb661d769903a4f520dd13596ceb0632267098e820114a77aeec17d7b5ab191f57252023e5b8e1b9636c915e5181ed9d7aaffd8c6b6dd3e4981a4b245659ad3ea94d9e24edc'   # drand default round 6750588's signature, as api.drand.sh serves it
B22 = json.loads(J22)["beacon"]
SAYS = OV.BEACON_SAYS
REAL = {(bytes.fromhex(info["public_key"]), DB.message(bytes.fromhex(PREV), BEACON["round"]), bytes.fromhex(BEACON["signature"])),
        (bytes.fromhex(info["public_key"]), DB.message(bytes.fromhex(PREV22), B22["round"]), bytes.fromhex(B22["signature"]))}
O2 = lambda p, m, s: (p, m, s) in REAL
RELAY22 = {OV.DRAND_RELAY % (B22["round"] - 1): (200, json.dumps({"round": B22["round"] - 1, "signature": PREV22}).encode())}
RELAY21 = {OV.DRAND_RELAY % 6746005: (200, json.dumps({"round": 6746005, "signature": PREV}).encode())}


def log(first, rest=b""):
    return (json.dumps(first) + "\n").encode() + rest


def first_of(line, **kw):
    f = json.loads(line)
    for k, v in kw.items():
        if v is None:
            f.pop(k, None)
        else:
            f[k] = v
    return f


def v2b(**kw):
    b = json.loads(S2)["beacon"]
    for k, v in kw.items():
        if v is None:
            b.pop(k, None)
        else:
            b[k] = v
    return first_of(S2, beacon=b)


def step(first, day, answers=None, calls=None):
    return OV.beacon_step(log(first), getter(answers or {}, [] if calls is None else calls), O2, day)


check("PREV22 is drand round 6750588's signature: its sha256 is the randomness drand publishes for that round",
      hashlib.sha256(bytes.fromhex(PREV22)).hexdigest() == "77ee13bf609b2e16cb74eb126d43208b6ecda050d5a3e19719a57d8492e2a6db")
check("the office's journal and witness of 2026-12-22 carry the same v1 beacon, round 6750589",
      B22 == json.loads(W22)["beacon"] and B22["v"] == OV.BEACON_V1 and B22["round"] == 6750589)
calls = []
bs, bd = OV.beacon_rows({"journal": J22.encode() + b"\n", "witness": W22.encode() + b"\n"}, "2026-12-22", getter(RELAY22, calls), O2)
check("2026-12-22 (real, v1): journal and witness both held, the previous round read from the relay for each, the same round said as same",
      [bs[k]["says"] for k in ("journal", "witness")] == [SAYS["held"]] * 2 and calls == [OV.DRAND_RELAY % 6750588] * 2
      and bd == {"office": {"journal_round": 6750589, "witness_round": 6750589, "same_round": True}})
calls = []
B = step(json.loads(S2), "2026-12-28", calls=calls)
check("the author's v2 sample: held from its own previous_signature, nothing read from the network",
      B["says"] == SAYS["held"] and B["version"] == OV.BEACON_V2 and B["previous_signature_from"] == "the beacon itself" and not calls
      and B["expected"] is None)
calls = []
B = step(v2b(previous_signature=None), "2026-12-28", RELAY21, calls)
check("v2 without previous_signature: NOT held, and the relay is not asked (the v1 road is not taken)",
      B["says"] == SAYS["not_held"] and not calls and "a v2 beacon without previous_signature" in B["problems"] and B["check"] is None)
SHAPE, ITSELF = "a v2 beacon whose previous_signature is not 192 lowercase hex characters", "a v2 beacon whose previous_signature is its own signature"
for name, ps, why in (("upper case", PREV.upper(), SHAPE), ("cut short", PREV[2:], SHAPE), ("not hex", "zz" + PREV[2:], SHAPE),
                      ("a number", 7, SHAPE), ("the signature itself", BEACON["signature"], ITSELF)):
    calls = []
    B = step(v2b(previous_signature=ps), "2026-12-28", RELAY21, calls)
    check("v2 whose previous_signature is %s: NOT held, said why, the relay not asked" % name, B["says"] == SAYS["not_held"] and not calls
          and B["problems"] == [why] and B["check"] is None and why in OV.beacon_log_word("journal", B))
one = PREV[:-1] + ("0" if PREV[-1] != "0" else "1")
B = step(v2b(previous_signature=one), "2026-12-28")
check("v2 with one digit of previous_signature changed: the signature does not hold, NOT held",
      B["says"] == SAYS["not_held"] and B["check"]["signature_checked"] and B["check"]["signature_valid"] is False)
sig1 = BEACON["signature"][:-1] + ("0" if BEACON["signature"][-1] != "0" else "1")
B = step(v2b(signature=sig1), "2026-12-28")
check("v2 with one digit of the signature changed: NOT held", B["says"] == SAYS["not_held"] and not B["check"]["ok"])
U = first_of(S2, beacon=None, beacon_unavailable="relay timeout")
B = step(U, "2026-12-28")
check("beacon_unavailable: the log says no beacon, its reason copied", B["says"] == SAYS["unavailable"] and B["unavailable"] == "relay timeout"
      and B["expected"] is None and B["check"] is None)
check("its word names the log and the reason", OV.beacon_log_word("site-witness", B) == "site-witness beacon: the log says no beacon (relay timeout)")
B = step(first_of(S2, beacon=None, beacon_unavailable="see https://x.example/y\u202e" + "z" * 200), "2026-12-28")
check("a reason with a link or an invisible character is made plain and short (keep_board holds no link)",
      B["says"] == SAYS["unavailable"] and len(B["unavailable"]) <= 80 and KB.no_link(B["unavailable"]) and no_links(B))
for bad in ("", "  ", 7, False, {"why": "x"}, ["x"]):
    B = step(first_of(S2, beacon=None, beacon_unavailable=bad), "2026-12-28")
    check("beacon_unavailable that is not a reason in words (%r): NOT held, not taken as the log's word" % (bad,), B["says"] == SAYS["not_held"])
B = step(dict(first_of(S2, beacon=None), beacon_unavailable=None), "2026-12-28")
check("beacon_unavailable null: NOT held", B["says"] == SAYS["not_held"])
B = step(dict(json.loads(S2), beacon_unavailable="relay timeout"), "2026-12-28")
check("both a beacon and beacon_unavailable: NOT held", B["says"] == SAYS["not_held"] and any("both" in p for p in B["problems"]))
B = step(first_of(S2, beacon="x"), "2026-12-28")
check("a beacon that is not an object: NOT held", B["says"] == SAYS["not_held"])
B = step(first_of(S2, beacon=None), "2026-12-28")
check("2026-12-28 with nothing: no beacon written, and said to have neither of the two it should",
      B["says"] == SAYS["none"] and "neither a v2 beacon nor beacon_unavailable" in (B["expected"] or "")
      and OV.beacon_log_word("journal", B).startswith("journal beacon: no beacon written; neither a v2 beacon nor beacon_unavailable"))
B = step(first_of(S2, beacon=None), "2026-12-27")
check("2026-12-27 with nothing: no beacon written, nothing more expected yet", B["says"] == SAYS["none"] and B["expected"] is None)
B = step(json.loads(J22), "2026-12-28", RELAY22)
check("2026-12-28 with a v1 beacon: held, and said to be not the v2 expected", B["says"] == SAYS["held"]
      and "when v2 is expected" in (B["expected"] or "")
      and "journal beacon v1 round 6750589: held (BLS checked offline); a beacon that is not v2" in OV.beacon_log_word("journal", B))
B = step(json.loads(J22), "2026-12-27", RELAY22)
check("2026-12-27 with a v1 beacon: held, nothing more said", B["says"] == SAYS["held"] and B["expected"] is None)
check("2026-12-21 without a beacon: silent, as before", step(first_of(S2, beacon=None, day="2026-12-21"), "2026-12-21") is None
      and OV.beacon_rows({"journal": log(first_of(S2, beacon=None)), "witness": log(first_of(S2, beacon=None))}, "2026-12-21", getter({}, []), O2) == ({}, {}))
check("2026-12-21 with a beacon: read, as before", step(json.loads(S2), "2026-12-21")["says"] == SAYS["held"])
check("a log whose first line is not an EPOCH_START, from 2026-12-22: no beacon written",
      OV.beacon_step(b"{}\n", getter({}, []), O2, "2026-12-22")["says"] == SAYS["none"])

# one night: the office journal and witness on different rounds, the site journal silent, the site witness unavailable
Jv2 = json.loads(S2)
Wv2 = dict(Jv2, beacon=dict(Jv2["beacon"], round=6746007))
raw = {"journal": log(Jv2), "witness": log(Wv2), "site-journal": log(first_of(S2, beacon=None)), "site-witness": log(U)}
bs, bd = OV.beacon_rows(raw, "2026-12-28", getter({}, []), O2)
row = {"schema": OV.SCHEMA, "status": "ran", "ok": True, "day": "2026-12-28", "pin": {"commit": OV.PIN["commit"]}, "logs": {}, "doors": {},
       "beacon": bs, "beacon_doors": bd}
words = [OV.beacon_log_word(k, bs[k]) for k in OV.BEACON_LOGS]
summ, md = OV.summary(row), "\n".join(OV.to_md(row))
h = OV.history_row("2026-12-29", row)
brj = json.loads(json.dumps(OV.board_row(row)))
check("all four logs are said, in the board's order", list(bs) == list(OV.BEACON_LOGS)
      and [bs[k]["says"] for k in OV.BEACON_LOGS] == [SAYS["held"], SAYS["not_held"], SAYS["none"], SAYS["unavailable"]])
check("different rounds at one door: both rounds said, not a fault (ok stays)",
      bd["office"] == {"journal_round": 6746006, "witness_round": 6746007, "same_round": False}
      and "office: the journal's beacon is round 6746006 and the witness's round 6746007 (the two logs start apart; not a fault)" in summ
      and summ.endswith("; ok"))
check("the summary and BOARD.md carry each log's word, the same words", all(w in summ and w in md for w in words))
check("board.json keeps each log's word as the summary says it", all(brj["beacon"][k]["says"] == bs[k]["says"] and
      OV.beacon_log_word(k, brj["beacon"][k]) == words[i] for i, k in enumerate(OV.BEACON_LOGS)))
check("history.json keeps the words, the same", h["beacon"] == {k: bs[k]["says"] for k in OV.BEACON_LOGS}
      and set(h["beacon"].values()) == {SAYS["held"], SAYS["not_held"], SAYS["none"], SAYS["unavailable"]})
check("the row stays plain for keep_board (no link)", no_links(brj))
check("a night with no beacon row has none in history either", OV.history_row("2026-12-22", dict(row, beacon=None))["beacon"] is None)
check("the five words are five", len(set(SAYS.values())) == 5 and SAYS["not_checked"] == "not checked")

# ---- not checked is not NOT held (2026-12-23): a night the relay is down says nothing about the author's log ----
down = {OV.DRAND_RELAY % 6750588: LV.NetError("connection refused")}
B = step(json.loads(J22), "2026-12-22", down)
w = OV.beacon_log_word("journal", B)
check("2026-12-22's real v1 beacon with the relay down: not checked, with the reason, never NOT held",
      B["says"] == SAYS["not_checked"] and w.startswith("journal beacon v1 round 6750589: not checked (")
      and "the drand relay could not be read" in w and "NOT held" not in w and B["check"] and not B["check"]["ok"])
B = step(json.loads(J22), "2026-12-22", {})
check("the relay answering 404: not checked", B["says"] == SAYS["not_checked"] and "answered HTTP 404" in OV.beacon_log_word("journal", B))
B = step(json.loads(J22), "2026-12-22", {OV.DRAND_RELAY % 6750588: (200, json.dumps({"round": 6750587, "signature": PREV22}).encode())})
check("the relay answering another round: not checked", B["says"] == SAYS["not_checked"])
B = step(first_of(J22, beacon=dict(B22, randomness="00" * 32)), "2026-12-22", down)
check("the relay down but the randomness is not the sha256 of the signature: NOT held (what was checked does not hold)",
      B["says"] == SAYS["not_held"] and "randomness_mismatch" in B["check"]["problems"])
B = step(first_of(J22, beacon=dict(B22, chain_hash="ab" * 32)), "2026-12-22", RELAY22)
check("a beacon of another drand network: not checked, said why", B["says"] == SAYS["not_checked"]
      and "not drand's default network" in OV.beacon_log_word("journal", B))
B = step(first_of(J22, beacon=dict(B22, chain_hash=None)), "2026-12-22", RELAY22)
check("a beacon with no chain_hash: NOT held", B["says"] == SAYS["not_held"] and "no chain_hash" in B["problems"][0])
keep_v, OV.DRAND_VERIFY = OV.DRAND_VERIFY, None
B1 = OV.beacon_step(log(json.loads(J22)), getter(RELAY22, []), None, "2026-12-22")
B2 = OV.beacon_step(log(json.loads(S2)), getter({}, []), None, "2026-12-28")
OV.DRAND_VERIFY = keep_v
check("without py_ecc: v1 and v2 both not checked, with the reason, never held",
      [B1["says"], B2["says"]] == [SAYS["not_checked"]] * 2 and "signature_not_checked" in OV.beacon_log_word("journal", B1)
      and not B1["check"]["signature_checked"])
B = step(v2b(previous_signature=None), "2026-12-28", down)
check("v2 without previous_signature stays NOT held (its shape, not the relay)", B["says"] == SAYS["not_held"])
raw = {"journal": J22.encode() + b"\n", "witness": W22.encode() + b"\n"}
calls = []
bs2, bd2 = OV.beacon_rows(raw, "2026-12-22", getter(dict(down, **{}), calls), O2)
row2 = dict(row, day="2026-12-22", beacon=bs2, beacon_doors=bd2)
w2 = [OV.beacon_log_word(k, bs2[k]) for k in ("journal", "witness")]
s2, m2, h2 = OV.summary(row2), "\n".join(OV.to_md(row2)), OV.history_row("2026-12-23", row2)
b2 = json.loads(json.dumps(OV.board_row(row2)))
check("a night the relay is down: both logs not checked, the same words in the summary, BOARD.md, board.json and history.json, ok stays",
      [bs2[k]["says"] for k in ("journal", "witness")] == [SAYS["not_checked"]] * 2 and all(x in s2 and x in m2 for x in w2)
      and all(b2["beacon"][k]["says"] == SAYS["not_checked"] for k in ("journal", "witness"))
      and h2["beacon"] == {"journal": SAYS["not_checked"], "witness": SAYS["not_checked"]} and s2.endswith("; ok") and no_links(b2))

twice = J22.replace('"class":"EPOCH_START"', '"class":"EPOCH_START","beacon":{"round":1}', 1).encode() + b"\n"
B = OV.beacon_step(twice, getter({}, []), O, "2026-12-22")
check("a first record that names its beacon twice: NOT held, and not read as either", B["says"] == SAYS["not_held"] and B["round"] is None
      and B["problems"] == ["the first record is not read: a member is named twice"])
B = OV.beacon_step(J22.replace('"round":6750589', '"round":6750589e999').encode() + b"\n", getter({}, []), O, "2026-12-22")
check("a round no double can hold: NOT held, said so", B["says"] == SAYS["not_held"] and "no double can hold" in B["problems"][0])

v = DB.py_ecc_verify()
if v is None and os.environ.get("TSUNAGI_DRAND_REQUIRED") == "1":
    check("py_ecc is installed (TSUNAGI_DRAND_REQUIRED=1)", False)
elif v is not None:
    B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []), v)
    check("with py_ecc: the sample day's round holds, both controls rejected", B["check"]["ok"] and B["check"]["next_round_rejected"]
          and B["check"]["altered_previous_rejected"])
    B = OV.beacon_step(J22.encode() + b"\n", getter(RELAY22, []), v, "2026-12-22")
    check("with py_ecc: 2026-12-22's real v1 round 6750589 holds", B["says"] == SAYS["held"] and B["check"]["signature_valid"])
    B = OV.beacon_step(S2.encode() + b"\n", getter({}, []), v, "2026-12-28")
    check("with py_ecc: the author's v2 sample holds from the log alone", B["says"] == SAYS["held"] and B["check"]["signature_valid"])
else:
    print("skip the BLS of py_ecc (not installed here; CI installs requirements/drand.txt)")
print("%d failed" % len(FAILS) if FAILS else "ALL PASS")
sys.exit(1 if FAILS else 0)
