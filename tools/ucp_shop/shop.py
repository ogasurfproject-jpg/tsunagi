"""A small business that speaks UCP, written from the specification for one purpose: to give every test of the public UCP
conformance suite something to run against. The suite's own sample business offers no catalog, no MCP binding, no payment terms
and no identity linking, so the tests of those are skipped there. This one offers them, and declares the items and customers that
the suite calls triggers (fixtures/).

Nothing here is for selling: everything is kept in memory, the payment handler accepts any token but "fail_token", and one lock
serves one request at a time.

    python shop.py --port 8183 [--version 2026-08-25] [--cert c.pem --key k.pem] [--break NAME]

--break leaves one rule out. What each name breaks is in breaks.json.
"""
import argparse
import base64
import copy
import hashlib
import http.client
import json
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

LOCK = threading.RLock()
CONF = argparse.Namespace(version="2026-08-25", base="http://localhost:8183", wrong=None, secret="", escalate=False, slow=False, gated=False)
SPEC_RELEASE = "2026-08-25"
CART, CHECKOUT, ORDER = "dev.ucp.shopping.cart", "dev.ucp.shopping.checkout", "dev.ucp.shopping.order"
DISCOUNT, FULFILLMENT, CONSENT = "dev.ucp.shopping.discount", "dev.ucp.shopping.fulfillment", "dev.ucp.shopping.buyer_consent"
SEARCH, LOOKUP = "dev.ucp.shopping.catalog.search", "dev.ucp.shopping.catalog.lookup"
TERMS, AP2, IDENTITY = "dev.ucp.common.payment.terms", "dev.ucp.common.payment.ap2_mandate", "dev.ucp.common.identity_linking"
MAX_IDS, PAGE = 50, 4


def wrong(name):
    """Is this the rule that is left out?"""
    return CONF.wrong == name


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(kind):
    return f"{kind}_{uuid.uuid4().hex[:20]}"


# ---------------------------------------------------------------- what the shop sells

def product(pid, title, price, **more):
    return {"id": pid, "title": title, "price": price, "stock": 1000, "variants": None, **more}


UNIT = {"m": {"unit": "MTR", "display_text": "m"}, "lb": {"unit": "LBR", "display_text": "lb"}}
PRODUCTS = {p["id"]: p for p in [
    product("apron", "Garden Apron", 2700, variants=[("apron_s_green", {"Size": "S", "Color": "Green"}), ("apron_m_green", {"Size": "M", "Color": "Green"}), ("apron_m_blue", {"Size": "M", "Color": "Blue"})]),
    # 50 m for 25.00 is 0.50 per metre
    product("garden_cable", "Garden Cable, 50 m", 2500, unit_price={"amount": 50, "currency": "USD", "measure": {**UNIT["m"], "value": 50}, "reference": {**UNIT["m"], "value": 1}}),
    product("bouquet_roses", "Bouquet of Red Roses", 3500, ships_free=True),
    product("pot_ceramic", "Ceramic Pot", 1500),
    product("bouquet_sunflowers", "Sunflower Bundle", 2500),
    product("bouquet_tulips", "Spring Tulips", 3000),
    product("orchid_white", "White Orchid", 4500),
    product("gardenias", "Gardenias", 2000, stock=0),
    product("gift_basket", "Gift Basket", 6000, parts=[("pot_ceramic", 1), ("bouquet_tulips", 1)]),
    product("planter_with_deposit", "Planter with a returnable tray", 4000, deposit=500),
    product("garden_wine", "Garden Wine", 2200, taxes=[("State tax", 160), ("City tax", 40)]),
    product("nut_wreath", "Wreath with nuts", 2800, disclosures=[("allergens", None)]),
    product("clearance_vase", "Clearance Vase", 1800, disclosures=[("com.example.final_sale", "com.example.final_sale")]),
    product("apples_by_weight", "Apples, sold each, priced by the pound", 120, catch_weight=True),
    product("fireworks", "Garden Fireworks", 3100, action=True),
]}
VARIANT_OF = {v: p["id"] for p in PRODUCTS.values() for v, _ in p["variants"] or []}
CATCH_WEIGHT = {"amount": 240, "currency": "USD", "measure": {**UNIT["lb"], "value": 5, "scale": 1}, "reference": {**UNIT["lb"], "value": 1}}
CODES = {"10OFF": ("percent", 10, "10% off"), "WELCOME20": ("percent", 20, "20% off"), "FIXED500": ("fixed", 500, "5.00 off")}
CUSTOMERS = {
    "token-john": {"email": "john.doe@example.com", "addresses": [
        {"id": "addr_1", "street_address": "123 Main St", "address_locality": "Springfield", "address_region": "IL", "postal_code": "62704", "address_country": "US"},
        {"id": "addr_2", "street_address": "456 Oak Ave", "address_locality": "Metropolis", "address_region": "NY", "postal_code": "10012", "address_country": "US"}]},
    "token-jane": {"email": "jane.doe@example.com", "addresses": []},
}
PURPOSES = {"marketing": {"granted": False, "source": "business", "description": "News about the garden, once a month", "segments": {"email": {"granted": False, "source": "business", "description": "By e-mail"}}}}
STORE = {"checkouts": {}, "carts": {}, "orders": {}, "keys": {}}


def item_of(item_id):
    """(product, title) of an item or variant id, or None."""
    p = PRODUCTS.get(VARIANT_OF.get(item_id, item_id))
    return p


# ---------------------------------------------------------------- envelopes and errors

class Refusal(Exception):
    """An answer without a resource."""

    def __init__(self, status, code, content, severity="unrecoverable", path=None, headers=None, rpc=None):
        super().__init__(content)
        self.status, self.code, self.content, self.severity, self.path, self.headers, self.rpc = status, code, content, severity, path, headers or {}, rpc

    def body(self):
        return {"ucp": {"version": CONF.version, "status": "error"}, "messages": [error(self.code, self.content, self.severity, self.path)]}


def error(code, content, severity="recoverable", path=None):
    m = {"type": "error", "code": code, "content": content, "severity": severity}
    if path:
        m["path"] = path
    return m


def envelope(*caps, **more):
    return {"version": CONF.version, "status": "success", "capabilities": {c: [{"version": CONF.version}] for c in caps}, **more}


# ---------------------------------------------------------------- lines, discounts, shipping, totals

def make_lines(asked, old=()):
    """The lines a platform asked for, as the shop sells them. Lines with a parent_id are the business's own and are not taken from a request."""
    messages, lines = [], []
    for i, a in enumerate(asked):
        if a.get("parent_id") and not wrong("nested-lines-from-the-platform-are-kept"):
            continue
        item_id = (a.get("item") or {}).get("id")
        quantity = a.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise Refusal(422, "invalid_parameter", "A quantity is a whole number from 1.", path=f"$.line_items[{i}].quantity")
        p = item_of(item_id)
        if p is None:
            raise Refusal(422 if not CONF.mcp_call else 200, "not_found", f"Item {item_id} is not found.", path=f"$.line_items[{i}].item.id")
        if p["stock"] == 0:
            raise Refusal(422 if not CONF.mcp_call else 200, "out_of_stock", f"{p['title']} is out of stock.", path=f"$.line_items[{i}]")
        if quantity > p["stock"]:
            if not wrong("quantity-revised-without-a-word"):
                messages.append({"type": "warning", "code": "quantity_adjusted", "content": f"Only {p['stock']} are in stock. The quantity was set to that.", "path": f"$.line_items[{len(lines)}].quantity"})
            quantity = p["stock"]
        known = next((x for x in old if x["id"] == a.get("id") and not x.get("parent_id")), None)
        lines.append({"id": known["id"] if known else new_id("li"), "item": priced_item(p, item_id), "quantity": quantity})
        for part, n in p.get("parts", ()):
            q = PRODUCTS[part]
            lines.append({"id": new_id("li"), "parent_id": lines[-1]["id"] if not lines[-1].get("parent_id") else lines[-1]["parent_id"], "item": {"id": part, "title": q["title"], "price": 0}, "quantity": n * quantity})
    if not [x for x in lines if not x.get("parent_id")]:
        raise Refusal(422, "field_required", "At least one item is needed.", path="$.line_items")
    return lines, messages


