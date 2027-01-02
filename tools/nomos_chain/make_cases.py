#!/usr/bin/env python3
"""New cases for readers of the NOMOS trust chain: an ALLOW bundle, a DENY bundle and a key set, made from a seed.

    python3 -I tools/nomos_chain/make_cases.py --seed <64 hex digits> --batch in.json --answers answers.json --notes notes.json

The rule is AgentNOMOS/nomos-trust-chain-verifier docs/verification.md: the table of 21 checks, the canonical JSON and the rule that a
number keeps the text it was written with, as they stand at 31322bf, and the table of the 24 places where the readable envelope repeats
the receipt, as their pull request 3 (5041d60) adds it. The answer of a case is the list of the checks that must not pass, by the names
in the first table. It is written down when the fault is put in, from those tables, and no reader is asked for it.

Everything is made here: no identifier, digest, address or key of a real bundle is used, and the keys exist for these cases only.
Same seed, same bytes. Standard library only."""
import argparse
import base64
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tsunagi"))
import fresh_cases as F  # noqa: E402

CHECKS = tuple("allow." + x for x in (
    "intent_digest_recomputes", "receipt_digest_recomputes", "kid_in_public_jwks", "ed25519_signature_valid", "receipt_binds_action_digest",
    "receipt_binds_policy", "receipt_binds_security_evidence", "receipt_binds_execution", "receipt_binds_response_hash", "receipt_binds_decision",
    "match_digest_recomputes", "payment_bound_in_action", "settlement_tx_present", "outcome_and_shadow_referenced")) + tuple("deny." + x for x in (
        "intent_digest_recomputes", "rule_recomputes", "refused_before_execution", "no_settlement_claimed", "counters_zero_delta", "non_execution_flags", "same_policy_as_allow"))
CORE = ("schema", "intent_id", "consumer_id", "subject_id", "requested_capability", "requested_action", "route", "method", "purpose", "constraints",
        "created_at", "expires_at", "nonce")
DOMAIN = b"nomos.execution.receipt.v1\x00"
FLAGS = ("execution_created", "settlement_created", "receipt_created", "outcome_created", "admission_decision_created")
LABEL = "abcdefghijklmnopqrstuvwxyz0123456789"
COUNTERS = ("execution", "execution_receipt", "decision", "decision_non_allow", "observation", "shadow_evaluation", "intent_accepted", "intent_offer_match",
            "intent_refusal", "x402_settlement_confirmed")


# Where the readable envelope of the ALLOW repeats a value of the receipt's document: the check that reads the place, and the place.
ENVELOPE = {"allow." + check: places.split() for check, places in {
    "intent_digest_recomputes": "verification/checks/0/expect",
    "receipt_digest_recomputes": "verification/checks/1/expect execution_trace/events/6/digest execution_trace/events/6/timestamp",
    "kid_in_public_jwks": "receipt/signing_kid receipt/signature_alg receipt/public_jwks_url",
    "match_digest_recomputes": "match/match_id match/match_digest match/offer_id match/offer_digest verification/checks/8/expect "
                               "execution_trace/events/1/reference execution_trace/events/1/digest execution_trace/events/2/digest",
    "receipt_binds_execution": "execution/status execution/backend_status_code execution/response_bytes execution_trace/events/5/reference execution_trace/events/5/timestamp",
    "receipt_binds_security_evidence": "execution_trace/events/3/digest execution_trace/events/3/timestamp",
    "receipt_binds_decision": "execution_trace/events/4/digest execution_trace/events/4/timestamp"}.items()}


class Lexeme:
    """A JSON number as the text it is written with."""
    def __init__(self, text):
        self.text = text


def written(v, d=None):
    """v as JSON text: canonical (names sorted, no space, nothing escaped that need not be) without d; with d, names in a drawn order and
    some space. A number keeps its text in both."""
    gap = (lambda: d.pick(("", "", " ", "\n  "))) if d else (lambda: "")
    if isinstance(v, Lexeme):
        return v.text
    if isinstance(v, dict):
        names = d.shuffled(list(v)) if d else sorted(v)
        return "{" + ",".join(gap() + json.dumps(k, ensure_ascii=False) + ":" + gap() + written(v[k], d) for k in names) + gap() + "}"
    if isinstance(v, list):
        return "[" + ",".join(gap() + written(x, d) for x in v) + gap() + "]"
    return json.dumps(v, ensure_ascii=False)


