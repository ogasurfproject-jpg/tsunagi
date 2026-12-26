# order-second-answer-v0: what the answer to a repeated order means

An agent sent an order and got no answer, so it sent the order again under the same key. Now a store answers `409`.

In ACP's checkout that means "the first one is still running": wait, and send it again. In UCP it means "this key was used
for something else": stop. In MPP's card charge it means "the earlier attempt failed". An agent that has learned one of
them does the wrong thing at the next store, and the wrong thing here is a second order.

`rules.json` is that knowledge as data: 60 rules for 14 places in ACP, UCP, AP2, x402, MPP and the IETF draft for the
`Idempotency-Key` header. Each rule says which answer it is about, what the answer means, what comes next, and which lines
of which text say so, at a pinned commit. It is one file with nothing to install. An agent, a client library or a gateway
can read it as it is.

    $ python3 reader.py acp/checkout/http answer.json      # {"status": 409, "body": {"code": "idempotency_in_flight"}}
    ACP, Agentic Checkout over HTTP
    means:  still_running. The first request is still being worked on.
    next:   wait_then_send_same. Wait (Retry-After, when it is there), then send the identical request again under the same key.
    The next step is in the text.
    source: https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78d.../rfcs/rfc.agentic_checkout.md

`reader.mjs` does the same in Node or in a browser. The rows of the capability map input in aaif/wg-agentic-commerce#17
rest on the same lines.

## Inputs

A case is `{where, answer}`, and may hold `known`.

- `where` is one of the 14 places, for example `acp/checkout/http` or `ucp/checkout/mcp`. The same status means different
  things in different places, so an answer without its place cannot be read.
- `answer` is what came back for a request the agent had sent before, or null when nothing came back:
  `{status, headers, body}`. `status` is the HTTP status. `headers` is an object of header names and values. `body` is the
  JSON that came back, or null. Over MCP it is the JSON-RPC answer. For `x402/settle` it is the settlement response, taken
  out of its header where it came in one. For `ap2/receipt` it is the payload of the receipt, after its signature has been
  checked; this corpus checks no signature.
- `known` lists what the agent knows and the answer does not show. `remembered`: the store still keeps what it did under this
  key, because the time it promises has not passed or because it says so. `still_valid`: the payment authorization or
  challenge inside the request has not expired. `asked`: it asked what became of the first request, and the answer does not
  settle it. `takes_key`: the server says that it takes an `Idempotency-Key` header. Without `known`, none of them is known.

## Rules

The first rule fits that names the place and whose `when` holds in full. In `when`:

- `status`: one of these, where `"2xx"` is any status from 200 to 299;
- `header`: exactly one header has this name, in any case, and its value is this word, in any case;
- `without`: no header has this name, in any case;
- `code`: the error code is one of these. It is `body.code` over HTTP and `body.error.data.code` over MCP;
- `state`: the checkout's `status` is one of these. It is `body.status` over HTTP. Over MCP it is the `status` in
  `body.result.structuredContent`, or in `body.result` where there is no `structuredContent`;
- `problem`: the last part of `body.type` is one of these;
- `has`: these members of `body` are objects; `filled`: these are text and not empty;
- `body`: these members of `body` have exactly these values; `body_any`: one of these holds;
- `no_answer`: nothing came back.

The answer for a case is `{means, may_send}`.

`means` is one of the words that `rules.json` explains. When a text gives an answer two meanings, or none, it is `unclear`.
`next` is the step that follows, and `may_send` says what it lets the agent send for the same order: `no`, `same_key` (the
identical request under the same key), `after_wait` (the same, later) or `new` (a new attempt, which is a new decision to
buy).

Seven rules have `if_known` as well: another step, and what the agent has to know before it takes that step. After a lost
answer the x402 text lets a client send the same id again, but it does not say how long a server keeps one. So the rule says
`ask_first`, and `send_same` only when `remembered` and `still_valid` are both known. `next` by itself is always the careful
step, for somebody who reads nothing else. (fed8eb-arch pointed out in aaif/wg-agentic-commerce#17 that this condition stood
in a note, where no program reads it.)

`keeps` in `rules.json` says for each place with a key how long the text makes a store remember it: 24 hours at least in
ACP's Checkout and Delegate Payment, in UCP and in an MPP NEAR Intents session, and as long as the challenge lasts in MPP's
card charge. The other texts give no time, and `at_least_hours` is null there. It is what an agent compares the age of its
first request with, before it may say `remembered`. A rule with `wait_within` waits no longer than that: after it, the same
request is a new one.

When no rule fits, the answer is `unclear` and the agent sends nothing.

`next_from` tells whether the step is in the text. Where it says `reading`, the text gives the meaning and no step, and the
step is this project's: the one that cannot make a second order.

## Six that surprise

- **UCP over MCP.** UCP compares the raw body, and over MCP the body holds the JSON-RPC `id`, which a retry has to change.
  By the text every honest retry is a changed payload. So a `409` there is `unclear`, until
  Universal-Commerce-Protocol/ucp#664 is settled.
- **ACP and a 5xx.** The store does not remember it, and the same key runs again. If the first request took the payment
  before it failed, sending again could take it twice.
- **MPP and a 402.** A used challenge is answered with a fresh one. To an agent that reads only the status it is a new
  bill for the same thing.
- **A 2xx that is not the end.** An MPP NEAR Intents session answers `202` while a deposit is not visible yet: the same
  credential again after the wait, no fresh challenge and no second deposit. UCP and ACP can say `complete_in_progress` in a
  `200`, and over MCP that word is inside the result. ACP's replay of such an answer can be old.
- **ACP and a lost answer.** Its stores remember a key for a day, and that is still not enough to send again: the answer
  that was lost may have been a 5xx.
- **AP2.** The text calls the word in the receipt `result`, with `success` and `error`. The schema calls it `status`, with
  `Success` and `Error`. The rules take both.

## Is it still true?

    python3 check_sources.py --head

fetches the newest texts and says for each of the 45 cited places whether its lines are the same, have moved, have changed
or are gone, and which rules have to be read again. It reads public files and sends nothing.

`build_rules.py` holds the table and finds the line numbers. `build_corpus.py` holds the cases, whose answers are typed from
the texts and not taken from the rules.

## Your own reader

A reader that takes a batch, `[{"name", "case"}]`, and writes `{name: {means, may_send}}` can be a row of the board
(`tools/tsunagi/README.md`) or run in your own CI with `tsunagi-conformance.yml`. It need not use `rules.json`.

## What a pass shows

That the reader, on these 105 cases, keeps the meanings of one status apart by protocol, reads the code where the protocol
puts it, and lets nothing go out when a second order could come of it. It does not show that a store follows its protocol,
nor that an agent does what its reader says, nor anything about answers this corpus does not contain.
