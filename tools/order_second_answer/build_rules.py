"""Makes rules.json from the table below and from the protocol texts at their pinned commits (SPEC.md beside this file).

    python3 build_rules.py --texts DIR           writes rules.json; DIR holds one clone per repository, as owner_name
    python3 build_rules.py --texts DIR --check   compares rules.json with what this file makes

Each source names its first and its last line by the words they hold, and those words have to be in the file once. The
line numbers in rules.json are found here and not typed.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = "2026-12-26"
REPOS = {
    "acp": ("agentic-commerce-protocol/agentic-commerce-protocol", "7fdd78df677a94dce04c770644b0fbbb1401272b"),
    "ucp": ("Universal-Commerce-Protocol/ucp", "7358f35d075dcd28e4a4898d528c2897965160bf"),
    "ap2": ("google-agentic-commerce/AP2", "e1ea56db72a6385bce3e5c1112b3a56ce60acb43"),
    "x402": ("x402-foundation/x402", "263719706042a1472d96b04ff0bc202bf4c60035"),
    "mpp": ("tempoxyz/mpp-specs", "79040523362718e3c864c9465b7725e985406e73"),
    "ietf": ("ietf-wg-httpapi/idempotency", "67864a221b7a59435d19b61f15a395a0031b02b8"),
}
CHECKOUT, PAY, AUTH = "rfcs/rfc.agentic_checkout.md", "rfcs/rfc.delegate_payment.md", "rfcs/rfc.delegate_authentication.md"
SIGN, OVER, CO = ("docs/specification/signatures.md", "docs/specification/overview/index.md",
                  "docs/specification/shopping/checkout/index.md")
CORE, CARD = "specs/core/draft-httpauth-payment-01.md", "specs/methods/card/draft-card-charge-00.md"
NEAR = "specs/methods/nearintents/draft-nearintents-session-00.md"
PID, X402, BATCH = ("specs/extensions/payment_identifier.md", "specs/x402-specification-v2.md",
                    "specs/schemes/batch-settlement/scheme_batch_settlement_svm.md")
AUTHZ, AP2 = "docs/ap2/agent_authorization.md", "docs/ap2/specification.md"
IDEM = "draft-ietf-httpapi-idempotency-key-header.md"

# name: (repository, path, words of the first line, words of the last line)
SOURCES = {
    "acp-replay": ("acp", CHECKOUT, "### 6.3 Replay Behavior", "header `Idempotent-Replayed: true`"),
    "acp-errors": ("acp", CHECKOUT, "### 6.4 Error Responses", "| `idempotency_in_flight` | Yes"),
    "acp-5xx": ("acp", CHECKOUT, "### 6.5 Server Error Caching", "as a **fresh request**"),
    "acp-read": ("acp", CHECKOUT, "3. **Retrieve**", "3. **Retrieve**"),
    "acp-mcp": ("acp", "docs/mcp-binding.md", "useful error semantics are in ACP's `Error` object", "JSON-RPC error code. Clients that display"),
    "acp-pay-replay": ("acp", PAY, "### 5.3 Replay Behavior", "header `Idempotent-Replayed: true`"),
    "acp-pay-errors": ("acp", PAY, "### 5.4 Error Responses", "| `idempotency_in_flight` | Yes"),
    "acp-pay-conflict": ("acp", PAY, "- `409` idempotency conflict", "- `409` idempotency conflict"),
    "acp-pay-5xx": ("acp", PAY, "### 5.5 Server Error Caching", "as a **fresh request**"),
    "acp-auth": ("acp", AUTH, "## 7. Idempotency & Retries", '"code": "idempotency_conflict"'),
    "ucp-keys": ("ucp", SIGN, "**Idempotency Key Requirements:**", "**On storage failure**"),
    "ucp-same": ("ucp", SIGN, "**Payload Matching:** Businesses", "other change to the request body."),
    "ucp-errors": ("ucp", OVER, "**Protocol Errors:**", "responses."),
    "ucp-running": ("ucp", CO, "`complete_in_progress` means Complete Checkout was accepted", "| Complete Checkout | The Platform **MUST NOT** start"),
    "ucp-lost": ("ucp", CO, "The Platform **MUST NOT** use Complete Checkout to poll", "key. The Platform **MUST NOT** use a new idempotency key"),
    "ap2-receipt": ("ap2", AUTHZ, "Upon acceptance or rejection of the Mandate", "indicating the result of the action authorization"),
    "ap2-one": ("ap2", AP2, "Shopping Agents MUST NOT present any subsequent", "prevent an Agent approving multiple"),
    "ap2-schema": ("ap2", "code/sdk/schemas/ap2/types/receipt_status.json", '"enum": [', '"Error"'),
    "x402-id": ("x402", PID, "## Idempotency Behavior", "Return 400 Bad Request"),
    "x402-client": ("x402", PID, "- **Client**: Generates unique `id`", "- **Client**: Generates unique `id`"),
    "x402-pending": ("x402", X402, "- **`settlement_pending`**", "- **`settlement_pending`**"),
    "x402-response": ("x402", X402, "### 5.3 SettlementResponse Schema", "| `transaction` | `string`"),
    "x402-batch": ("x402", BATCH, "replay defense. Reuse of a running or completed", "a lost response SHOULD use the payment identifier extension."),
    "mpp-key": ("mpp", CORE, "For non-idempotent methods (POST, PUT, DELETE)", "successful request without re-executing"),
    "mpp-used": ("mpp", CORE, "| Unknown or already-used challenge `id`", "| Unknown or already-used challenge `id`"),
    "mpp-401": ("mpp", CORE, "A 401 never follows settlement", "challenge has not expired. This lets a client"),
    "mpp-403": ("mpp", CORE, "A 403 does not by itself tell the client", "credential to recover from a 403"),
    "mpp-gone": ("mpp", CORE, "When a Credential passes validation but the resource no longer exists", "respond 404 or 410 without a Challenge"),
    "mpp-card": ("mpp", CARD, "Replay behavior:", "HTTP 409 Conflict."),
    "mpp-near": ("mpp", NEAR, "finds an `in progress` record MUST NOT execute", "HTTP 409 Conflict. A reuse of the key"),
    "ietf-errors-422": ("ietf", IDEM, "If there is an attempt to reuse an idempotency key", "If there is an attempt to reuse an idempotency key"),
    "ietf-errors-409": ("ietf", IDEM, "If the request is retried, while the original request", "If the request is retried, while the original request"),
    "ietf-done": ("ietf", IDEM, "The request was retried after the original request completed", "The request was retried after the original request completed"),
    "ietf-retry": ("ietf", IDEM, "Clients MUST correct the requests (with the exception of 409", "Clients MUST correct the requests (with the exception of 409"),
}

WHERE = {
    "acp/checkout/http": "ACP, Agentic Checkout over HTTP",
    "acp/checkout/mcp": "ACP, Agentic Checkout as MCP tools",
    "acp/delegate-payment/http": "ACP, Delegate Payment",
    "acp/delegate-authentication/http": "ACP, Delegate Authentication",
    "ucp/checkout/http": "UCP, Checkout over REST",
    "ucp/checkout/mcp": "UCP, Checkout as MCP tools",
    "x402/payment-identifier": "x402, a request that carries a payment identifier",
    "x402/settle": "x402, a settlement response (the body of /settle, or the PAYMENT-RESPONSE header decoded)",
    "x402/batch-settlement-svm": "x402, the batch settlement scheme on Solana, a settlement response",
    "mpp/core": "MPP, a paid request under the core text",
    "mpp/card-charge": "MPP, the card charge method",
    "mpp/nearintents-session": "MPP, the NEAR Intents session method",
    "ap2/receipt": "AP2, the payload of a mandate receipt whose signature has been checked",
    "ietf/idempotency-key-09": "Any service that follows draft-ietf-httpapi-idempotency-key-header-09",
}
MEANS = {
    "answered": "A normal answer. If the first request was finished, this is its answer again.",
    "first_answer": "The answer to the first request, given again, and it says so.",
    "still_running": "The first request is still being worked on.",
    "key_used_elsewhere": "This key belongs to a request that the other side reads as a different one.",
    "key_missing": "The request carried no key, and nothing was done.",
    "already_taken": "A request with this id is running or done. This is not its answer.",
    "attempt_failed": "The earlier attempt was processed and failed.",
    "rejected": "The other side refused, in a receipt it signed.",
    "not_taken": "Refused before anything was taken.",
    "unconfirmed": "The payment may or may not have gone through.",
    "spent_or_unknown": "The challenge was used before, or the server does not know it.",
    "no_answer": "Nothing came back.",
    "unclear": "The text does not say what this means, or it says two things.",
}
NEXT = {
    "use": "Read this as the answer to your request.",
    "send_same": "Send the identical request again under the same key.",
    "wait_then_send_same": "Wait (Retry-After, when it is there), then send the identical request again under the same key.",
    "ask_first": "Send nothing that could have an effect. Find out what became of the first request.",
    "stop": "Do not send this request again, under this key or a new one. Compare it with what you sent first. If it is the same order, ask what became of the first request.",
    "start_over": "Nothing is outstanding. A new attempt is a new purchase decision, with its own key, challenge or mandate.",
    "hold": "Send nothing, and wait for word about the first request.",
}

# What has to hold before a rule's step may be taken. The answer does not show it, so the agent has to know it from elsewhere.
NEEDS = {
    "remembered": "The store still keeps what it did under this key. Either the time it promises has not passed, or it says so.",
    "still_valid": "The payment authorization or challenge inside the request has not expired.",
}
# Rules whose own step waits for that: (what it needs, the step then, whether the text gives that step). The rule's `next` is the
# step without it, so somebody who reads `next` and nothing else is on the safe side.
IF_KNOWN = {"x402-id-lost": (["remembered", "still_valid"], "send_same", True), "mpp-401": (["still_valid"], "send_same", True)}

# what may be sent for the same order after each next step
MAY_SEND = {"use": "no", "send_same": "same_key", "wait_then_send_same": "after_wait", "ask_first": "no", "stop": "no",
            "start_over": "new", "hold": "no"}

HTTP = ("acp/checkout/http",)
# (id, where, when, means, next, whether the text itself gives the next step, sources, note)
RULES = [
    ("acp-key-missing", HTTP, {"status": [400], "code": ["idempotency_key_required"]}, "key_missing", "send_same", True, ["acp-errors"],
     "Add the key, then send."),
    ("acp-conflict", HTTP, {"status": [422], "code": ["idempotency_conflict"]}, "key_used_elsewhere", "stop", True, ["acp-errors"], None),
    ("acp-running", HTTP, {"status": [409], "code": ["idempotency_in_flight"]}, "still_running", "wait_then_send_same", True, ["acp-errors"], None),
    ("acp-replayed", HTTP, {"status": ["2xx"], "header": ["idempotent-replayed", "true"]}, "first_answer", "use", True, ["acp-replay"], None),
    ("acp-answered", HTTP, {"status": ["2xx"]}, "answered", "use", True, ["acp-replay"], "The header that marks a replay is a SHOULD."),
    ("acp-5xx", HTTP, {"status": ["5xx"]}, "unclear", "ask_first", False, ["acp-5xx", "acp-read"],
     "The same key runs again after a 5xx. If the first request took the payment before it failed, it could be taken twice."),
    ("acp-lost", HTTP, {"no_answer": True}, "no_answer", "ask_first", False, ["acp-read"], None),
    ("acp-mcp-key-missing", ("acp/checkout/mcp",), {"code": ["idempotency_key_required"]}, "key_missing", "send_same", True, ["acp-errors", "acp-mcp"],
     "Add meta.idempotency_key, then send."),
    ("acp-mcp-conflict", ("acp/checkout/mcp",), {"code": ["idempotency_conflict"]}, "key_used_elsewhere", "stop", True, ["acp-errors", "acp-mcp"], None),
    ("acp-mcp-running", ("acp/checkout/mcp",), {"code": ["idempotency_in_flight"]}, "still_running", "wait_then_send_same", True, ["acp-errors", "acp-mcp"], None),
    ("acp-mcp-answered", ("acp/checkout/mcp",), {"has": ["result"]}, "answered", "use", True, ["acp-replay"], None),
    ("acp-mcp-lost", ("acp/checkout/mcp",), {"no_answer": True}, "no_answer", "ask_first", False, ["acp-read"], None),
    ("acp-pay-key-missing", ("acp/delegate-payment/http",), {"status": [400], "code": ["idempotency_key_required"]}, "key_missing", "send_same", True,
     ["acp-pay-errors"], "Add the key, then send."),
    ("acp-pay-conflict", ("acp/delegate-payment/http",), {"status": [422, 409], "code": ["idempotency_conflict"]}, "key_used_elsewhere", "stop", True,
     ["acp-pay-errors", "acp-pay-conflict"], "Section 5.4 pairs this code with 422, section 2.6 with 409. The code decides."),
    ("acp-pay-running", ("acp/delegate-payment/http",), {"status": [409], "code": ["idempotency_in_flight"]}, "still_running", "wait_then_send_same", True,
     ["acp-pay-errors"], None),
    ("acp-pay-replayed", ("acp/delegate-payment/http",), {"status": ["2xx"], "header": ["idempotent-replayed", "true"]}, "first_answer", "use", True,
     ["acp-pay-replay"], None),
    ("acp-pay-answered", ("acp/delegate-payment/http",), {"status": ["2xx"]}, "answered", "use", True, ["acp-pay-replay"], None),
    ("acp-pay-5xx", ("acp/delegate-payment/http",), {"status": ["5xx"]}, "unclear", "ask_first", False, ["acp-pay-5xx"], None),
    ("acp-auth-conflict", ("acp/delegate-authentication/http",), {"status": [409], "code": ["idempotency_conflict"]}, "key_used_elsewhere", "stop", False,
     ["acp-auth"], "The older pairing, a 409 where Checkout has a 422: agentic-commerce-protocol#342."),
    ("acp-auth-answered", ("acp/delegate-authentication/http",), {"status": ["2xx"]}, "answered", "use", True, ["acp-auth"], None),
    ("ucp-conflict", ("ucp/checkout/http",), {"status": [409]}, "key_used_elsewhere", "stop", False, ["ucp-keys", "ucp-same", "ucp-errors"],
     "The same order written out again, with its members in another order, gets this answer too."),
    ("ucp-storage", ("ucp/checkout/http",), {"status": [503]}, "not_taken", "wait_then_send_same", False, ["ucp-keys", "ucp-errors"], None),
    ("ucp-in-progress", ("ucp/checkout/http",), {"status": ["2xx"], "body": {"status": "complete_in_progress"}}, "still_running", "ask_first", True,
     ["ucp-running"], "Ask Get Checkout. Complete Checkout is not for polling."),
    ("ucp-answered", ("ucp/checkout/http",), {"status": ["2xx"]}, "answered", "use", True, ["ucp-keys"], "UCP does not mark a replay."),
    ("ucp-lost", ("ucp/checkout/http", "ucp/checkout/mcp"), {"no_answer": True}, "no_answer", "ask_first", True, ["ucp-lost"],
     "Get Checkout first. If it does not settle it, the identical request with the same key, never with a new one."),
    ("ucp-mcp-409", ("ucp/checkout/mcp",), {"status": [409]}, "unclear", "ask_first", False, ["ucp-same", "ucp-errors"],
     "By the text a changed payload. But the body holds the JSON-RPC id, which a retry has to change, so the same order gets this answer as well: "
     "Universal-Commerce-Protocol/ucp#664, pull request 782."),
    ("ucp-mcp-answered", ("ucp/checkout/mcp",), {"has": ["result"]}, "answered", "use", True, ["ucp-keys"], None),
    ("x402-id-conflict", ("x402/payment-identifier",), {"status": [409]}, "key_used_elsewhere", "stop", False, ["x402-id"], None),
    ("x402-id-answered", ("x402/payment-identifier",), {"status": ["2xx"]}, "answered", "use", True, ["x402-id"], None),
    ("x402-id-lost", ("x402/payment-identifier",), {"no_answer": True}, "no_answer", "ask_first", False, ["x402-client", "x402-id"],
     "The text does not say how long the server keeps an id."),
    ("x402-pending", ("x402/settle", "x402/batch-settlement-svm"),
     {"body": {"success": False, "errorReason": "settlement_pending"}, "filled": ["transaction", "network"]}, "unconfirmed", "ask_first", True,
     ["x402-pending"], "Look the transaction up on its network."),
    ("x402-settled", ("x402/settle", "x402/batch-settlement-svm"), {"body": {"success": True}, "filled": ["transaction", "network"]}, "answered", "use", True,
     ["x402-response"], None),
    ("x402-duplicate", ("x402/batch-settlement-svm",), {"body": {"success": False, "errorReason": "duplicate_settlement"}}, "already_taken", "ask_first", False,
     ["x402-batch"], None),
    ("mpp-used", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"status": [402], "problem": ["invalid-challenge"]}, "spent_or_unknown", "ask_first",
     False, ["mpp-used"], "The answer brings a fresh challenge. Paying it before the first payment is settled can pay twice."),
    ("mpp-401", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"status": [401]}, "not_taken", "ask_first", False, ["mpp-401"],
     "Refresh the other authentication, then send the same payment credential."),
    ("mpp-403", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"status": [403]}, "unconfirmed", "ask_first", True, ["mpp-403"], None),
    ("mpp-gone", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"status": [404, 410]}, "not_taken", "stop", False, ["mpp-gone"],
     "The resource is gone, and the payment was not settled."),
    ("mpp-card-failed", ("mpp/card-charge",), {"status": [409]}, "attempt_failed", "start_over", False, ["mpp-card"],
     "The third meaning of 409. Under discussion in tempoxyz/mpp-specs#330."),
    ("mpp-near-running", ("mpp/nearintents-session",), {"status": [409]}, "still_running", "wait_then_send_same", False, ["mpp-near"], None),
    ("mpp-near-conflict", ("mpp/nearintents-session",), {"status": [400], "problem": ["bad-request"]}, "unclear", "ask_first", False, ["mpp-near"],
     "A used key with another request, or any other bad request: the problem type is the same."),
    ("mpp-answered", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"status": ["2xx"]}, "answered", "use", True, ["mpp-key"], None),
    ("mpp-lost", ("mpp/core", "mpp/card-charge", "mpp/nearintents-session"), {"no_answer": True}, "no_answer", "ask_first", False, ["mpp-key", "mpp-used"],
     "Under the same Idempotency-Key the first answer comes again, but only if the server takes that header, and it need not."),
    ("ap2-rejected", ("ap2/receipt",), {"body_any": [{"result": "error"}, {"status": "Error"}]}, "rejected", "start_over", True, ["ap2-receipt", "ap2-schema", "ap2-one"],
     "The text calls the field result, the schema calls it status."),
    ("ap2-accepted", ("ap2/receipt",), {"body_any": [{"result": "success"}, {"status": "Success"}]}, "answered", "use", True, ["ap2-receipt", "ap2-schema"], None),
    ("ap2-no-receipt", ("ap2/receipt",), {"no_answer": True}, "no_answer", "hold", True, ["ap2-one"], None),
    ("ietf-running", ("ietf/idempotency-key-09",), {"status": [409]}, "still_running", "wait_then_send_same", True, ["ietf-errors-409", "ietf-retry"], None),
    ("ietf-conflict", ("ietf/idempotency-key-09",), {"status": [422]}, "key_used_elsewhere", "stop", False, ["ietf-errors-422", "ietf-retry"],
     "A service may use 422 for other mistakes in a request as well."),
    ("ietf-answered", ("ietf/idempotency-key-09",), {"status": ["2xx"]}, "answered", "use", True, ["ietf-done"], None),
]
# what a reader says when no rule fits
OTHERWISE = {"means": "unclear", "next": "ask_first"}
OTHERWISE_AT = {"ap2/receipt": {"means": "unclear", "next": "hold"}}


def text(texts, repo, path):
    name, commit = REPOS[repo]
    raw = subprocess.run(["git", "-C", os.path.join(texts, name.replace("/", "_")), "show", commit + ":" + path],
                         capture_output=True, check=True).stdout
    return raw.decode("utf-8").split("\n")


def sources(texts):
    out = {}
    for name, (repo, path, first, last) in sorted(SOURCES.items()):
        lines = text(texts, repo, path)
        a = [i for i, s in enumerate(lines) if first in s]
        if len(a) != 1:
            raise SystemExit("%s: its first line is there %d times" % (name, len(a)))
        b = [i for i in range(a[0], len(lines)) if last in lines[i]]
        if not b or b[0] - a[0] > 40:
            raise SystemExit("%s: its last line is not near its first" % name)
        out[name] = {"repo": REPOS[repo][0], "commit": REPOS[repo][1], "path": path, "lines": [a[0] + 1, b[0] + 1],
                     "first": first, "last": last}
    return out


def make(texts):
    used = {s for r in RULES for s in r[6]}
    if used != set(SOURCES) or len({r[0] for r in RULES}) != len(RULES):
        raise SystemExit("a source without a rule, a rule without a source, or an id twice: %s" % sorted(used ^ set(SOURCES)))
    if {n for v in IF_KNOWN.values() for n in v[0]} != set(NEEDS) or any(v[1] not in NEXT for v in IF_KNOWN.values()) \
            or any(MAY_SEND[r[4]] != "no" for r in RULES if r[0] in IF_KNOWN) or not set(IF_KNOWN) <= {r[0] for r in RULES}:
        raise SystemExit("a need without a rule, or a word that is not defined")
    rules = []
    for rid, where, when, means, nxt, from_text, src, note in RULES:
        if not set(where) <= set(WHERE) or means not in MEANS or nxt not in NEXT:
            raise SystemExit("%s: a word that is not defined" % rid)
        r = {"id": rid, "where": list(where), "when": when, "means": means, "next": nxt,
             "next_from": "text" if from_text else "reading", "sources": src}
        if rid in IF_KNOWN:
            needs, then, said = IF_KNOWN[rid]
            r["if_known"] = {"needs": needs, "next": then, "next_from": "text" if said else "reading"}
        if note:
            r["note"] = note
        rules.append(r)
    return {"schema": "order-second-answer-rules-v0", "as_of": AS_OF, "where": WHERE, "means": MEANS, "next": NEXT, "may_send": MAY_SEND,
            "needs": NEEDS,
            "rules": rules, "otherwise": OTHERWISE, "otherwise_at": OTHERWISE_AT, "sources": sources(texts)}


def main(argv):
    if argv[:1] != ["--texts"] or len(argv) not in (2, 3) or argv[2:] not in ([], ["--check"]):
        print(__doc__, file=sys.stderr)
        return 2
    s = json.dumps(make(argv[1]), indent=1, ensure_ascii=False) + "\n"
    p = os.path.join(HERE, "rules.json")
    if argv[2:]:
        with open(p, encoding="utf-8") as f:
            same = f.read() == s
        print("rules.json is what this file makes" if same else "rules.json differs from what this file makes")
        return 0 if same else 1
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
    print("rules.json: %d rules, %d places, %d sources" % (len(RULES), len(WHERE), len(SOURCES)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