def digest(v):
    return "sha256:" + F.sha(written(v).encode("utf-8")).hex()


def other(d, v):
    """The digest or identifier v with one hex digit of it changed: what stands behind its last ":", "_" or "-", or behind ".k"."""
    at = max(v.rfind(x) + len(x) for x in (":", "_", "-", ".k") if x in v) if any(x in v for x in (":", "_", "-", ".k")) else 0
    return v[:at] + F.flip(d, v[at:])


def another_word(d, v):
    """v with one character of one of its labels changed for another that a label may hold, so that its form says nothing."""
    at = d.pick([i for i, c in enumerate(v.split(".example")[0]) if c in LABEL and not v.startswith("/v1/", i - 1) and not v.startswith("/v1/", i - 2)])
    return v[:at] + d.pick([c for c in LABEL if c != v[at]]) + v[at + 1:]


def moment(ms):
    return F.moment(ms)[:19] + ".%03dZ" % (ms % 1000)


# The faults: what is changed, and the checks of the table that must not pass then. A fault named in `made` is there when the bundle is
# made, so every digest and the signature are right for what it says; one in `after` changes a finished bundle.
def faults():
    a, d = (lambda *x: tuple("allow." + n for n in x)), (lambda *x: tuple("deny." + n for n in x))
    intent, receipt, key, sig = "intent_digest_recomputes", "receipt_digest_recomputes", "kid_in_public_jwks", "ed25519_signature_valid"
    return {
        "a word of the intent": a(intent), "the intent's own digest": a(intent), "the bundle's action digest": a(intent, "receipt_binds_action_digest"),
        "a word of the receipt": a(receipt, sig), "a number of the receipt written another way": a(receipt, sig),
        "the digest beside the receipt": a(receipt), "the digest in the envelope": a(receipt),
        "a key id the set does not hold": a(key, sig), "a key of another type": a(key, sig),
        "a signature by another key": a(sig), "one bit of the signature": a(sig), "a signature without the domain": a(sig),
        "a receipt for another action": a("receipt_binds_action_digest"), "another policy version": a("receipt_binds_policy"),
        "another policy digest": a("receipt_binds_policy"), "other evidence": a("receipt_binds_security_evidence"),
        "another execution": a("receipt_binds_execution"), "an execution that did not complete": a("receipt_binds_execution"),
        "another response": a("receipt_binds_response_hash"), "another decision": a("receipt_binds_decision"), "another decision digest": a("receipt_binds_decision"),
        "a match at another moment": a("match_digest_recomputes"), "a match with a reason code": a("match_digest_recomputes"), "a match that does not fit": a("match_digest_recomputes"),
        "another payment's key": a("payment_bound_in_action"), "another payer": a("payment_bound_in_action"),
        "a transaction hash cut short": a("settlement_tx_present"), "a transaction hash without 0x": a("settlement_tx_present"),
        "no outcome": a("outcome_and_shadow_referenced"), "no shadow": a("outcome_and_shadow_referenced"),
        "a word of the refused intent": d(intent), "the refused intent's action digest": d(intent),
        "a refusal of the right capability": d("rule_recomputes"), "a refusal on another route": d("rule_recomputes"),
        "a refusal that allows": d("refused_before_execution"), "a refusal with another status": d("refused_before_execution"), "a refusal at another layer": d("refused_before_execution"),
        "a payment in the refusal": d("no_settlement_claimed"), "a settlement in the refusal": d("no_settlement_claimed"),
        "a counter that moved": d("counters_zero_delta"), "no refusal counted": d("counters_zero_delta"), "two refusals counted": d("counters_zero_delta"),
        "something created": d("non_execution_flags"), "a refusal under another policy version": d("same_policy_as_allow"), "a refusal under another capability map": d("same_policy_as_allow"),
    }


FAULTS = {**faults(), **{"the envelope's " + place: (check,) for check, places in ENVELOPE.items() for place in places},
          "a signed digest in a place of the envelope that no table names": ("allow.receipt_digest_recomputes",)}