def priced_item(p, item_id):
    item = {"id": item_id, "title": p["title"], "price": p["price"]}
    if p.get("catch_weight") and not wrong("line-without-its-unit-price"):
        item["unit_price"] = copy.deepcopy(CATCH_WEIGHT)
    return item


def shipping_options(country, subtotal, lines, currency_text="$"):
    free = subtotal > 10000 or any(item_of(x["item"]["id"]).get("ships_free") for x in lines if not x.get("parent_id"))
    abroad = country not in (None, "US")
    out = [{"id": "std-ship", "title": "Free Standard Shipping" if free else "Standard Shipping", "description": {"plain": "Arrives in 5 to 8 days"}, "amount": 0 if free else 500}]
    out.append({"id": "exp-ship-intl", "title": "International Express", "description": {"plain": "Arrives in 3 to 5 days, customs included"}, "amount": 2500} if abroad else
               {"id": "exp-ship-us", "title": "Express Shipping", "description": {"plain": "Arrives in 1 to 2 days"}, "amount": 1500})
    if wrong("option-titles-the-same"):
        for o in out:
            o["title"] = "Shipping"
    if wrong("option-titles-differ-by-a-space"):
        for i, o in enumerate(out):
            o["title"] = "Shipping" + " " * i
    for o in out:
        cost = f"${o['amount'] / 100:.2f}"
        if wrong("description-is-the-title"):
            o["description"] = {"plain": o["title"]}
        if wrong("description-is-the-total"):
            o["description"] = {"plain": cost}
        if wrong("description-holds-title-and-total"):
            o["description"] = {"plain": f"{o['title']}, {cost}"}
        a = o.pop("amount")
        o["totals"] = [{"type": "total", "amount": a}]
    return out


def option_cost(o):
    return next(t["amount"] for t in o["totals"] if t["type"] == "total")


