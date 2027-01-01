#!/usr/bin/env python3
"""ReceiptOS N3, configuration reading, draft 2: rules 1 to 5, read from the text of the README in this directory.

    python3 -I read_draft2.py CLAIM CONFIG EVIDENCE RECEIPT REGISTRY

Prints one record (compact, sorted, no newline at the end) and exits 0. A file that does not match its descriptor gives a
transfer report instead, and exit 3: that is not a verdict, ask for a clean copy. Anything the rules do not cover exits 2.
Python 3.8 or later, standard library, no network. It shares no code with read_draft2.mjs.
"""
import hashlib
import json
import sys

PIN = "1aa7dea3e0fdfca1f30415f1d5f57acea82c5b5d9c9980364e5371bb59b133c7"
IN_ID = ("receipt_version", "decision", "state_snapshot", "registry", "runtime_config", "candidates", "gate_trace", "verdict",
         "execution")


class Unreadable(Exception):
    pass


def no_twins(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise Unreadable("a member name stands twice in one object")
    return d


LIMIT = 200          # levels of nesting, and digits of a number: far more than a receipt has, and the same in both readers


def number(kind):
    def read(text):
        if len(text) > LIMIT:
            raise Unreadable("a number of more than %d characters" % LIMIT)
        n = kind(text)
        # The encoding that is hashed is the one that Python writes. A number in another spelling (0.60, 6e-1) would be
        # hashed as something that is not in the file, and some spellings differ between languages (1.0, 1e-07).
        if json.dumps(n) != text or (kind is float and (n == int(n) or not 1e-4 <= abs(n) < 1e16)):
            raise Unreadable("the number %s is not in the one spelling that every reader writes" % text)
        return n
    return read


def refuse(text):
    raise Unreadable("%s is not a number in JSON" % text)


def load(raw):
    try:
        value = json.loads(raw.decode("ascii"), object_pairs_hook=no_twins, parse_int=number(int), parse_float=number(float),
                           parse_constant=refuse)
    except (ValueError, OverflowError, RecursionError) as e:
        raise Unreadable("not JSON in ASCII: %s" % e)
    level, depth = [value], 0
    while level:
        if depth > LIMIT:
            raise Unreadable("nested too deeply")
        level = [x for v in level if isinstance(v, (dict, list)) for x in (v.values() if isinstance(v, dict) else v)]
        depth += 1
    return value


def encode(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(claim_raw, config_raw, evidence_raw, receipt_raw, registry_raw):
    # Rule 1: the bytes are the ones that the evidence set describes.
    held = {"config": config_raw, "receipt": receipt_raw, "registry": registry_raw}
    evidence = load(evidence_raw)
    listed = {}
    for m in evidence["members"]:
        if m["id"] in listed:
            raise Unreadable("the evidence set lists %s twice" % m["id"])
        listed[m["id"]] = m
    if sorted(listed) != ["config", "receipt", "registry", "runtime"]:
        raise Unreadable("the evidence set does not list config, receipt, registry and runtime")
    r = listed["runtime"]
    if r.get("status") != "UNAVAILABLE" or r.get("reasonCode") != "WITHHELD_BY_DESIGN":
        raise Unreadable("this draft covers a runtime that is withheld by design")
    for name in ("config", "receipt", "registry"):
        m, raw = listed[name], held[name]
        if m.get("status") != "PRESENT":
            raise Unreadable("%s is not marked as present" % name)
        wrong = [k for k, v in (("byteLength", str(len(raw))), ("digest", sha(raw))) if m.get(k) != v]
        if wrong:
            return 3, {"transfer": "damaged", "member": name, "differs": wrong}
    # Rule 2: the record as it stands before any check.
    claim = load(claim_raw)
    if not isinstance(claim["receiptId"], str):
        raise Unreadable("the claim names no receipt")
    checks = {"receipt_digest": "never_ran", "registry_binding": "never_ran", "gate_trace": "never_ran", "selector_scores": "never_ran"}
    record = {"schema": "receiptos.n3.configuration-reading.draft2", "receiptId": claim["receiptId"], "evidenceSetDigest": sha(evidence_raw),
              "checks": checks, "computedReceiptId": None, "computedRegistryDigest": None, "selectorInvoked": False,
              "configurationBinding": {"embeddedEqualsPinned": None, "storedDigestEqualsRecomputed": None}}

    def stop(outcome, reason):
        record.update(outcome=outcome, reasonCode=reason)
        return 0, record

    # Rule 3: the pin is on the raw bytes of the external configuration.
    if sha(config_raw) != PIN:
        return stop("UNVERIFIABLE", "CONFIG_PIN_MISMATCH")
    # Rule 4: the receipt is the one that the claim names.
    receipt = load(receipt_raw)
    computed = "kvrx-" + sha(encode({k: receipt[k] for k in IN_ID if receipt.get(k) is not None}))
    record["computedReceiptId"] = computed
    if receipt.get("receipt_version") != "0.1" or computed != receipt.get("receipt_id") or computed != claim["receiptId"]:
        checks["receipt_digest"] = "failed"
        return stop("REFUTED", "RECEIPT_MISMATCH")
    checks["receipt_digest"] = "passed"
    # Rule 5: the whole embedded block, without its own config_digest, is the pinned configuration, and that digest is its own.
    block = receipt.get("runtime_config")
    if not isinstance(block, dict):
        raise Unreadable("the receipt has no runtime_config object")
    rest = {k: v for k, v in block.items() if k != "config_digest"}
    equal = encode(rest) == encode(load(config_raw))
    own = block.get("config_digest") == sha(encode(rest))
    record["configurationBinding"] = {"embeddedEqualsPinned": equal, "storedDigestEqualsRecomputed": own}
    if not (equal and own):
        return stop("REFUTED", "CONFIG_BINDING_MISMATCH")
    return stop("NOT_DECIDED", "DRAFT_SCOPE_ENDED")


def main(argv):
    if len(argv) != 5:
        print(__doc__, file=sys.stderr)
        return 2
    raw = []
    for path in argv:
        with open(path, "rb") as f:
            raw.append(f.read())
    try:
        code, out = read(*raw)
    except (Unreadable, KeyError, TypeError, AttributeError) as e:
        print("cannot be read under this draft: %s" % e, file=sys.stderr)
        return 2
    sys.stdout.write(encode(out).decode("ascii"))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