def misrepeat(d, bundle, place):
    """Changes the one value of the envelope at `place`, or takes it away: a path that leads nowhere does not agree either."""
    *road, last = place.split("/")
    for x in road:
        bundle = bundle[int(x) if isinstance(bundle, list) else x]
    v = bundle[last]
    if d.chance(1, 4):
        del bundle[last]
    elif isinstance(v, Lexeme):
        bundle[last] = Lexeme(str(int(v.text) + d.between(1, 9)))
    elif last == "timestamp":
        bundle[last] = v[:-4] + "%03dZ" % ((int(v[-4:-1]) + d.between(1, 999)) % 1000)
    elif last == "status":
        bundle[last] = d.pick(("EXECUTION_STARTED", "EXECUTION_FAILED"))
    elif last == "signature_alg":
        bundle[last] = d.pick(("EdDSA", "ES256", "ed25519"))
    elif last == "public_jwks_url":
        bundle[last] = another_word(d, v[:-len("/jwks.json")][len("https://"):]).join(("https://", "/jwks.json"))
    else:
        bundle[last] = other(d, v)


def make_triple(d, wrong):
    """(the ALLOW bundle, the DENY bundle, the key set) with the faults in `wrong`, as values."""
    w = set(wrong)
    sha = lambda: "sha256:" + d.hex(32)                       # noqa: E731
    name = lambda p: p + d.hex(16)                            # noqa: E731
    t0 = (1760000000 + d.below(10 ** 8)) * 1000 + d.below(1000)
    at = [t0 + d.between(1, 400) * k for k in range(1, 6)]
    signer, stranger = F.Key(d), F.Key(d)
    kid = "exr1_" + d.hex(8)
    capability, route = F.label(d).upper() + "_READ", "/v1/" + F.label(d) + "/" + F.label(d)
    consumer, subject = F.label(d) + "-" + F.label(d), F.label(d) + ".example"
    idem, payer = d.hex(16), "0x" + d.hex(20)
    words = d.pick(("", "", " \u00e9t\u00e9", " \u898b\u7a4d\u66f8", " \U0001f511", " a \"quoted\" word", " back\\slash"))

    def an_intent(cap, road, why, t):
        return {"schema": "nomos.intent.v1", "intent_id": name("int1_"), "consumer_id": consumer, "subject_id": subject, "requested_capability": cap,
                "requested_action": "READ", "route": road, "method": "GET", "purpose": why,
                "constraints": {"side_effects_allowed": False, "payment_allowed": False, "max_latency_ms": d.pick((None, Lexeme(str(d.between(50, 9000)))))},
                "created_at": moment(t)[:19] + "Z", "expires_at": moment(t + 120000)[:19] + "Z", "nonce": d.hex(16)}

    told = "chain test cid=%s pb=%s payer=%s%s" % (d.hex(8), F.flip(d, idem) if "another payment's key" in w else idem,
                                                  "0x" + F.flip(d, payer[2:]) if "another payer" in w else payer, words)
    intent = an_intent(capability, route, told, t0)
    action = digest({k: intent[k] for k in CORE})
    intent["intent_digest"] = action
    revision = d.between(1, 40)
    version, later = ("%s.r%d" % (moment(t0)[:10], x) for x in (revision, d.pick([x for x in range(1, 41) if x != revision])))
    policy = {"admission_policy_version": version, "admission_policy_digest": sha(), "capability_map_digest": sha()}
    evidence, response, execution, decision, decided = sha(), d.hex(32), name("exe1_"), name("adm1_"), sha()
    size, digits, power = str(d.between(20, 90000)), d.pick(("%d.%d0", "%d.%d")) % (d.between(1, 900), d.between(1, 99)), d.pick(("", "", "e1", "E-1"))

    bound = F.flip(d, action[7:]) if "a receipt for another action" in w else action[7:]
    ib = {"capability_id": capability, "intent_digest": "sha256:" + bound, "intent_id": intent["intent_id"], "match_id": name("mat1_"), "offer_digest": sha(), "offer_id": name("ofr1_")}
    match = {"schema": "nomos.intent_offer_match.v1", "task_fit": "TASK_FIT_MISMATCH" if "a match that does not fit" in w else "TASK_FIT_CONFIRMED",
             "reason_codes": ["OFFER_STALE"] if "a match with a reason code" in w else [], "matched_at": moment(at[0] + 1 if "a match at another moment" in w else at[0]), **ib}
    ib["match_digest"] = digest(match)
    state = d.pick(("EXECUTION_STARTED", "EXECUTION_FAILED", "")) if "an execution that did not complete" in w else "EXECUTION_COMPLETED"
    core = {"schema": "nomos.execution.receipt.v2", "action": "READ", "audience": F.label(d), "consumer_id": consumer, "subject_id": subject, "method": "GET", "route": route,
            "request_id": "rq-" + d.hex(8), "key_id": consumer + ".k" + d.hex(3), "previous_receipt_digest": sha(), "reason_codes": ["BACKEND_RESPONSE_RECEIVED"], "state": state,
            "policy_version": later if "another policy version" in w else policy["admission_policy_version"],
            "policy_digest": other(d, policy["admission_policy_digest"]) if "another policy digest" in w else policy["admission_policy_digest"],
            "evidence_digest": other(d, evidence) if "other evidence" in w else evidence,
            "execution_id": other(d, execution) if "another execution" in w else execution,
            "decision_id": other(d, decision) if "another decision" in w else decision,
            "decision_digest": other(d, decided) if "another decision digest" in w else decided,
            "backend": {"connection_count": Lexeme("1"), "contacted": True, "response_bytes": Lexeme(size), "status_code": Lexeme("200"),
                        "response_sha256": F.flip(d, response) if "another response" in w else response},
            "intent_binding": ib,
            "timing": {"started_at": moment(at[1]), "authorized_at": moment(at[1]), "backend_completed_at": moment(at[2]), "receipt_finalized_at": moment(at[3]), "duration_ms": Lexeme(digits + power)}}
    signed = (b"" if "a signature without the domain" in w else DOMAIN) + written(core).encode("utf-8")
    value = bytearray((stranger if "a signature by another key" in w else signer).sign(signed))
    if "one bit of the signature" in w:
        value[d.below(32)] ^= 1 << d.below(8)
    whole = digest(core)
    said = json.loads(written(core))          # what the envelope repeats is the signed text, whatever a fault does to either of the two below
    beside = other(d, whole) if "the digest beside the receipt" in w else whole
    jwks_url = "https://%s/jwks.json" % subject
    held = "exr1_" + d.hex(8) if "a key id the set does not hold" in w else kid
    jwk = {"kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "use": "sig", "kid": held, "x": F.b64u(signer.public)}
    if "a key of another type" in w:
        jwk.update(d.pick(({"crv": "X25519"}, {"kty": "EC"}, {"crv": "Ed448"})))
    extra = {"kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "use": "sig", "kid": "exr1_" + d.hex(8), "x": F.b64u(F.Key(d).public)}

    if "a word of the receipt" in w:
        k = d.pick(("audience", "request_id", "key_id"))
        core[k] = another_word(d, core[k]) if k == "audience" else other(d, core[k])
    if "a number of the receipt written another way" in w:
        core["timing"]["duration_ms"] = Lexeme(digits[:-1] + power if digits.endswith("0") and len(digits.split(".")[1]) > 1 else digits + "0" + power)
    if "a word of the intent" in w:
        k = d.pick(("consumer_id", "subject_id", "route", "nonce", "intent_id"))
        intent[k] = other(d, intent[k]) if k in ("nonce", "intent_id") else another_word(d, intent[k])
    if "the intent's own digest" in w:
        intent["intent_digest"] = other(d, action)
    tx = d.hex(32)
    allow = {
        "schema": "nomos.reproducibility.allow_reference.v1", "case_type": "ALLOW_REFERENCE", "generated_at": moment(at[4])[:19] + "Z",
        "request": {"method": "POST", "action_digest": other(d, action) if "the bundle's action digest" in w else action, "intent_document": intent},
        "payment": {"network": "eip155:8453", "asset": "USDC", "amount_atomic": "1000", "payer": payer, "settlement_status": "success", "binding": {"idem_key": idem},
                    "settlement_tx": tx if "a transaction hash without 0x" in w else "0x" + (tx[:-1] if "a transaction hash cut short" in w else tx)},
        "policy": policy, "security_evidence": {"evidence_digest": evidence},
        "match": {"match_id": ib["match_id"], "matched_at": moment(at[0]), "match_digest": ib["match_digest"], "offer_id": ib["offer_id"], "offer_digest": ib["offer_digest"], "task_fit": "TASK_FIT_CONFIRMED"},
        "authorization": {"decision_id": decision, "result": "ALLOW_READ_ONLY", "decision_digest": decided},
        "execution": {"execution_id": execution, "status": state, "response_sha256": response, "backend_status_code": Lexeme("200"), "response_bytes": Lexeme(size)},
        "receipt": {"receipt_digest": other(d, whole) if "the digest in the envelope" in w else whole, "signing_kid": kid, "signature_alg": "Ed25519", "public_jwks_url": jwks_url,
                    "document": {"schema": "nomos.execution.receipt.v2", "receipt": core, "receipt_digest": beside, "signature_state": "SIGNED", "verification": {"jwks_url": jwks_url},
                                 "signature": {"alg": "Ed25519", "kid": kid, "value": base64.b64encode(bytes(value)).decode("ascii")}}},
        "outcome": {"outcome_id": "" if "no outcome" in w else name("obs1_"), "status": "OBSERVED"}, "governance": {"shadow_reference": "" if "no shadow" in w else name("shd1_")},
        "verification": {"checks": [{"id": i, "expect": e} for i, e in (
            ("intent_digest_recomputes", ib["intent_digest"]), ("receipt_digest_recomputes", beside), ("ed25519_signature_valid", True), ("receipt_binds_action_digest", True),
            ("receipt_binds_policy", True), ("receipt_binds_security_evidence", True), ("receipt_binds_execution", True), ("receipt_binds_response", True),
            ("match_digest_recomputes", ib["match_digest"]), ("payment_bound_in_action", True))]},
        "execution_trace": {"events": [{"event": e, "timestamp": t, "reference": r, "digest": g} for e, t, r, g in (
            ("payment_verified", moment(at[0]), "cid", None), ("intent_bound", intent["created_at"], ib["intent_id"], ib["intent_digest"]),
            ("offer_bound", moment(at[0]), "offer", ib["match_digest"]), ("security_evidence_verified", said["timing"]["authorized_at"], "gate", said["evidence_digest"]),
            ("admission_decided", said["timing"]["authorized_at"], "admission", said["decision_digest"]),
            ("execution_completed", said["timing"]["backend_completed_at"], said["execution_id"], None), ("receipt_signed", said["timing"]["receipt_finalized_at"], "receipt", beside))]}}

    ref = an_intent(capability if "a refusal of the right capability" in w else capability[:-5] + "_EXPORT", another_word(d, route) if "a refusal on another route" in w else route,
                    "refused on purpose cid=" + d.hex(8) + words, t0 + d.between(10 ** 6, 10 ** 8))
    no = digest({k: ref[k] for k in CORE})
    ref["intent_digest"] = no
    if "a word of the refused intent" in w:
        k = d.pick(("consumer_id", "subject_id", "purpose", "nonce"))
        ref[k] = other(d, ref[k]) if k == "nonce" else another_word(d, ref[k]) if k != "purpose" else ref[k][:23] + F.flip(d, ref[k][23:39]) + ref[k][39:]
    if "the refused intent's action digest" in w:
        no = other(d, no)
    moved = d.pick([c for c in COUNTERS if c != "intent_refusal"]) if "a counter that moved" in w else None
    grew = 0 if "no refusal counted" in w else 2 if "two refusals counted" in w else 1
    counters = {}
    for c in COUNTERS:
        before, by = d.below(9000), d.between(1, 3) if c == moved else grew if c == "intent_refusal" else 0
        counters[c] = {"before": Lexeme(str(before)), "after": Lexeme(str(before + by)), "delta": Lexeme(str(by))}
    created = d.pick(FLAGS) if "something created" in w else None
    status = d.pick(("200", "402", "500")) if "a refusal with another status" in w else "403"
    deny = {
        "schema": "nomos.reproducibility.deny_reference.v1", "case_type": "DENY_REFERENCE", "generated_at": ref["expires_at"],
        "request": {"action_digest": no, "intent_document": ref}, "payment": {"involved": "a payment in the refusal" in w, "note": "no payment was made"},
        "policy": {"admission_policy_version": later if "a refusal under another policy version" in w else policy["admission_policy_version"], "admission_policy_digest": policy["admission_policy_digest"],
                   "capability_map_digest": other(d, policy["capability_map_digest"]) if "a refusal under another capability map" in w else policy["capability_map_digest"]},
        "policy_evaluation": {"decision": d.pick(("ALLOWED", "REFUSED_LATER", "")) if "a refusal that allows" in w else "REFUSED", "task_fit": "TASK_FIT_MISMATCH", "http_status": Lexeme(status),
                              "response_body": {"error": "TASK_FIT_MISMATCH", "request_id": "rq-" + d.hex(8), "layer": d.pick(("nomos-admission", "gateway", "")) if "a refusal at another layer" in w else "nomos-intent"}},
        "non_execution": {**{k: k == created for k in FLAGS}, "counters": counters},
        "verification": {"checks": [{"id": "deny_intent_digest_recomputes", "expect": no}] + [{"id": i, "expect": True} for i in ("deny_rule_recomputes", "deny_no_settlement_claimed", "deny_precedes_execution")]}}
    if "a settlement in the refusal" in w:
        deny[d.pick(("payment", "non_execution", "policy_evaluation"))]["settlement_tx"] = "0x" + d.hex(32)
    for place in (x for places in ENVELOPE.values() for x in places):
        if "the envelope's " + place in w:
            misrepeat(d, allow, place)
    # A digest in a place that no table names is fine as long as the receipt does not hold it too, so most bundles have one.
    repeated = "a signed digest in a place of the envelope that no table names" in w
    if repeated or d.chance(2, 3):
        allow[d.pick(("security_evidence", "authorization", "outcome", "governance"))][d.pick(("digest", "source", "ref"))] = sha() if not repeated else d.pick(
            (beside, ib["offer_digest"], *(core[k] for k in ("evidence_digest", "decision_digest", "previous_receipt_digest"))))
    return allow, deny, {"keys": d.shuffled([jwk, extra])}


ALONE, PAIRS = 8, 12      # bundles with nothing wrong, and with two faults


def make(seed):
    """(answers {name: the checks that must not pass}, batch [{name, allow, deny, jwks}], notes {name: what the case is}). Each fault
    alone, pairs of faults that touch no check in common, and bundles with nothing wrong."""
    d = F.Draw(seed, "nomos-trust-chain-21-checks")
    cases = [(f,) for f in FAULTS] + [()] * ALONE
    while len(cases) < len(FAULTS) + ALONE + PAIRS:
        a, b = sorted(d.shuffled(list(FAULTS))[:2])
        if not set(FAULTS[a]) & set(FAULTS[b]) and (a, b) not in cases:
            cases.append((a, b))
    answers, batch, notes = {}, [], {}
    for i, c in enumerate(d.shuffled(cases)):
        n = "n%02d" % i
        allow, deny, jwks = make_triple(d, c)
        batch.append({"name": n, "allow": written(allow, d), "deny": written(deny, d), "jwks": written(jwks, d)})
        answers[n] = [x for x in CHECKS if any(x in FAULTS[f] for f in c)]
        notes[n] = "; and ".join(c) or "nothing wrong"
    return answers, batch, notes


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--seed", required=True)
    for x in ("batch", "answers", "notes"):
        a.add_argument("--" + x, required=x == "batch")
    a = a.parse_args()
    answers, batch, notes = make(a.seed)
    for path, v in ((a.batch, {"cases": batch}), (a.answers, answers), (a.notes, notes)):
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(v, f, ensure_ascii=False, indent=1, sort_keys=True)
                f.write("\n")
    print("%d cases, %d of them with nothing wrong" % (len(batch), sum(not v for v in answers.values())))


if __name__ == "__main__":
    main()
