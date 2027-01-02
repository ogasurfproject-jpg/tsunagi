#!/usr/bin/env python3
"""This project's reader of a NOMOS trust chain: which of the 21 checks do not pass.

    python3 tools/nomos_chain/reader.py in.json out.json

Written from docs/verification.md of AgentNOMOS/nomos-trust-chain-verifier, at 31322bf and with the envelope table of their pull
request 3 (5041d60). We had read their program too, so this is not a blind reading. It shares no code with theirs and none with make_cases.py. Needs the `cryptography` package for the one signature."""
import base64
import hashlib
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

INTENT = "schema intent_id consumer_id subject_id requested_capability requested_action route method purpose constraints created_at expires_at nonce".split()


# The envelope table, by check: what the readable part of the ALLOW says at the left has to be what the receipt's document says at the right.
SAID_TWICE = {
    "intent_digest_recomputes": {"verification.checks.0.expect": "receipt.intent_binding.intent_digest"},
    "receipt_digest_recomputes": {"verification.checks.1.expect": "receipt_digest", "execution_trace.events.6.digest": "receipt_digest",
                                  "execution_trace.events.6.timestamp": "receipt.timing.receipt_finalized_at"},
    "kid_in_public_jwks": {"receipt.signing_kid": "signature.kid", "receipt.signature_alg": "signature.alg", "receipt.public_jwks_url": "verification.jwks_url"},
    "match_digest_recomputes": {
        "match.match_id": "receipt.intent_binding.match_id", "match.match_digest": "receipt.intent_binding.match_digest",
        "match.offer_id": "receipt.intent_binding.offer_id", "match.offer_digest": "receipt.intent_binding.offer_digest",
        "verification.checks.8.expect": "receipt.intent_binding.match_digest", "execution_trace.events.1.reference": "receipt.intent_binding.intent_id",
        "execution_trace.events.1.digest": "receipt.intent_binding.intent_digest", "execution_trace.events.2.digest": "receipt.intent_binding.match_digest"},
    "receipt_binds_execution": {
        "execution.status": "receipt.state", "execution.backend_status_code": "receipt.backend.status_code", "execution.response_bytes": "receipt.backend.response_bytes",
        "execution_trace.events.5.reference": "receipt.execution_id", "execution_trace.events.5.timestamp": "receipt.timing.backend_completed_at"},
    "receipt_binds_security_evidence": {"execution_trace.events.3.digest": "receipt.evidence_digest", "execution_trace.events.3.timestamp": "receipt.timing.authorized_at"},
    "receipt_binds_decision": {"execution_trace.events.4.digest": "receipt.decision_digest", "execution_trace.events.4.timestamp": "receipt.timing.authorized_at"}}
# Where the first table itself has the envelope name an identifier or a digest of the receipt.
NAMED = set("""request.action_digest request.intent_document.intent_digest request.intent_document.intent_id policy.admission_policy_digest
    security_evidence.evidence_digest authorization.decision_id authorization.decision_digest execution.execution_id execution.response_sha256
    receipt.receipt_digest""".split()).union(*SAID_TWICE.values())
SHAPED = re.compile("sha256:[0-9a-f]{64}|0x[0-9a-f]{64}|[a-z]{3}1_.+")


class Number(str):
    """A number, kept as the text it was written with."""


def read(text):
    return json.loads(text, parse_int=Number, parse_float=Number)


def canon(v):
    if isinstance(v, Number):
        return str.__str__(v)
    if isinstance(v, dict):
        return "{%s}" % ",".join("%s:%s" % (json.dumps(k, ensure_ascii=False), canon(v[k])) for k in sorted(v))
    if isinstance(v, list):
        return "[%s]" % ",".join(map(canon, v))
    return json.dumps(v, ensure_ascii=False)


def sha(v):
    return "sha256:" + hashlib.sha256(canon(v).encode("utf-8")).hexdigest()


def texts(v):
    if isinstance(v, dict):
        for k, x in v.items():
            yield k
            yield from texts(x)
    elif isinstance(v, list):
        for x in v:
            yield from texts(x)
    elif isinstance(v, str):
        yield v


def leaves(v, at=""):
    """{where: the value there as text} of everything in v that holds nothing else."""
    inside = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else None
    if inside is None:
        return {at: str(v)}
    return {k: x for key, y in inside for k, x in leaves(y, "%s.%s" % (at, key) if at else str(key)).items()}


def signature_holds(jwk, signature, core):
    try:
        raw = base64.urlsafe_b64decode(jwk["x"] + "=" * (-len(jwk["x"]) % 4))
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(signature, validate=True), b"nomos.execution.receipt.v1\x00" + canon(core).encode("utf-8"))
        return True
    except (InvalidSignature, ValueError):
        return False


