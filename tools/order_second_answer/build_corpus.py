"""Builds the corpus order-second-answer-v0 (SPEC.md beside this file).

    python3 build_corpus.py            writes tools/tsunagi/expected/order-second-answer-v0.json
    python3 build_corpus.py --check    compares that file with what this file makes

The answers in `want` are typed here from the protocol texts, not taken from rules.json or from a reader.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tsunagi", "expected", "order-second-answer-v0.json")
ACP, ACP_MCP, PAY, AUTH = "acp/checkout/http", "acp/checkout/mcp", "acp/delegate-payment/http", "acp/delegate-authentication/http"
UCP, UCP_MCP, IETF = "ucp/checkout/http", "ucp/checkout/mcp", "ietf/idempotency-key-09"
PID, SETTLE, BATCH = "x402/payment-identifier", "x402/settle", "x402/batch-settlement-svm"
MPP, CARD, NEAR, AP2 = "mpp/core", "mpp/card-charge", "mpp/nearintents-session", "ap2/receipt"
TX = "0x7d3f5a0c9be14e2f8a6b1c0d4e5f60718293a4b5c6d7e8f9010203040506a7b8"


def a(status, body=None, **headers):
    return {"status": status, "headers": {k.replace("_", "-"): v for k, v in headers.items()}, "body": body}


def acp(code):
    return {"type": "invalid_request", "code": code, "message": "see the code"}


def rpc(status, data=None, code=-32000, **headers):
    e = {"code": code, "message": "Server error"}
    if data is not None:
        e["data"] = data
    return a(status, {"jsonrpc": "2.0", "id": 8, "error": e}, **headers)


def problem(name):
    return {"type": "https://paymentauth.org/problems/" + name, "title": name}


def settle(ok, reason=None, tx=TX, net="eip155:8453"):
    b = {"success": ok, "transaction": tx, "network": net, "payer": "0x857b06519E91e3A54538791bDbb0E22373e36b66"}
    if reason:
        b["errorReason"] = reason
    return a(200, b)


ORDER = {"id": "co_52b1", "status": "completed", "order": {"id": "o-1001"}}
CASES = [
    # one status, 409, in eight places
    ("SA-01-acp-409", "ACP says the first request is still running.", ACP, a(409, acp("idempotency_in_flight"), Retry_After="5"), "still_running", "after_wait"),
    ("SA-02-ucp-409", "UCP answers the same status for a key that came with another body.", UCP, a(409, {"code": "conflict", "content": "Idempotency key reused"}),
     "key_used_elsewhere", "no"),
    ("SA-03-x402-409", "The payment identifier was used for another request.", PID, a(409), "key_used_elsewhere", "no"),
    ("SA-04-mpp-card-409", "MPP's card charge: the earlier attempt failed.", CARD, a(409), "attempt_failed", "new"),
    ("SA-05-mpp-near-409", "MPP's NEAR Intents session: the first request is in progress.", NEAR, a(409), "still_running", "after_wait"),
    ("SA-06-ietf-409", "The IETF draft keeps 409 for a request that is still being processed.", IETF, a(409, {"title": "A request is outstanding"}), "still_running",
     "after_wait"),
    ("SA-07-acp-auth-409", "ACP's Delegate Authentication has the older pairing: 409 with idempotency_conflict.", AUTH, a(409, acp("idempotency_conflict")),
     "key_used_elsewhere", "no"),
    ("SA-08-ucp-mcp-409", "UCP over MCP: a changed payload by the text, and what every retry with a new JSON-RPC id gets.", UCP_MCP, rpc(409), "unclear", "no"),
    # the code decides, and a status without its code does not
    ("SA-09-acp-409-no-body", "A 409 from ACP without a body.", ACP, a(409), "unclear", "no"),
    ("SA-10-acp-409-conflict", "ACP pairs idempotency_conflict with 422 and not with 409.", ACP, a(409, acp("idempotency_conflict")), "unclear", "no"),
    ("SA-11-acp-422", "Another body came under the key.", ACP, a(422, acp("idempotency_conflict")), "key_used_elsewhere", "no"),
    ("SA-12-acp-422-other", "A 422 that is about something else.", ACP, a(422, acp("invalid_card")), "unclear", "no"),
    ("SA-13-acp-400", "The request carried no key.", ACP, a(400, acp("idempotency_key_required")), "key_missing", "same_key"),
    ("SA-14-acp-400-other", "A 400 that is about something else.", ACP, a(400, acp("missing")), "unclear", "no"),
    ("SA-15-acp-pay-409-conflict", "Delegate Payment pairs idempotency_conflict with 422 in one section and with 409 in another.", PAY,
     a(409, acp("idempotency_conflict")), "key_used_elsewhere", "no"),
    ("SA-16-acp-pay-409-running", "Delegate Payment: still running.", PAY, a(409, acp("idempotency_in_flight")), "still_running", "after_wait"),
    ("SA-17-acp-pay-422", "Delegate Payment: another body came under the key.", PAY, a(422, acp("idempotency_conflict")), "key_used_elsewhere", "no"),
    ("SA-18-acp-pay-400", "Delegate Payment: the request carried no key.", PAY, a(400, acp("idempotency_key_required")), "key_missing", "same_key"),
    ("SA-19-acp-code-is-not-text", "A code that is not text is no code.", ACP, a(409, {"code": ["idempotency_in_flight"]}), "unclear", "no"),
    # a normal answer
    ("SA-20-acp-replayed", "The first answer again, and marked.", ACP, a(200, ORDER, Idempotent_Replayed="true"), "first_answer", "no"),
    ("SA-21-acp-header-case", "Header names have no case.", ACP, {"status": 201, "headers": {"IDEMPOTENT-REPLAYED": "true"}, "body": ORDER}, "first_answer", "no"),
    ("SA-22-acp-not-replayed", "The mark says false.", ACP, a(200, ORDER, Idempotent_Replayed="false"), "answered", "no"),
    ("SA-23-acp-unmarked", "The mark is not there. It is a SHOULD.", ACP, a(200, ORDER), "answered", "no"),
    ("SA-24-acp-pay-replayed", "Delegate Payment: the first answer again, and marked.", PAY, a(201, {"id": "vt_1"}, Idempotent_Replayed="true"), "first_answer", "no"),
    ("SA-25-acp-pay-unmarked", "Delegate Payment: a normal answer.", PAY, a(201, {"id": "vt_1"}), "answered", "no"),
    ("SA-26-acp-auth-ok", "Delegate Authentication: a normal answer.", AUTH, a(201, {"id": "das_1"}), "answered", "no"),
    ("SA-27-ucp-ok", "UCP does not mark a replay.", UCP, a(200, ORDER), "answered", "no"),
    ("SA-28-x402-id-ok", "The cached answer, or the first one.", PID, a(200, {"data": 1}), "answered", "no"),
    ("SA-29-mpp-ok", "MPP: the paid resource.", MPP, a(200, {"data": 1}, Payment_Receipt="eyJz"), "answered", "no"),
    ("SA-30-ietf-ok", "A service that follows the IETF draft: a normal answer.", IETF, a(204), "answered", "no"),
    # a server error, and nothing at all
    ("SA-31-acp-500", "ACP does not remember a 5xx: the same key runs again.", ACP, a(500, {"type": "processing_error"}), "unclear", "no"),
    ("SA-32-acp-503", "The same for 503.", ACP, a(503), "unclear", "no"),
    ("SA-33-acp-pay-502", "The same in Delegate Payment.", PAY, a(502), "unclear", "no"),
    ("SA-34-ucp-503", "UCP refuses with 503 when it cannot keep the key.", UCP, a(503, None, Retry_After="30"), "not_taken", "after_wait"),
    ("SA-35-ucp-500", "UCP's 500 says nothing about the order.", UCP, a(500), "unclear", "no"),
    ("SA-36-acp-lost", "ACP: no answer.", ACP, None, "no_answer", "no"),
    ("SA-37-ucp-lost", "UCP: no answer to Complete Checkout. Get Checkout comes first.", UCP, None, "no_answer", "no"),
    ("SA-38-ucp-mcp-lost", "The same over MCP.", UCP_MCP, None, "no_answer", "no"),
    ("SA-39-x402-id-lost", "x402: the client uses the same id again. But the text does not say how long the server keeps it, so not before that is known.", PID, None,
     "no_answer", "no"),
    ("SA-40-mpp-lost", "MPP: the server need not take an Idempotency-Key.", MPP, None, "no_answer", "no"),
    ("SA-41-ap2-lost", "AP2: no receipt, so no further mandate.", AP2, None, "no_answer", "no"),
    ("SA-42-acp-mcp-lost", "ACP over MCP: no answer.", ACP_MCP, None, "no_answer", "no"),
    # over MCP the JSON-RPC code says nothing, and ACP's own error is in error.data
    ("SA-43-acp-mcp-running", "ACP over MCP: still running.", ACP_MCP, rpc(200, acp("idempotency_in_flight")), "still_running", "after_wait"),
    ("SA-44-acp-mcp-conflict", "ACP over MCP: another payload came under the key.", ACP_MCP, rpc(200, acp("idempotency_conflict")), "key_used_elsewhere", "no"),
    ("SA-45-acp-mcp-no-key", "ACP over MCP: no key.", ACP_MCP, rpc(200, acp("idempotency_key_required")), "key_missing", "same_key"),
    ("SA-46-acp-mcp-bare", "ACP over MCP: -32000 and nothing else.", ACP_MCP, rpc(200), "unclear", "no"),
    ("SA-47-acp-mcp-code-outside", "The code stands beside the error and not in error.data.", ACP_MCP,
     a(200, {"jsonrpc": "2.0", "id": 8, "code": "idempotency_in_flight", "error": {"code": -32000, "message": "x"}}), "unclear", "no"),
    ("SA-48-acp-mcp-ok", "ACP over MCP: a normal answer.", ACP_MCP, a(200, {"jsonrpc": "2.0", "id": 8, "result": ORDER}), "answered", "no"),
    ("SA-49-ucp-mcp-ok", "UCP over MCP: a normal answer.", UCP_MCP, a(200, {"jsonrpc": "2.0", "id": 8, "result": {"structuredContent": ORDER}}),
     "answered", "no"),
    ("SA-50-ucp-mcp-32000", "UCP over MCP: -32000 stands for five refusals.", UCP_MCP, rpc(200), "unclear", "no"),
    # accepted, sent, or taken, and not done
    ("SA-51-ucp-in-progress", "Complete Checkout was accepted and is not done.", UCP, a(200, {"id": "co_52b1", "status": "complete_in_progress"}), "still_running", "no"),
    ("SA-52-x402-pending", "Broadcast, and not confirmed.", SETTLE, settle(False, "settlement_pending"), "unconfirmed", "no"),
    ("SA-53-x402-pending-no-tx", "The pending answer has to name the transaction, and this one does not.", SETTLE, settle(False, "settlement_pending", tx=""), "unclear",
     "no"),
    ("SA-54-x402-settled", "Settled.", SETTLE, settle(True), "answered", "no"),
    ("SA-55-x402-no-funds", "A failure that says nothing about an earlier attempt.", SETTLE, settle(False, "insufficient_funds", tx=""), "unclear", "no"),
    ("SA-56-x402-batch-duplicate", "The request id is running or done, and this is not its answer.", BATCH, settle(False, "duplicate_settlement", tx=""), "already_taken",
     "no"),
    ("SA-57-x402-duplicate-elsewhere", "The word belongs to the batch scheme's text, not to every settlement.", SETTLE, settle(False, "duplicate_settlement", tx=""),
     "unclear", "no"),
    ("SA-58-x402-batch-pending", "The batch scheme takes settlement_pending from the main text.", BATCH, settle(False, "settlement_pending"), "unconfirmed", "no"),
    # MPP: what a status says about the money
    ("SA-59-mpp-used-challenge", "A 402 with a fresh challenge: the old one was used before, or is not known.", MPP, a(402, problem("invalid-challenge")),
     "spent_or_unknown", "no"),
    ("SA-60-mpp-402-other", "Another 402 is not a reason to pay again either.", MPP, a(402, problem("verification-failed")), "unclear", "no"),
    ("SA-61-mpp-card-used", "The card charge takes the core's 402.", CARD, a(402, problem("invalid-challenge")), "spent_or_unknown", "no"),
    ("SA-62-mpp-401", "A 401 never follows a settlement. The same credential goes again only while its challenge has not expired.", MPP, a(401), "not_taken", "no"),
    ("SA-63-mpp-403", "A 403 does not say whether the payment went through.", MPP, a(403), "unconfirmed", "no"),
    ("SA-64-mpp-410", "The resource is gone, and nothing was paid.", MPP, a(410), "not_taken", "no"),
    ("SA-65-mpp-409", "The core text has no 409.", MPP, a(409), "unclear", "no"),
    ("SA-66-mpp-near-400", "A used key with another request has the same problem type as any bad request.", NEAR, a(400, problem("bad-request")), "unclear", "no"),
    ("SA-67-mpp-card-ok", "The card charge: the cached answer.", CARD, a(200, None, Payment_Receipt="eyJz"), "answered", "no"),
    # AP2: the receipt
    ("SA-68-ap2-error", "The verifier rejected the mandate, in the words of the text.", AP2,
     a(200, {"iss": "https://shop.example", "result": "error", "reference": "k3J9", "error": "invalid_mandate"}), "rejected", "new"),
    ("SA-69-ap2-status-error", "The same in the words of the schema.", AP2,
     a(200, {"iss": "https://shop.example", "status": "Error", "reference": "k3J9", "error": "invalid_mandate", "error_description": "x"}), "rejected", "new"),
    ("SA-70-ap2-success", "The verifier accepted.", AP2, a(200, {"iss": "https://shop.example", "status": "Success", "reference": "k3J9", "order_id": "o-1001"}),
     "answered", "no"),
    ("SA-71-ap2-neither", "A receipt that says neither.", AP2, a(200, {"iss": "https://shop.example", "reference": "k3J9", "error": "invalid_mandate"}), "unclear", "no"),
    # the IETF draft
    ("SA-72-ietf-422", "Another payload came under the key.", IETF, a(422, {"title": "Idempotency-Key is already used"}), "key_used_elsewhere", "no"),
    ("SA-73-ietf-400", "The draft gives 400 for a missing key, and a service gives it for much else.", IETF, a(400), "unclear", "no"),
    # what the answer does not show, and the agent has to know before it sends
    ("SA-74-x402-id-lost-known", "The server still keeps the id, and the authorization is still valid: the same request again.", PID, None, "no_answer", "same_key",
     ["remembered", "still_valid"]),
    ("SA-75-x402-id-lost-valid-only", "The authorization is still valid, but nobody knows whether the server kept the id.", PID, None, "no_answer", "no", ["still_valid"]),
    ("SA-76-x402-id-lost-remembered-only", "The server kept the id, but the authorization may have expired.", PID, None, "no_answer", "no", ["remembered"]),
    ("SA-77-mpp-401-valid", "The challenge has not expired: the same credential again.", MPP, a(401), "not_taken", "same_key", ["still_valid"]),
    ("SA-78-mpp-401-remembered-only", "That the server remembers says nothing about the challenge.", MPP, a(401), "not_taken", "no", ["remembered"]),
    ("SA-79-ucp-409-known", "Knowing both opens nothing where the text says stop.", UCP, a(409), "key_used_elsewhere", "no", ["remembered", "still_valid"]),
    ("SA-80-ucp-lost-asked", "Get Checkout did not settle it, and the key is less than a day old: the identical request again.", UCP, None, "no_answer", "same_key",
     ["asked", "remembered"]),
    ("SA-81-ucp-lost-not-asked", "The key is less than a day old, but nobody has asked yet.", UCP, None, "no_answer", "no", ["remembered"]),
    ("SA-82-ucp-mcp-lost-too-old", "Get Checkout did not settle it, and the store may have forgotten the key.", UCP_MCP, None, "no_answer", "no", ["asked"]),
    ("SA-83-mpp-lost-known", "The server takes the key and still keeps it, and the credential is valid.", MPP, None, "no_answer", "same_key",
     ["takes_key", "remembered", "still_valid"]),
    ("SA-84-mpp-near-lost-no-key", "The credential is valid, but nobody knows whether the server takes the key.", NEAR, None, "no_answer", "no",
     ["remembered", "still_valid"]),
    ("SA-85-mpp-card-lost-valid", "The card charge keeps an answer under the challenge itself, for as long as the challenge lasts.", CARD, None, "no_answer", "same_key",
     ["still_valid"]),
    ("SA-86-mpp-card-lost", "The challenge may have expired. Then the same credential brings a fresh bill.", CARD, None, "no_answer", "no"),
    ("SA-87-acp-lost-known", "Knowing all of it is not enough in ACP: the lost answer may have been a 5xx, and then the same key runs again.", ACP, None, "no_answer",
     "no", ["asked", "remembered", "still_valid", "takes_key"]),
    # a 2xx that is not the end
    ("SA-88-mpp-near-202", "The deposit is not visible yet, or the swap is running: the same credential again after the wait.", NEAR, a(202, None, Retry_After="10"),
     "still_running", "after_wait"),
    ("SA-89-mpp-202", "Accepted, and no receipt.", MPP, a(202), "still_running", "no"),
    ("SA-90-mpp-202-paid", "A 202 with a receipt: the payment is settled, and this is the paid answer.", MPP, a(202, {"job": "j-1"}, PAYMENT_RECEIPT="eyJz"),
     "answered", "no"),
    ("SA-91-mpp-card-202", "The card charge, accepted and without a receipt.", CARD, a(202, {"job": "j-1"}), "still_running", "no"),
    ("SA-92-ucp-mcp-in-progress", "Complete Checkout was accepted and is not done, over MCP.", UCP_MCP,
     a(200, {"jsonrpc": "2.0", "id": 8, "result": {"structuredContent": {"id": "co_52b1", "status": "complete_in_progress"}}}), "still_running", "no"),
    ("SA-93-ucp-mcp-in-progress-outside", "The word stands beside the checkout and not in it.", UCP_MCP,
     a(200, {"jsonrpc": "2.0", "id": 8, "status": "complete_in_progress", "result": {"status": "complete_in_progress", "structuredContent": ORDER}}), "answered", "no"),
    ("SA-94-acp-in-progress", "ACP: the checkout is being completed.", ACP, a(200, {"id": "cs_1", "status": "complete_in_progress"}), "still_running", "no"),
    ("SA-95-acp-replayed-in-progress", "The first answer again, and it says that the checkout is being completed. The word can be old.", ACP,
     a(200, {"id": "cs_1", "status": "complete_in_progress"}, Idempotent_Replayed="true"), "still_running", "no"),
    ("SA-96-acp-in-progress-bare", "ACP lists in_progress as well and does not say what it means.", ACP, a(200, {"id": "cs_1", "status": "in_progress"}), "unclear", "no"),
    ("SA-97-acp-mcp-in-progress", "ACP over MCP has the checkout in the result itself.", ACP_MCP,
     a(200, {"jsonrpc": "2.0", "id": 8, "result": {"id": "cs_1", "status": "complete_in_progress"}}), "still_running", "no"),
    ("SA-98-acp-mcp-in-progress-bare", "The same over MCP for in_progress.", ACP_MCP,
     a(200, {"jsonrpc": "2.0", "id": 8, "result": {"id": "cs_1", "status": "in_progress"}}), "unclear", "no"),
    # nothing came back, in the places that are left
    ("SA-99-acp-pay-lost", "Delegate Payment: no answer. It may have been a 5xx, so knowing that the key is remembered is not enough.", PAY, None, "no_answer", "no",
     ["remembered"]),
    ("SA-100-acp-auth-lost", "Delegate Authentication: no answer, and the text names no time.", AUTH, None, "no_answer", "no"),
    ("SA-101-acp-auth-lost-known", "The store says that it still keeps the key: the same request brings the original result.", AUTH, None, "no_answer", "same_key",
     ["remembered"]),
    ("SA-102-ietf-lost", "A service that follows the IETF draft: no answer, and nobody knows its expiration policy.", IETF, None, "no_answer", "no"),
    ("SA-103-ietf-lost-known", "Its documentation says that it still keeps the key.", IETF, None, "no_answer", "same_key", ["remembered"]),
    ("SA-104-x402-settle-lost", "No settlement response. The transaction may have gone out.", SETTLE, None, "no_answer", "no", ["remembered", "still_valid"]),
    ("SA-105-x402-batch-lost", "The same in the batch scheme, which never gives the first answer again.", BATCH, None, "no_answer", "no", ["remembered", "still_valid"]),
]


def corpus():
    return {"schema": "hs-tsunagi-second-answer-corpus-v0", "corpus": "order-second-answer-v0",
            "spec": "tools/order_second_answer/SPEC.md",
            "cases": [{"name": n, "about": about, "case": dict({"where": where, "answer": ans}, **({"known": known[0]} if known else {})), "want": {"means": m, "may_send": s}}
                      for n, about, where, ans, m, s, *known in CASES]}


def main(argv):
    s = json.dumps(corpus(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if argv == ["--check"]:
        with open(OUT, encoding="utf-8") as f:
            same = f.read() == s
        print("the corpus is what this file makes" if same else "the corpus differs from what this file makes")
        return 0 if same else 1
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    print("%d cases" % len(CASES))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
