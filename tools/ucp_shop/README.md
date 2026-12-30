# A business for the UCP conformance suite, and what the suite lets through

The [Universal Commerce Protocol](https://github.com/Universal-Commerce-Protocol/ucp) has a public
[conformance suite](https://github.com/Universal-Commerce-Protocol/conformance). It is careful about what it did not test: a test
whose situation the server does not offer is skipped and says why. Its CI runs it against a sample business that speaks 2026-04-08
and has no catalog lookup, no MCP binding, no payment terms and no identity linking. There
([run](https://github.com/Universal-Commerce-Protocol/conformance/actions/runs/52434301676), commit `902cc3b`) 82 of the 178 tests
are skipped. 70 MUST and MUST NOT rules are named by a test, and 44 of them only by tests that are skipped there.

This folder has a business for those tests, and a way to ask what the suite would notice.

| File | What it is |
| --- | --- |
| `shop.py` | A small business that speaks UCP 2026-08-25 over REST and MCP, written from the specification. Everything is in memory and nothing is for sale. Python, and one package (`cryptography`) for the signatures of its webhooks. |
| `fixtures/` | What the suite has to know about it. Every trigger of the suite's `shopping/fixtures/README.md` is declared. |
| `breaks.json` | 101 rules that the shop can leave out, one at a time (`--break NAME`). |
| `run.py` | Runs the suite against the shop as it is, in five settings, and against each of the 101. |
| `stricter.patch` | Changes to six files of the suite, for the gaps below that an assertion can close. |
| `RESULT.json` | What came out. `.github/workflows/tsunagi-ucp-shop.yml` makes it again. |

## The suite against the shop as it is

| Setting | Passed | Skipped | Failed |
| --- | --- | --- | --- |
| `plain` | 170 | 8 | 0 |
| `gated` (a catalog that asks for sign-in) | 162 | 16 | 0 |
| `draft` (announces a version after the newest release) | 164 | 14 | 0 |
| `slow` (an order takes a few seconds: `complete_in_progress`) | 166 | 8 | 4 |
| `escalate` (every checkout ends in `requires_escalation`) | 135 | 9 | 34 |

176 of the 178 run and pass in at least one setting. The other two cannot run here: one needs a signed AP2 mandate that the suite does
not carry yet, one is about versions before 2026-08-25. The failures of the last two settings are tests that expect an order at
once. A shop that is slow, or asks for the buyer every time, cannot give them one.

## 101 shops with one rule left out

86 are noticed: a test fails that passes against the shop as it is. These 15 pass every test:

| What the business does wrong | Rules |
| --- | --- |
| `buyer-is-lost-during-completion`: An update while the checkout is being completed removes the buyer. | CHECKOUT-0028, CHECKOUT-0245 |
| `cart-context-from-the-payload`: A cart becomes a checkout with the context of the payload, not with the context of the cart. | CART-0003, CART-0004 |
| `description-holds-title-and-total`: The description of an option is its title and its total: Express Shipping, $15.00. | FULFILLMENT-0021 |
| `discount-is-taken-during-completion`: An update while the checkout is being completed changes the discount and the total. | CHECKOUT-0028, CHECKOUT-0245 |
| `event-lines-are-only-ids`: The order in an event lists its lines as ids and nothing else. | ORDER-0008, ORDER-0023, ORDER-0024 |
| `event-with-empty-totals`: The order in an event has an empty totals list. | ORDER-0008, ORDER-0023, ORDER-0024 |
| `items-are-swapped-during-completion`: An update while the checkout is being completed leaves ids and quantities alone and swaps the item. | CHECKOUT-0028, CHECKOUT-0245 |
| `only-the-first-cart-code-is-carried`: Of two codes on the cart, only the first is carried over. | DISCOUNT-0003 |
| `option-titles-differ-by-a-space`: Two shipping options have titles that differ by a space at the end. | FULFILLMENT-0018 |
| `order-holds-nan`: An order holds NaN. | ORDER-0034 |
| `refusal-body-holds-nan`: A refusal holds NaN, which RFC 8259 does not have. | CHECKOUT-0241, CART-0062, ORDER-0034 |
| `refusal-body-is-utf-16`: A refusal is encoded as UTF-16. RFC 8259 asks for UTF-8. | CHECKOUT-0241, CART-0062, ORDER-0034 |
| `second-disclosure-code-is-not-the-policy`: Two policies are disclosed. The code of the second is not its type. | CHECKOUT-0086 |
| `selected-destination-is-listed-twice`: Two destinations carry the selected id. | FULFILLMENT-0013 |
| `shipping-changes-during-completion`: An update while the checkout is being completed changes the shipping option and the total. | CHECKOUT-0028, CHECKOUT-0245 |

Twelve of them are failed by the suite with `stricter.patch`. With it the shop as it is passes
the same tests (in `escalate` one more fails, because the test of an order's refusal now places an order first), the public sample
business gives the same result as before, and the suite's own 809 offline tests pass. The other three:

* **`description-holds-title-and-total`.** The docstring of the test allows a description that mentions the title and adds detail. A
  program cannot tell well whether something was added.
* **`second-disclosure-code-is-not-the-policy`.** The docstring says that a response does not show which disclosure stands for a
  policy.
* **`cart-context-from-the-payload`.** The suite says itself (`partly`) that the context is not checked.

## Run it

```
git clone https://github.com/Universal-Commerce-Protocol/conformance && (cd conformance && git checkout 902cc3b && uv sync)
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -keyout k.pem -out c.pem -subj /CN=localhost -addext "subjectAltName=DNS:localhost"
cat /etc/ssl/certs/ca-certificates.crt c.pem > all.pem
export SSL_CERT_FILE=$PWD/all.pem SHOP_CERT=$PWD/c.pem SHOP_KEY=$PWD/k.pem
pip install cryptography
python run.py --suite conformance --out out base
python run.py --suite conformance --out out wrong --only two-totals retry-with-a-new-id
```

## What this does not show

That the shop is right. It passes the tests, and where the suite and we both misread the specification nobody would notice. Two
things were wrong in it at the first run: it asked for the buyer's e-mail address before completing, and its order did not repeat the
title of the shipping option. And the 101 are the rules that we thought of.

`fixtures/addresses.csv`, `fixtures/payment_instruments.csv` and the text that `stricter.patch` changes come from the suite
(Apache-2.0, `LICENSE-APACHE`).
