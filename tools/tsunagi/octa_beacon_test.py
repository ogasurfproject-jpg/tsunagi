#!/usr/bin/env python3
"""Step 11 of octa_vlc.py (the drand beacon in a journal's EPOCH_START), offline. The beacon is the real one of OCTA's
sample day (vlc-1 c3799e9, examples/beacon-sample/, MIT), and the previous signature drand's round 6746005. The BLS is
an oracle that holds for exactly that round, and py_ecc as well when it is installed (TSUNAGI_DRAND_REQUIRED=1 makes
py_ecc required, as the workflows that install requirements/drand.txt set it)."""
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

wrong = json.dumps({"round": 6746004, "signature": PREV}).encode()
B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: (200, wrong)}, []), O)
check("a relay answer for another round is not used", not B["check"]["ok"] and B["previous_signature"] is None
      and "no_previous_signature" in B["check"]["problems"] and any("not round 6746005" in p for p in B["problems"]))

B = OV.beacon_step(journal(BEACON), getter({OV.DRAND_RELAY % 6746005: LV.NetError("down")}, []), O)
check("the relay down: written down, not held", not B["check"]["ok"] and any("could not be read" in p for p in B["problems"]))

B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV[:-2] + ("00" if PREV[-2:] != "00" else "01"))), getter({}, []), O)
check("a wrong previous signature in the beacon: the signature does not hold", B["check"]["signature_checked"] and B["check"]["signature_valid"] is False and not B["check"]["ok"])

B = OV.beacon_step(journal(dict(BEACON, chain_hash="ab" * 32)), getter({}, []), O)
check("another network: not checked, said so", B["check"] is None and B["problems"] and "not drand's default network" in B["problems"][0])

check("a journal without a beacon has no step 11", OV.beacon_step(journal(None), getter({}, []), O) is None)

keep, OV.DRAND_VERIFY = OV.DRAND_VERIFY, None
B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []))
OV.DRAND_VERIFY = keep
check("without py_ecc the signature is never said to hold", not B["check"]["ok"] and not B["check"]["signature_checked"]
      and B["check"]["signature_valid"] is None and "signature_not_checked:install nenrin-verify[drand]" in B["check"]["problems"])

row = {"status": "ran", "beacon": {"journal": OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []), O)}}
check("the summary names the round and that it held", "journal beacon round 6746006: held" in (OV._beacon_word(row) or ""))

v = DB.py_ecc_verify()
if v is None and os.environ.get("TSUNAGI_DRAND_REQUIRED") == "1":
    check("py_ecc is installed (TSUNAGI_DRAND_REQUIRED=1)", False)
elif v is not None:
    B = OV.beacon_step(journal(dict(BEACON, previous_signature=PREV)), getter({}, []), v)
    check("with py_ecc: the sample day's round holds, both controls rejected", B["check"]["ok"] and B["check"]["next_round_rejected"]
          and B["check"]["altered_previous_rejected"])
else:
    print("skip the BLS of py_ecc (not installed here; CI installs requirements/drand.txt)")
print("%d failed" % len(FAILS) if FAILS else "ALL PASS")
sys.exit(1 if FAILS else 0)