def not_passing(allow, deny, jwks):
    request, document, purpose = allow["request"], allow["receipt"]["document"], allow["request"]["intent_document"]["purpose"]
    intent, core, pay = request["intent_document"], document["receipt"], allow["payment"]
    bind, policy, run = core["intent_binding"], allow["policy"], allow["execution"]
    key = next((k for k in jwks["keys"] if (k.get("kid"), k.get("kty"), k.get("crv")) == (document["signature"]["kid"], "OKP", "Ed25519")), None)
    fit = {"schema": "nomos.intent_offer_match.v1", "task_fit": "TASK_FIT_CONFIRMED", "reason_codes": [], "matched_at": allow["match"]["matched_at"],
           **{k: bind[k] for k in ("match_id", "intent_id", "intent_digest", "offer_id", "offer_digest", "capability_id")}}
    ref, outcome, stores = deny["request"]["intent_document"], deny["policy_evaluation"], deny["non_execution"]
    deltas = {k: v["delta"] for k, v in stores["counters"].items()}
    passes = {
        "allow.intent_digest_recomputes": sha({k: intent[k] for k in INTENT}) == intent["intent_digest"] == request["action_digest"],
        "allow.receipt_digest_recomputes": sha(core) == document["receipt_digest"] == allow["receipt"]["receipt_digest"],
        "allow.kid_in_public_jwks": key is not None,
        "allow.ed25519_signature_valid": key is not None and signature_holds(key, document["signature"]["value"], core),
        "allow.receipt_binds_action_digest": bind["intent_digest"] == request["action_digest"],
        "allow.receipt_binds_policy": (core["policy_version"], core["policy_digest"]) == (policy["admission_policy_version"], policy["admission_policy_digest"]),
        "allow.receipt_binds_security_evidence": core["evidence_digest"] == allow["security_evidence"]["evidence_digest"],
        "allow.receipt_binds_execution": core["execution_id"] == run["execution_id"] and core["state"] == "EXECUTION_COMPLETED",
        "allow.receipt_binds_response_hash": core["backend"]["response_sha256"] == run["response_sha256"],
        "allow.receipt_binds_decision": (core["decision_id"], core["decision_digest"]) == (allow["authorization"]["decision_id"], allow["authorization"]["decision_digest"]),
        "allow.match_digest_recomputes": sha(fit) == bind["match_digest"],
        "allow.payment_bound_in_action": pay["binding"]["idem_key"] in purpose and pay["payer"].lower() in purpose.lower(),
        "allow.settlement_tx_present": bool(re.fullmatch("0x[0-9a-fA-F]{64}", pay["settlement_tx"])),
        "allow.outcome_and_shadow_referenced": bool(allow["outcome"]["outcome_id"] and allow["governance"]["shadow_reference"]),
        "deny.intent_digest_recomputes": sha({k: ref[k] for k in INTENT}) == ref["intent_digest"] == deny["request"]["action_digest"],
        "deny.rule_recomputes": ref["requested_capability"] != bind["capability_id"] and ref["route"] == core["route"],
        "deny.refused_before_execution": (outcome["decision"], outcome["response_body"]["layer"], outcome["http_status"]) == ("REFUSED", "nomos-intent", "403"),
        "deny.no_settlement_claimed": deny["payment"]["involved"] is False and not any("settlement_tx" in x for x in texts(deny)),
        "deny.counters_zero_delta": deltas.pop("intent_refusal") == "1" and set(deltas.values()) == {"0"},
        "deny.non_execution_flags": not any(stores[k] for k in ("execution_created", "settlement_created", "receipt_created", "outcome_created", "admission_decision_created")),
        "deny.same_policy_as_allow": all(deny["policy"][k] == policy[k] for k in ("admission_policy_version", "capability_map_digest")),
    }
    signed = leaves(document)
    shown = {k: x for k, x in leaves(allow).items() if not k.startswith("receipt.document.")}
    for check, places in SAID_TWICE.items():
        passes["allow." + check] &= all(here in shown and there in signed and shown[here] == signed[there] for here, there in places.items())
    passes["allow.receipt_digest_recomputes"] &= not any(x in signed.values() for k, x in shown.items() if k not in NAMED and SHAPED.fullmatch(x))
    return [k for k, ok in passes.items() if not ok]


def main(source, target):
    with open(source, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    with open(target, "w", encoding="utf-8") as f:
        json.dump({c["name"]: not_passing(read(c["allow"]), read(c["deny"]), json.loads(c["jwks"])) for c in cases}, f, indent=1, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