def price(c, with_discount=True):
    """Fills in line totals, discounts and totals of a checkout or cart. The shop is the one that says what things cost."""
    subtotal = 0
    for x in c["line_items"]:
        amount = x["item"]["price"] * x["quantity"]
        if wrong("line-total-forgets-the-quantity"):
            amount = x["item"]["price"]
        x["totals"] = [{"type": "subtotal", "amount": amount}, {"type": "total", "amount": amount}]
        if not x.get("parent_id"):
            subtotal += amount
    totals = [{"type": "subtotal", "amount": subtotal}]
    applied, rest, messages = [], subtotal, []
    codes = c.get("codes") or []
    for code in codes:
        kind = CODES.get(code.upper())
        if not kind:
            messages.append({"type": "warning", "code": "discount_code_invalid", "content": f"The code {code} is not known.", "path": "$.discounts.codes"})
            continue
        off = min(rest, rest * kind[1] // 100 if kind[0] == "percent" else kind[1])
        rest -= off
        top = [i for i, x in enumerate(c["line_items"]) if not x.get("parent_id")]
        applied.append({"code": code.upper(), "title": kind[2], "amount": off, "method": "across", "allocations": [{"path": f"$.line_items[{top[0]}]", "amount": off}]})
    off = subtotal - rest
    if off:
        totals.append({"type": "items_discount", "display_text": "Discount", "amount": off if wrong("discount-is-positive") else -off})
    c["applied"], c["code_messages"] = applied, messages
    deposit = sum(item_of(x["item"]["id"]).get("deposit", 0) * x["quantity"] for x in c["line_items"] if not x.get("parent_id"))
    if deposit:
        totals.append({"type": "com.example.deposit", "display_text": "Tray deposit", "amount": deposit})
        if wrong("unknown-total-without-text"):
            del totals[-1]["display_text"]
        if wrong("unknown-total-with-blank-text"):
            totals[-1]["display_text"] = " "
    ship = selected_option(c)
    if ship is not None:
        totals.append({"type": "fulfillment", "display_text": "Shipping", "amount": option_cost(ship)})
    taxes = [(n, a * x["quantity"]) for x in c["line_items"] if not x.get("parent_id") for n, a in item_of(x["item"]["id"]).get("taxes", ())]
    if taxes:
        totals.append({"type": "tax", "display_text": "Tax", "amount": sum(a for _, a in taxes), "lines": [{"display_text": n, "amount": a} for n, a in taxes]})
        if wrong("sub-lines-do-not-add-up"):
            totals[-1]["lines"][0]["amount"] += 1
    if wrong("negative-fee"):
        totals.append({"type": "fee", "amount": -100})
    if wrong("negative-fee-once-a-code-is-used") and codes:
        totals.append({"type": "fee", "amount": -100})
    total = sum(t["amount"] for t in totals)
    if wrong("two-subtotals"):
        totals.append({"type": "subtotal", "amount": 0})
    totals.append({"type": "total", "amount": total})
    if wrong("two-totals"):
        totals.append({"type": "total", "amount": total})
    c["totals"], c["total"] = totals, total


def selected_option(c):
    for m in c.get("methods") or []:
        for g in m.get("groups") or []:
            for o in g["options"]:
                if o["id"] == g.get("selected_option_id"):
                    return o
    return None


ADDRESS = ("street_address", "extended_address", "address_locality", "address_region", "postal_code", "address_country", "first_name", "last_name", "phone_number")


def same_address(a, b):
    return all((a.get(k) or None) == (b.get(k) or None) for k in ADDRESS[:6])


def make_methods(c, asked, customer):
    """Shipping and pickup as the platform asked for them. A selected destination is always one of those listed, exactly once."""
    out = []
    top = [x["id"] for x in c["line_items"] if not x.get("parent_id")]
    sub = sum(x["item"]["price"] * x["quantity"] for x in c["line_items"] if not x.get("parent_id"))
    old = {m["id"]: m for m in c.get("methods") or []}
    for a in asked:
        kind = a.get("type") or "shipping"
        was = old.get(a.get("id")) or (next(iter(old.values())) if len(old) == 1 and not a.get("id") else None)
        m = {"id": a.get("id") or (was or {}).get("id") or new_id("method"), "type": kind, "line_item_ids": [i for i in a.get("line_item_ids") or top if i in top] or top}
        if kind == "pickup":
            place = {"id": "shop_main_street", "type": "business_location", "name": "The shop on Main Street", "address": {"street_address": "1 Main St", "address_locality": "Springfield", "address_region": "IL", "postal_code": "62704", "address_country": "US"}}
            if wrong("location-without-a-name"):
                del place["name"]
            if wrong("location-with-another-type"):
                place["type"] = "shipping_address"
            m["destinations"] = [place]
            m["groups"] = [{"id": new_id("group"), "line_item_ids": m["line_item_ids"], "options": [{"id": "pickup", "title": "Pick up at the shop", "totals": [{"type": "total", "amount": 0}]}], "selected_option_id": None}]
            out.append(m)
            continue
        saved = [dict(x, type="shipping_address") for x in (customer or {}).get("addresses", [])]
        if wrong("saved-addresses-without-sign-in") and not saved:
            saved = [dict(x, type="shipping_address") for k in CUSTOMERS.values() if k["email"] == (c.get("buyer") or {}).get("email") for x in k["addresses"]]
        places = []
        for d in a.get("destinations") or []:
            d = {k: v for k, v in d.items() if v not in (None, "")}
            known = next((s for s in saved if same_address(s, d)), None)
            if known and not d.get("id"):
                d = dict(known)
            places.append({"type": "shipping_address", **d, "id": d.get("id") or new_id("dest")})
        if not places and was and was["type"] == kind:
            places = was["destinations"]
        for s in saved:
            if not any(p["id"] == s["id"] for p in places):
                places.append(s)
        chosen = a.get("selected_destination_id")
        if chosen is None and len(places) == 1 and a.get("destinations"):
            chosen = places[0]["id"]
        if chosen and not any(p["id"] == chosen for p in places):
            c["notes"].append(error("not_found", "The selected destination is not one of those listed.", path="$.fulfillment.methods[0].selected_destination_id"))
            chosen = None
        if chosen and len(places) > 1:
            other = next(p for p in places if p["id"] != chosen)
            if wrong("another-destination-is-selected"):
                chosen = other["id"]
            if wrong("selected-id-names-another-place"):
                keep = {"id": chosen, "type": "shipping_address"}
                places = [dict(other, **keep) if p["id"] == chosen else p for p in places]
            if wrong("selected-destination-is-not-listed"):
                places = [p for p in places if p["id"] != chosen]
            if wrong("selected-destination-is-listed-twice"):
                places = places + [dict(other, id=chosen)]
        m["destinations"] = places
        m["selected_destination_id"] = chosen
        if chosen:
            to = next((p for p in places if p["id"] == chosen), {})
            options = shipping_options(to.get("address_country"), sub, c["line_items"])
            wish = next((g.get("selected_option_id") for g in a.get("groups") or [] if g.get("selected_option_id")), None)
            if wish and not any(o["id"] == wish for o in options):
                c["notes"].append(error("not_found", "The selected option is not offered for this destination.", path="$.fulfillment.methods[0].groups[0].selected_option_id"))
                wish = None
            before = (was or {}).get("groups") or [{}]
            m["groups"] = [{"id": before[0].get("id") or new_id("group"), "line_item_ids": m["line_item_ids"], "options": options, "selected_option_id": wish}]
            if wrong("one-group-per-line"):
                m["groups"] = [{"id": new_id("group"), "line_item_ids": [i], "options": options, "selected_option_id": wish} for i in m["line_item_ids"]]
        out.append(m)
    return out


# ---------------------------------------------------------------- payment terms

def make_terms(c):
    """Pay now, half now and half later, or all in 30 days. The later ones cost 1 % more, so choosing one changes the total."""
    pay = c.setdefault("payment", {})
    wanted = pay.get("selected_term_id") or "now"
    fee = 0 if wanted == "now" else max(1, c["total"] // 100)
    if fee:
        c["totals"].insert(-1, {"type": "fee", "display_text": "Paying later", "amount": fee})
        c["totals"][-1]["amount"] += fee
        c["total"] += fee
    base = c["total"] - fee
    later = base + max(1, base // 100)
    day = datetime.now(timezone.utc) + timedelta(days=30)
    due = c.setdefault("due", day.strftime("%Y-%m-%dT00:00:00Z"))
    half = later // 2
    pay["selected_term_id"] = wanted
    pay["terms"] = [
        {"id": "now", "title": "Pay now", "schedules": [{"id": "now_1", "type": "upfront", "description": "All of it now", "amount": base}]},
        {"id": "halves", "title": "Half now, half in 30 days", "schedules": [{"id": "h_1", "type": "upfront", "description": "The first half", "amount": half}, {"id": "h_2", "type": "scheduled", "due_at": due, "description": "The second half", "amount": later - half}]},
        {"id": "net30", "title": "All in 30 days", "schedules": [{"id": "n_1", "type": "scheduled", "due_at": due, "description": "All of it", "amount": later}]}]


# ---------------------------------------------------------------- checkouts

def lines_out(c):
    return copy.deepcopy(c["line_items"])


def checkout_out(c):
    """What a platform sees. No credential, no order while it is being placed."""
    messages = copy.deepcopy(c.get("notes", []) + c.get("code_messages", []))
    policies = []
    for i, x in enumerate(c["line_items"]):
        for code, policy in item_of(x["item"]["id"]).get("disclosures", ()):
            m = {"type": "warning", "code": code, "content": "Contains hazelnuts and walnuts." if not policy else "Final sale. It cannot be returned.", "path": f"$.line_items[{i}]", "presentation": "disclosure"}
            if wrong("disclosure-as-a-plain-notice"):
                m["presentation"] = "notice"
            if policy:
                policies.append({"type": policy, "description": {"plain": "Final sale."}, "applies_to": [f"$.line_items[{i}]"]})
                if wrong("disclosure-code-is-not-the-policy"):
                    m["code"] = "com.example.other"
                if wrong("second-disclosure-code-is-not-the-policy"):
                    policies.append({"type": "com.example.no_warranty", "description": {"plain": "No warranty."}, "applies_to": [f"$.line_items[{i}]"]})
                    messages.append({**m, "code": "com.example.something_else", "content": "No warranty."})
            messages.append(m)
    status, need = c["status"], []
    if status == "open":
        if selected_option(c) is None:
            need.append(error("missing", "A shipping address and a shipping option are needed.", path="$.fulfillment"))
        status = "incomplete" if need else "ready_for_complete"
        messages += need
    if status == "requires_escalation":
        messages.append(error("review_needed", "Please look at the order on our page.", "recoverable" if wrong("escalation-without-a-buyer-message") else "requires_buyer_review"))
    if wrong("message-path-is-not-jsonpath"):
        for m in messages:
            if m.get("path"):
                m["path"] = m["path"].replace("$.", "/").replace("[", "/").replace("]", "")
    services = {"dev.ucp.shopping": [{"version": CONF.version, "transport": "rest", "endpoint": CONF.base + "/ucp"}]}
    body = {"ucp": envelope(CHECKOUT, DISCOUNT, FULFILLMENT, CONSENT, *([TERMS] if c.get("with_terms") else []), payment_handlers=HANDLERS(), services=services), "id": c["id"], "line_items": lines_out(c), "status": status, "currency": "USD", "totals": copy.deepcopy(c["totals"]), "links": [{"type": "terms_of_service", "url": "https://example.com/terms"}, {"type": "privacy_policy", "url": "https://example.com/privacy"}], "expires_at": c["expires_at"], "continue_url": f"{CONF.base}/continue/{c['id']}"}
    if wrong("continue-url-is-relative"):
        body["continue_url"] = f"/continue/{c['id']}"
    if wrong("continue-url-is-http"):
        body["continue_url"] = body["continue_url"].replace("https://", "http://")
    if status == "requires_escalation" and wrong("escalation-without-a-link"):
        del body["continue_url"]
    if messages:
        body["messages"] = messages
    if policies:
        body["policies"] = policies
    for k in ("buyer", "context", "cart_id"):
        if c.get(k):
            body[k] = copy.deepcopy(c[k])
    if c.get("methods"):
        body["fulfillment"] = {"methods": copy.deepcopy(c["methods"])}
    if c.get("codes"):
        body["discounts"] = {"codes": list(c["codes"]), "applied": copy.deepcopy(c["applied"])}
    pay = copy.deepcopy(c.get("payment") or {})
    pay.pop("handlers", None)
    if not wrong("credential-comes-back"):
        for i in pay.get("instruments") or []:
            i.pop("credential", None)
    if pay:
        body["payment"] = pay
    if c.get("order_id") and (status == "completed" or wrong("order-shown-too-early")):
        body["order"] = {"id": c["order_id"], "permalink_url": f"{CONF.base}/order/{c['order_id']}"}
    return body


def HANDLERS():
    return {"dev.mock.payment_handler": [{"id": "mock_payment_handler", "version": CONF.version, "available_instruments": [{"type": "card"}]}]}


def take_consent(c, buyer, sent):
    """The buyer as sent, with only those consent entries this shop has offered."""
    if not buyer:
        return
    b = {k: v for k, v in buyer.items() if k != "consent" and v is not None}
    offered = copy.deepcopy((c.get("buyer") or {}).get("consent") or PURPOSES)
    said = buyer.get("consent") if sent else None
    for name, p in (said or {}).items():
        if name not in offered and wrong("unknown-consent-purpose-is-kept"):
            offered[name] = p
        if name not in offered or not isinstance(p, dict):
            continue
        for k in ("granted", "source"):
            if k in p:
                offered[name][k] = p[k]
        for seg, s in (p.get("segments") or {}).items():
            if seg in offered[name]["segments"]:
                offered[name]["segments"][seg].update({k: s[k] for k in ("granted", "source") if k in s})
            elif wrong("unknown-consent-segment-is-kept"):
                offered[name]["segments"][seg] = s
    c["buyer"] = {**b, "consent": offered}


def fill(c, body, req, create):
    """Puts what the platform asked for into the checkout and prices it."""
    c["notes"] = []
    if body.get("line_items") is not None:
        c["line_items"], c["notes"] = make_lines(body["line_items"], c.get("line_items") or [])
    take_consent(c, body.get("buyer"), not create)
    if body.get("context"):
        c["context"] = body["context"]
        for claim in body["context"].get("eligibility") or []:
            if wrong("unknown-claim-stops-the-checkout"):
                raise Refusal(422, "eligibility_invalid", f"The claim {claim} is not known.", path="$.context.eligibility")
    if "discounts" in body and body["discounts"] is not None:
        c["codes"] = list(dict.fromkeys(body["discounts"].get("codes") or []))
    if body.get("fulfillment") is not None:
        c["methods"] = make_methods(c, body["fulfillment"].get("methods") or [], req.customer)
    elif c.get("methods"):
        c["methods"] = make_methods(c, [{**m, "groups": m.get("groups")} for m in c["methods"]], req.customer)
    p = body.get("payment") or {}
    if p.get("instruments") is not None:
        c.setdefault("payment", {})["instruments"] = p["instruments"]
    price(c)
    if c.get("with_terms"):
        want = p.get("selected_term_id")
        if want is not None and want not in ("now", "halves", "net30"):
            c["notes"].append(error("invalid_parameter", "There is no such payment term. The selection stays as it was.", path="$.payment.selected_term_id"))
        elif want is not None:
            c["payment"]["selected_term_id"] = want
        make_terms(c)


def create_checkout(req, body):
    with_terms = TERMS in req.capabilities
    if body.get("cart_id"):
        cart = STORE["carts"].get(body["cart_id"])
        if not cart or cart.get("canceled"):
            raise Refusal(404 if not CONF.mcp_call else 200, "not_found", "The cart is not found.", path="$.cart_id")
        if not wrong("each-conversion-makes-a-new-checkout"):
            for c in STORE["checkouts"].values():
                if c.get("cart_id") == cart["id"] and c["status"] == "open":
                    return 200, checkout_out(c)
        body = dict(body)
        if not wrong("cart-lines-from-the-payload") or not body.get("line_items"):
            body["line_items"] = [x for x in lines_out(cart) if not x.get("parent_id")]
        if cart.get("buyer") and not (wrong("cart-buyer-from-the-payload") and body.get("buyer")):
            body["buyer"] = {k: v for k, v in cart["buyer"].items() if k != "consent"}
        if cart.get("context") and not wrong("cart-context-from-the-payload"):
            body["context"] = cart["context"]
        codes = cart.get("codes") or []
        if wrong("cart-codes-are-dropped"):
            codes = []
        if wrong("only-the-first-cart-code-is-carried"):
            codes = codes[:1]
        if codes:
            body["discounts"] = {"codes": codes}
    c = {"id": new_id("chk"), "status": "open", "line_items": [], "with_terms": with_terms, "webhook": req.webhook, "ap2": AP2 in req.capabilities, "cart_id": body.get("cart_id"), "expires_at": (datetime.now(timezone.utc) + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if body.get("line_items") is None:
        raise Refusal(422, "field_required", "At least one item is needed.", path="$.line_items")
    fill(c, body, req, True)
    if wrong("caller-writes-our-fields"):
        c["expires_at"] = body.get("expires_at") or c["expires_at"]
    STORE["checkouts"][c["id"]] = c
    return 201, checkout_out(c)


def find(kind, oid):
    x = STORE[kind].get(oid)
    if x is None:
        raise Refusal(404 if not CONF.mcp_call else 200, "not_found", "There is nothing under this id.")
    return x


def settled(c, doing):
    """A completed or canceled checkout stays as it is."""
    if c["status"] in ("completed", "canceled"):
        out = checkout_out(c)
        out["messages"] = [error("invalid_state", f"This checkout is {c['status']}. It cannot be {doing}.", "unrecoverable", "$.status")]
        return 409 if not CONF.mcp_call else 200, out
    return None


def tick(c):
    """An order that is being placed is placed after a moment."""
    if c["status"] == "complete_in_progress" and time.time() > c["ready_at"]:
        c["status"] = "completed"
        order_created(c)


def get_checkout(req, cid):
    c = find("checkouts", cid)
    tick(c)
    return 200, checkout_out(c)


def update_checkout(req, cid, body):
    c = find("checkouts", cid)
    tick(c)
    if c["status"] == "complete_in_progress":
        if wrong("update-during-completion-is-refused-without-a-body"):
            raise Refusal(409, "conflict", "The order is being placed.")
        if wrong("quantity-changes-during-completion"):
            fill(c, {"line_items": body.get("line_items")}, req, False)
        if wrong("items-are-swapped-during-completion"):
            for x in c["line_items"]:
                x["item"] = priced_item(PRODUCTS["pot_ceramic"], "pot_ceramic")
            price(c)
        if wrong("buyer-is-lost-during-completion"):
            c.pop("buyer", None)
        if wrong("shipping-changes-during-completion"):
            for m in c["methods"]:
                m["groups"][0]["selected_option_id"] = m["groups"][0]["options"][-1]["id"]
            price(c)
        if wrong("discount-is-taken-during-completion"):
            c["codes"] = ["WELCOME20"]
            price(c)
        out = checkout_out(c)
        if not wrong("update-during-completion-without-a-message"):
            out.setdefault("messages", []).append(error("conflict", "The order is being placed. Nothing was changed.", "unrecoverable" if wrong("message-during-completion-is-not-recoverable") else "recoverable", "$.status"))
        return 200, out
    done = settled(c, "changed")
    if done:
        return done
    spare = copy.deepcopy(c)
    try:
        fill(c, body, req, False)
    except Refusal:
        STORE["checkouts"][cid] = spare
        raise
    return 200, checkout_out(c)


def cancel_checkout(req, cid):
    c = find("checkouts", cid)
    tick(c)
    if not (wrong("completed-checkout-can-be-canceled") and c["status"] == "completed"):
        done = settled(c, "canceled")
        if done:
            return done
    c["status"] = "canceled"
    return 200, checkout_out(c)


def complete_checkout(req, cid, body):
    c = find("checkouts", cid)
    tick(c)
    done = settled(c, "completed")
    if done:
        return done
    if c["status"] == "complete_in_progress":
        return 200, checkout_out(c)
    if CONF.escalate and c["status"] != "requires_escalation":
        c["status"] = "requires_escalation"
        return 200, checkout_out(c)
    out = checkout_out(c)
    if out["status"] != "ready_for_complete":
        return 200, out
    if c["ap2"] and not ((body.get("ap2") or {}).get("checkout_mandate")):
        if not wrong("ap2-mandate-is-not-asked-for"):
            out["messages"] = out.get("messages", []) + [error("mandate_required", "A signed checkout mandate is needed.", "recoverable", "$.ap2.checkout_mandate")]
            return 200, out
    instruments = (body.get("payment") or {}).get("instruments") or []
    chosen = next((i for i in instruments if i.get("selected")), instruments[0] if instruments else None)
    if chosen is None:
        out["messages"] = out.get("messages", []) + [error("field_required", "A payment instrument is needed.", "recoverable", "$.payment.instruments")]
        return 200, out
    if (chosen.get("credential") or {}).get("token") == "fail_token":
        out["messages"] = out.get("messages", []) + [error("payment_declined", "The payment was declined. Try another card.", "recoverable", "$.payment.instruments[0]")]
        return 200, out
    c.setdefault("payment", {})["instruments"] = instruments if wrong("credential-comes-back") else [{k: v for k, v in i.items() if k != "credential"} for i in instruments]
    c["order_id"] = new_id("order")
    if CONF.slow:
        c["status"], c["ready_at"] = "complete_in_progress", time.time() + 1.5
        return 200, checkout_out(c)
    c["status"] = "completed"
    order_created(c)
    return 200, checkout_out(c)


# ---------------------------------------------------------------- carts

def cart_out(c):
    caps = [CART, DISCOUNT, CONSENT]
    services = {"dev.ucp.shopping": [{"version": CONF.version, "transport": "embedded", "schema": f"https://ucp.dev/{SPEC_RELEASE}/services/shopping/embedded.openrpc.json", "config": {"delegate": ["fulfillment.address_change"]}}]}
    if wrong("embedded-cart-without-delegate"):
        services["dev.ucp.shopping"][0]["config"] = {}
    body = {"ucp": envelope(*caps, services=services), "id": c["id"], "line_items": lines_out(c), "currency": "USD", "totals": copy.deepcopy(c["totals"]), "continue_url": f"{CONF.base}/cart/{c['id']}"}
    messages = copy.deepcopy(c["notes"] + c["code_messages"])
    if any(item_of(x["item"]["id"]).get("action") for x in c["line_items"]):
        body["actions"] = {"com.example.age_check": [{"id": f"age_{c['id'][-6:]}", "config": {"minimum_age": 18}}]}
    if messages:
        body["messages"] = messages
    for k in ("buyer", "context"):
        if c.get(k):
            body[k] = copy.deepcopy(c[k])
    if c.get("codes"):
        body["discounts"] = {"codes": list(c["codes"]), "applied": copy.deepcopy(c["applied"])}
    return body


def fill_cart(c, body):
    lines, c["notes"] = make_lines(body.get("line_items") or [], c.get("line_items") or [])
    c["line_items"] = lines
    if body.get("buyer"):
        c["buyer"] = {k: v for k, v in body["buyer"].items() if k != "consent"}
    if body.get("context"):
        c["context"] = body["context"]
    if "discounts" in body and body["discounts"] is not None:
        c["codes"] = list(dict.fromkeys(body["discounts"].get("codes") or []))
    price(c)


def create_cart(req, body):
    c = {"id": new_id("cart")}
    fill_cart(c, body)
    STORE["carts"][c["id"]] = c
    return 201, cart_out(c)


def get_cart(req, cid):
    c = find("carts", cid)
    if c.get("canceled"):
        raise Refusal(404 if not CONF.mcp_call else 200, "not_found", "The cart was canceled.")
    return 200, cart_out(c)


def update_cart(req, cid, body):
    get_cart(req, cid)
    c = STORE["carts"][cid]
    if wrong("open-action-stops-the-cart") and "actions" in cart_out(c):
        out = cart_out(c)
        out["messages"] = out.get("messages", []) + [error("action_required", "First the age check.", path="$.actions")]
        return 200, out
    fill_cart(c, body)
    return 200, cart_out(c)


def cancel_cart(req, cid):
    c = find("carts", cid)
    if c.get("canceled"):
        return 200, cart_out(c)
    out = cart_out(c)
    c["canceled"] = True
    if wrong("canceled-cart-comes-back-empty"):
        out["line_items"] = []
    if wrong("canceled-cart-without-its-buyer"):
        out.pop("buyer", None)
    return 200, out


# ---------------------------------------------------------------- orders and their events

def order_created(c):
    lines = []
    for x in c["line_items"]:
        lines.append({"id": x["id"], "item": copy.deepcopy(x["item"]), "quantity": {"original": x["quantity"], "total": x["quantity"], "fulfilled": 0}, "totals": copy.deepcopy(x["totals"]), "status": "processing", **({"parent_id": x["parent_id"]} if x.get("parent_id") else {})})
    to = {}
    for m in c.get("methods") or []:
        to = next((p for p in m["destinations"] if p["id"] == m.get("selected_destination_id")), to)
    to = {k: v for k, v in to.items() if k in ADDRESS}
    expect = [{"id": new_id("exp"), "line_items": [{"id": x["id"], "quantity": x["quantity"]} for x in c["line_items"]], "method_type": "shipping", "destination": to, "description": (selected_option(c) or {}).get("title", "")}]
    o = {"id": c["order_id"], "checkout_id": c["id"], "permalink_url": f"{CONF.base}/order/{c['order_id']}", "line_items": lines, "fulfillment": {"expectations": expect, "events": []}, "currency": "USD", "totals": copy.deepcopy(c["totals"])}
    if c.get("with_terms"):
        t = next(t for t in c["payment"]["terms"] if t["id"] == c["payment"]["selected_term_id"])
        o["payment"] = {"accepted_term": copy.deepcopy(t)}
        if wrong("order-without-its-term"):
            del o["payment"]
    STORE["orders"][o["id"]] = {"order": o, "webhook": c["webhook"]}
    announce(o["id"])


def order_out(o):
    caps = [ORDER] + ([TERMS] if o.get("payment") else [])
    return {"ucp": envelope(*caps), **copy.deepcopy(o)}


def get_order(req, oid):
    return 200, order_out(find("orders", oid)["order"])


def change_order(req, oid, sent):
    """Not in UCP, which has only Get Order: the sample server's own endpoint, used by four tests of the suite."""
    o = find("orders", oid)["order"]
    adjustments, events = sent.get("adjustments") or [], (sent.get("fulfillment") or {}).get("events") or []
    if not isinstance(adjustments, list) or not isinstance(events, list):
        raise Refusal(422, "invalid_request", "adjustments and events are lists.")
    for a in adjustments:
        if not isinstance(a, dict) or not all(isinstance(a.get(k), str) for k in ("id", "type", "occurred_at")) or a.get("status") not in ("pending", "completed", "failed"):
            raise Refusal(422, "invalid_request", "An adjustment has an id, a type, a time and a status: pending, completed or failed.")
    o["fulfillment"]["events"] = events
    if adjustments:
        o["adjustments"] = adjustments
    return 200, order_out(o)


def ship(req, oid):
    if req.headers.get("simulation-secret") != CONF.secret:
        raise Refusal(403, "forbidden", "Only the shop itself ships.")
    o = find("orders", oid)["order"]
    for x in o["line_items"]:
        x["quantity"]["fulfilled"], x["status"] = x["quantity"]["total"], "fulfilled"
    o["fulfillment"]["events"].append({"id": new_id("evt"), "occurred_at": now(), "type": "shipped", "line_items": [{"id": x["id"], "quantity": x["quantity"]["total"]} for x in o["line_items"]], "tracking_number": "TEST123", "tracking_url": "https://example.com/track/TEST123"})
    if wrong("a-line-is-lost-on-the-way") and len(o["line_items"]) > 0:
        o["line_items"] = [dict(x, id=new_id("li")) for x in o["line_items"]]
    announce(oid, update=True)
    return 200, {"status": "shipped"}


KEY = ec.generate_private_key(ec.SECP256R1())
KID = "shop_key_1"


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def jwk():
    n = KEY.public_key().public_numbers()
    return {"kid": KID, "kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "x": b64u(n.x.to_bytes(32, "big")), "y": b64u(n.y.to_bytes(32, "big"))}


def announce(oid, update=False):
    entry = STORE["orders"][oid]
    if not entry["webhook"]:
        return
    body = order_out(entry["order"])
    if update and wrong("update-event-is-only-the-change"):
        body = {"id": oid, "ucp": body["ucp"], "fulfillment": body["fulfillment"]}
    if wrong("event-with-empty-totals"):
        body["totals"] = []
    if wrong("event-lines-are-only-ids"):
        body["line_items"] = [{"id": x["id"]} for x in body["line_items"]]
    if wrong("no-event-for-a-new-order") and not update:
        return
    raw = json.dumps(body).encode()
    threading.Thread(target=deliver, args=(entry["webhook"], raw, new_id("evt"), str(int(time.time()))), daemon=True).start()


def deliver(url, raw, event_id, stamp):
    """An RFC 9421 signature over the request and the event headers. The same event is sent again until it is taken."""
    u = urllib.parse.urlsplit(url)
    for n in range(6):
        if n and wrong("retry-with-a-new-id"):
            event_id = new_id("evt")
        if n and wrong("retry-with-a-new-time"):
            stamp = str(int(stamp) + n)
        head = {"Content-Type": "application/json", "UCP-Agent": f'profile="{CONF.base}/.well-known/ucp"', "Content-Digest": f"sha-256=:{base64.b64encode(hashlib.sha256(raw).digest()).decode()}:", "Webhook-Id": event_id, "Webhook-Timestamp": stamp}
        if wrong("digest-of-something-else"):
            head["Content-Digest"] = f"sha-256=:{base64.b64encode(hashlib.sha256(raw + b' ').digest()).decode()}:"
        parts = {"@method": "POST", "@authority": u.netloc.lower(), "@path": u.path or "/", **{k.lower(): v for k, v in head.items()}}
        names = ["@method", "@authority", "@path", "content-digest", "content-type", "ucp-agent", "webhook-id", "webhook-timestamp"]
        params = "(" + " ".join(f'"{x}"' for x in names) + f');created={int(time.time())};keyid="{KID}"'
        text = "\n".join([f'"{x}": {parts[x]}' for x in names] + [f'"@signature-params": {params}'])
        r, s = decode_dss_signature(KEY.sign(text.encode(), ec.ECDSA(hashes.SHA256())))
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        if wrong("signature-does-not-verify"):
            sig = bytes([sig[0] ^ 1]) + sig[1:]
        if not wrong("event-is-not-signed"):
            head.update({"Signature-Input": f"sig1={params}", "Signature": f"sig1=:{base64.b64encode(sig).decode()}:"})
        if wrong("event-without-ucp-agent"):
            del head["UCP-Agent"]
        try:
            c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=5)
            c.request("POST", u.path or "/", raw, head)
            ok = c.getresponse().status < 300
        except OSError:
            ok = False
        if ok or wrong("no-second-try"):
            return
        time.sleep(0.2 * (n + 1))


# ---------------------------------------------------------------- catalog

def variants(p, pick=None):
    out = []
    for vid, opts in p["variants"] or [(p["id"], {})]:
        v = {"id": vid, "title": p["title"] + ("" if not opts else f", {opts['Size']}, {opts['Color']}"), "description": {"plain": p["title"]}, "price": {"amount": p["price"], "currency": "USD"}, "availability": {"available": p["stock"] > 0}}
        if opts:
            v["options"] = [{"name": k, "label": x} for k, x in opts.items()]
        u = p.get("unit_price") or (CATCH_WEIGHT if p.get("catch_weight") else None)
        if u:
            u = copy.deepcopy(u)
            if not p.get("catch_weight"):
                if wrong("unit-price-in-another-currency"):
                    u["currency"] = "EUR"
                if wrong("unit-price-with-two-units"):
                    u["reference"]["unit"] = "FOT"
                if wrong("unit-price-with-a-measure-of-zero"):
                    u["measure"]["value"] = 0
                if wrong("unit-price-is-one-cent-off"):
                    u["amount"] += 1
                if wrong("unit-price-with-a-fraction"):
                    u["amount"] += 0.5
            v["unit_price"] = u
        out.append(v)
    if pick:
        out.sort(key=lambda v: v["id"] != pick)
    return out


def product_out(p, vs, detail=False, chosen=None):
    o = {"id": p["id"], "title": p["title"], "description": {"plain": p["title"]}, "price_range": {"min": {"amount": p["price"], "currency": "USD"}, "max": {"amount": p["price"], "currency": "USD"}}, "variants": vs}
    if p["variants"]:
        names = {}
        for _, opts in p["variants"]:
            for k, x in opts.items():
                names.setdefault(k, dict.fromkeys([]))[x] = None
        o["options"] = [{"name": k, "values": [{"label": x, **({"available": True, "exists": True} if detail else {})} for x in xs]} for k, xs in names.items()]
        if detail and not wrong("product-without-selected"):
            o["selected"] = [{"name": k, "label": x} for k, x in (chosen or {s["name"]: s["label"] for s in vs[0]["options"]}).items()]
    return o


def search(req, body):
    q, filters = body.get("query"), body.get("filters")
    if not (isinstance(q, str) and q.strip()) and not filters and not wrong("empty-search-is-served"):
        raise Refusal(400, "invalid_request", "A search needs a query or a filter.", path="$.query", rpc=-32602)
    hits = [p for p in PRODUCTS.values() if (q or "").lower() in (p["title"] + p["id"]).lower()]
    page = body.get("pagination") or {}
    limit = page.get("limit") or (1000 if wrong("no-default-page-size") else PAGE)
    start = int(page["cursor"][2:]) if re.fullmatch(r"p_\d+", page.get("cursor") or "") else 0
    if wrong("every-page-is-the-first"):
        start = 0
    out = [product_out(p, variants(p)) for p in hits[start:start + limit]]
    more = start + limit < len(hits)
    return 200, {"ucp": envelope(SEARCH), "products": out, "pagination": {"has_next_page": more, "total_count": len(hits), **({"cursor": f"p_{start + limit}"} if more else {})}}


def lookup(req, body):
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids:
        raise Refusal(400, "invalid_request", "ids is a list of at least one id.", path="$.ids", rpc=-32602)
    if len(ids) > MAX_IDS and not wrong("any-number-of-ids"):
        raise Refusal(400, "request_too_large", f"At most {MAX_IDS} ids at a time.", path="$.ids", rpc=-32602)
    out, seen = [], {}
    for i in ids if wrong("ids-are-not-deduplicated") else dict.fromkeys(ids):
        p = item_of(i)
        if p is None or (wrong("variant-ids-are-not-known") and i in VARIANT_OF):
            continue
        if p["id"] not in seen or wrong("one-product-per-id"):
            seen[p["id"]] = {}
            out.append((p, seen[p["id"]]))
        vid = i if i in VARIANT_OF else (p["variants"][0][0] if p["variants"] else p["id"])
        seen[p["id"]].setdefault(vid, []).append({"id": i, "match": "exact" if i == vid else "featured"})
    products = []
    for p, inputs in out:
        vs = [dict(v, inputs=inputs[v["id"]]) for v in variants(p) if v["id"] in inputs]
        if wrong("variants-nobody-asked-for"):
            vs += [v for v in variants(p) if v["id"] not in inputs]
        products.append(product_out(p, vs))
    return 200, {"ucp": envelope(LOOKUP), "products": products}


def get_product(req, body):
    i = body.get("id")
    p = item_of(i)
    if p is None:
        raise Refusal(404 if not CONF.mcp_call else 200, "not_found", "There is no such product.", path="$.id")
    chosen = {s["name"]: s["label"] for s in body.get("selected") or []}
    vs = variants(p, None if wrong("requested-variant-is-not-first") else i if i in VARIANT_OF else None)
    if chosen and p["variants"]:
        fits = [v for v in vs if all({"name": k, "label": x} in v["options"] for k, x in chosen.items())]
        vs = fits + [v for v in vs if v not in fits]
    full = {s["name"]: s["label"] for s in vs[0].get("options", [])}
    if wrong("selected-is-always-the-default"):
        full = p["variants"][0][1] if p["variants"] else {}
    return 200, {"ucp": envelope(LOOKUP), "product": product_out(p, vs, True, full)}


# ---------------------------------------------------------------- the profile

def profile():
    v, at = CONF.version, f"https://ucp.dev/{SPEC_RELEASE}"
    s, sch = f"{at}/specification", f"{at}/schemas"
    page = lambda spec, schema, **more: [{"version": v, "spec": f"{s}/{spec}", "schema": f"{sch}/{schema}", **more}]
    caps = {
        CHECKOUT: page("shopping/checkout", "shopping/checkout.json"), CART: page("shopping/cart", "shopping/cart.json"), ORDER: page("shopping/order", "shopping/order.json"),
        DISCOUNT: page("shopping/extensions/discount", "shopping/discount.json", extends=[CHECKOUT, CART]), FULFILLMENT: page("shopping/extensions/fulfillment", "shopping/fulfillment.json", extends=[CHECKOUT]),
        CONSENT: page("shopping/extensions/buyer-consent", "shopping/buyer_consent.json", extends=[CHECKOUT, CART]),
        SEARCH: page("shopping/catalog/search", "shopping/catalog_search.json"), LOOKUP: page("shopping/catalog/lookup", "shopping/catalog_lookup.json"),
        TERMS: page("payment/extensions/terms", "common/payment_terms.json", extends=[CHECKOUT, ORDER]), AP2: page("payment/extensions/ap2-mandates", "common/payment_ap2_mandate.json", extends=[CHECKOUT]),
        IDENTITY: page("identity-linking", "common/identity_linking.json", config={"scopes": {f"{CONSENT}:manage": {}} if not CONF.gated else {f"{SEARCH}:read": {}}}),
    }
    rest = {"version": v, "transport": "rest", "spec": f"{s}/overview", "schema": f"{at}/services/shopping/rest.openapi.json", "endpoint": CONF.base + "/ucp"}
    mcp = {"version": v, "transport": "mcp", "spec": f"{s}/overview", "schema": f"{at}/services/shopping/mcp.openrpc.json", "endpoint": CONF.base + "/mcp"}
    emb = {"version": v, "transport": "embedded", "spec": f"{s}/overview", "schema": f"{at}/services/shopping/embedded.openrpc.json"}
    return {"ucp": {"version": v, "services": {"dev.ucp.shopping": [rest, mcp, emb]}, "capabilities": caps, "payment_handlers": {"dev.mock.payment_handler": [{"id": "mock_payment_handler", "version": v, "spec": f"{s}/overview", "schema": f"{sch}/payment_handler.json", "available_instruments": [{"type": "card"}], "config": {}}]}}, "keys": [jwk()], "signing_keys": [jwk()]}


PROFILES = {}


def read_agent(value):
    """The platform's profile, from the UCP-Agent header or the MCP meta."""
    m = re.search(r'profile="([^"]+)"', value or "")
    if not m:
        raise Refusal(400, "invalid_profile_url", "UCP-Agent with a profile URL is needed.", rpc=-32001)
    url = m.group(1)
    if url not in PROFILES:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                PROFILES[url] = json.load(r)
        except (OSError, ValueError) as e:
            raise Refusal(424, "profile_unreachable", "The platform's profile cannot be read.", rpc=-32001) from e
    ucp = PROFILES[url].get("ucp") or {}
    if str(ucp.get("version")) > CONF.version:
        raise Refusal(422, "version_unsupported", f"This shop speaks {CONF.version}.", rpc=-32001)
    theirs = ucp.get("capabilities") or {}
    names = set(theirs) if isinstance(theirs, dict) else {x.get("name") for x in theirs}
    hook = None
    for name, entries in theirs.items() if isinstance(theirs, dict) else ():
        for e in entries if isinstance(entries, list) else [entries]:
            hook = (e.get("config") or {}).get("webhook_url") or hook
    return names, hook


# ---------------------------------------------------------------- HTTP and MCP

class Request:
    def __init__(self, headers):
        self.headers = headers
        self.capabilities, self.webhook, self.customer = set(), None, None

    def signed_in(self):
        t = self.headers.get("authorization")
        if t:
            who = CUSTOMERS.get(t[7:]) if t.lower().startswith("bearer ") else None
            if who is None:
                raise Refusal(401, "identity_required", "The token is not valid.", "requires_buyer_input", headers={"WWW-Authenticate": f'Bearer realm="{CONF.base}", error="invalid_token"'})
            self.customer = who


def once(key, name, sent, run):
    """The same key and the same body get the same answer. The same key and another body get 409."""
    if not key:
        return run()
    finger = hashlib.sha256(json.dumps([name, sent], sort_keys=True).encode()).hexdigest()
    old = STORE["keys"].get(key)
    if old and old[0] == finger and not wrong("key-is-not-remembered"):
        return copy.deepcopy(old[1])
    if old and old[0] != finger and not wrong("key-with-another-body-is-served"):
        raise Refusal(409, "idempotency_conflict", "This key was used with another body.", rpc=-32000)
    answer = run()
    if answer[0] < 500:
        STORE["keys"][key] = (finger, copy.deepcopy(answer))
    return answer


ROUTES = [
    ("POST", r"/checkout-sessions", create_checkout, True), ("GET", r"/checkout-sessions/([^/]+)", get_checkout, False), ("PUT", r"/checkout-sessions/([^/]+)", update_checkout, True),
    ("POST", r"/checkout-sessions/([^/]+)/complete", complete_checkout, True), ("POST", r"/checkout-sessions/([^/]+)/cancel", cancel_checkout, False),
    ("POST", r"/carts", create_cart, True), ("GET", r"/carts/([^/]+)", get_cart, False), ("PUT", r"/carts/([^/]+)", update_cart, True), ("POST", r"/carts/([^/]+)/cancel", cancel_cart, False),
    ("GET", r"/orders/([^/]+)", get_order, False), ("PUT", r"/orders/([^/]+)", change_order, True), ("POST", r"/catalog/search", search, True), ("POST", r"/catalog/lookup", lookup, True), ("POST", r"/catalog/product", get_product, True),
]
TOOLS = {  # name: (function, name of the body argument, takes an id, needs a key)
    "create_checkout": (create_checkout, "checkout", False, False), "get_checkout": (get_checkout, None, True, False), "update_checkout": (update_checkout, "checkout", True, False),
    "complete_checkout": (complete_checkout, "checkout", True, True), "cancel_checkout": (cancel_checkout, None, True, True), "create_cart": (create_cart, "cart", False, False),
    "get_cart": (get_cart, None, True, False), "update_cart": (update_cart, "cart", True, False), "cancel_cart": (cancel_cart, None, True, True), "get_order": (get_order, None, True, False),
    "search_catalog": (search, "catalog", False, False), "lookup_catalog": (lookup, "catalog", False, False), "get_product": (get_product, "catalog", False, False)}


def rpc_error(rid, code, message, data=None):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message, **({"data": data} if data else {})}}


def mcp(headers, msg):
    """One JSON-RPC message. (http status, answer or None)"""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return 400, rpc_error(None, -32600, "Not a JSON-RPC 2.0 request.")
    rid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return 202, None
    if method == "initialize":
        return 200, {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "ucp-test-shop", "version": "1"}}}
    names = [n for n in TOOLS if not (wrong("mcp-lists-one-tool-less") and n == "cancel_checkout") and not (wrong("mcp-without-get-product") and n == "get_product") and not (wrong("mcp-lists-no-search") and n == "search_catalog") and not (wrong("mcp-lists-one-cart-tool-less") and n == "cancel_cart")]
    if method == "tools/list":
        return 200, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [{"name": n, "description": n.replace("_", " "), "inputSchema": {"type": "object"}} for n in names]}}
    if method != "tools/call":
        return 200, rpc_error(rid, -32603 if wrong("mcp-wrong-code-for-an-unknown-method") else -32601, "Method not found.")
    name, args = params.get("name"), params.get("arguments") or {}
    if name not in names:
        return 200, rpc_error(rid, -32602, f"Unknown tool: {name}")
    run, arg, takes_id, needs_key = TOOLS[name]
    CONF.mcp_call = True
    try:
        meta = args.get("meta") or {}
        req = Request(headers)
        agent = (meta.get("ucp-agent") or {}).get("profile")
        req.capabilities, req.webhook = read_agent(f'profile="{agent}"' if agent else "")
        req.signed_in()
        key = meta.get("idempotency-key")
        if needs_key and not key:
            raise Refusal(400, "invalid_request", "meta.idempotency-key is needed.", rpc=-32602)
        call = [req] + ([args.get("id")] if takes_id else []) + ([args.get(arg) or {}] if arg else [])
        _, body = once(key, name, call[1:], lambda: run(*call))
    except Refusal as e:
        if e.rpc is not None:
            return (200 if e.rpc == -32602 else e.status), rpc_error(rid, e.rpc, e.content, {"code": e.code, "content": e.content})
        if wrong("mcp-business-outcome-is-an-error"):
            return 200, rpc_error(rid, -32000, e.content)
        body = e.body()
    finally:
        CONF.mcp_call = False
    return 200, {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": json.dumps(body)}], "structuredContent": body}}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, status, body, headers=None):
        raw = b"" if body is None else json.dumps(body).encode()
        if wrong("order-holds-nan") and body and "checkout_id" in body:
            raw = raw[:-1] + b', "com.example.score": NaN}'
        if body is not None and "messages" in body and status >= 400:
            if wrong("refusal-body-is-not-json"):
                raw = b"<h1>Not found</h1>"
            if wrong("refusal-body-holds-nan"):
                raw = raw[:-1] + b', "retry_after": NaN}'
            if wrong("refusal-body-is-utf-16"):
                raw = json.dumps(body, ensure_ascii=False).encode("utf-16")
        self.send_response(status)
        for k, v in {"Content-Type": "application/json", "Content-Length": str(len(raw)), **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def serve(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = urllib.parse.urlsplit(self.path).path
        head = {k.lower(): v for k, v in self.headers.items()}
        try:
            with LOCK:
                status, body, more = self.answer(self.command, path, head, raw)
        except Refusal as e:
            status, body, more = e.status, e.body(), e.headers
        self.reply(status, body, more)

    do_GET = do_POST = do_PUT = do_DELETE = serve

    def answer(self, method, path, head, raw):
        if path == "/.well-known/ucp":
            return 200, profile(), {"Cache-Control": "public, max-age=60"}
        if path.startswith("/.well-known/oauth-protected-resource"):
            rest = path[len("/.well-known/oauth-protected-resource"):]
            return 200, {"resource": CONF.base + rest, "authorization_servers": [CONF.base], "scopes_supported": [f"{SEARCH}:read"], "bearer_methods_supported": ["header"]}, {}
        if path == "/.well-known/oauth-authorization-server":
            return 200, {"issuer": CONF.base, "authorization_endpoint": CONF.base + "/oauth/authorize", "token_endpoint": CONF.base + "/oauth/token", "scopes_supported": [f"{SEARCH}:read"], "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token", "urn:ietf:params:oauth:grant-type:jwt-bearer"], "token_endpoint_auth_methods_supported": ["client_secret_basic", "private_key_jwt"], "code_challenge_methods_supported": ["S256"]}, {}
        try:
            body = json.loads(raw) if raw.strip() else {}
        except ValueError as e:
            raise Refusal(400, "invalid_json", "The body is not JSON.") from e
        if path == "/mcp" and method == "POST":
            status, out = mcp(head, body)
            return status, out, {}
        req = Request(head)
        m = re.fullmatch(r"/testing/ship/([^/]+)", path)
        if m and method == "POST":
            return (*ship(req, m.group(1)), {})
        if not path.startswith("/ucp/"):
            raise Refusal(404, "not_found", "There is nothing here.")
        if not isinstance(body, dict):
            raise Refusal(400, "invalid_request", "The body is a JSON object.")
        for verb, pattern, run, with_body in ROUTES:
            m = re.fullmatch(pattern, path[4:])
            if m and verb == method:
                if wrong("no-product-endpoint") and run is get_product:
                    break
                req.capabilities, req.webhook = read_agent(head.get("ucp-agent"))
                req.signed_in()
                if CONF.gated and run is search and req.customer is None:
                    raise Refusal(401, "identity_required", "Sign in to search.", "requires_buyer_input", headers={"WWW-Authenticate": f'Bearer realm="{CONF.base}"'})
                args = [req, *m.groups()] + ([body] if with_body else [])
                key = head.get("idempotency-key") if method != "GET" else None
                status, out = once(key, method + path, body, lambda: run(*args))
                return status, out, {}
        raise Refusal(404, "not_found", "There is nothing here.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8183)
    p.add_argument("--version", default="2026-08-25")
    p.add_argument("--cert")
    p.add_argument("--key")
    p.add_argument("--secret", default="super-secret-sim-key")
    p.add_argument("--break", dest="wrong", default=None)
    p.add_argument("--slow", action="store_true", help="an order takes a moment to be placed")
    p.add_argument("--escalate", action="store_true", help="the buyer has to look at every order once")
    p.add_argument("--gated", action="store_true", help="searching needs a signed-in buyer")
    a = p.parse_args()
    CONF.__dict__.update(version=a.version, wrong=a.wrong, secret=a.secret, slow=a.slow, escalate=a.escalate, gated=a.gated, mcp_call=False, base=f"{'https' if a.cert else 'http'}://localhost:{a.port}")
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    if a.cert:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(a.cert, a.key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
