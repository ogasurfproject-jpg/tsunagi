"""Runs a file of cases against seller.py: python3 run_cases.py FILE"""
import json
import sys

import seller as M

doc = json.load(open(sys.argv[1], encoding="utf-8"))
T = 1000  # the token's expires_at on the processor's clock
MONEY = {"fulfillment", "tax", "fees"}


def terms_of(s):
    t = {"currency": s.get("currency", "usd"), "line_items": [{"id": a, "quantity": b, "total": c} for a, b, c in s["line_items"]]}
    t.update({k: s[k] for k in MONEY if k in s})
    t.update(visible(s))
    return t


def visible(s):
    """Buyer-visible fields that are no amount, each under its own JSONPath."""
    out = {}
    if "disclosures" in s:
        out["$.line_items[0].disclosures"] = s["disclosures"]
    if "locale" in s:
        out["$.locale"] = s["locale"]
    for i, x in enumerate(s.get("links", [])):
        out["$.links[%d]" % i] = x
    for i, x in enumerate(s.get("fulfillment_options", [])):
        for k, v in x.items():
            out["$.fulfillment_options[%d].%s" % (i, k)] = v
    for i, x in enumerate(s.get("line_item_fields", [])):
        for k, v in x.items():
            out["$.line_items[%d].%s" % (i, k)] = v
    if "fulfillment_details" in s:
        out["$.fulfillment_details"] = s["fulfillment_details"]
    return out


def change_of(u):
    return dict({k: u[k] for k in MONEY if k in u}, **visible(u))


def when(at):
    if at is None:
        return T - 500
    if at == "after T":
        return T + 1
    return T + int(at[1:] or 0)


def rev(name):
    return None if name is None else "r" + name.split("_")[1]


def body_of(c, default):
    b = {}
    if c.get("payment_data") != "absent":
        b["credential"] = c.get("credential", default)
    if "expected_revision" in c:
        b["expected_revision"] = rev(c["expected_revision"])
    if "approved_purchase" in c:
        b["approved_purchase"] = c["approved_purchase"]
    if "authentication_result" in c:
        b["authentication_result"] = c["authentication_result"]
    if "mandate_expires_at" in c:
        b["mandate_expires_at"] = when(c["mandate_expires_at"])
    if "fulfillment_details" in c:
        b["update"] = visible({"fulfillment_details": c["fulfillment_details"]})
    return b


READ = {"id", "status", "session", "first", "update", "refused", "issuer", "complete", "expect",
        "approved", "token", "line_items_hash_input", "pins"}  # these four say in words or again what the others hold


def run(case):
    p = M.Processor()
    s = M.Seller(terms_of(case["session"]), p, case["complete"].get("seller_clock_offset_s", 0))
    for name in ("spt", "spt_A"):
        p.add_token(name, T)
    p.add_token("spt_B", T + 1000)
    issuer = case.get("issuer", "")
    first, seen = case.get("first"), {}
    early = first and first.get("result") == "409 session_changed" and "update" in case
    if early:                                            # 4c: the change came before the first complete
        s.update(change_of(case["update"]))
    if first:
        p.now = when(first.get("at"))
        want = str(first.get("result", ""))
        if "authentication_required" in want:
            p.answers = ["authentication_required"]
        elif want == "5xx":
            p.answers = ["unavailable"]
        a = s.complete(first["idempotency_key"], body_of(first, "spt"))
        seen["first"] = a
        if "authentication_required" in want:
            assert a["http"] == 200 and a["status"] == "authentication_required", a
            assert a["revision"] == rev(first["revision_after"]), a
        elif want.startswith("409"):
            assert a["http"] == 409 and a["code"] == want.split()[1], a
        elif first.get("committed"):
            assert a["http"] == 200 and len(p.charges) == 1, a
        elif want == "5xx":
            assert a["http"] >= 500 and not p.charges, a
    if "update" in case and not early:
        s.update(change_of(case["update"]))
        want = case["update"].get("session_status_after")
        if want:
            assert (s.status == "authentication_required") == (want == "authentication_required"), s.status
    if "update" in case:
        assert s.revision == rev(case["update"]["new_revision"]), s.revision
    if "refused" in case:                                # a complete that is refused before the one the case looks at
        c = case["refused"]
        p.answers = ["declined"] if "decline" in c["result"] else []
        a = s.complete(c["idempotency_key"], body_of(c, "spt"))
        want = c["result"].split()
        assert not p.charges and (a["code"] == "payment_declined" if p.calls and want[0] == "decline" else
                                  (str(a["http"]), a["code"]) == (want[0], want[1])), a
    assert not set(case) - READ, "not read: %s" % (set(case) - READ)
    p.answers = []
    if "no authentication_metadata" in issuer:
        p.answers = ["authentication_without_metadata"]
    elif "requires authentication" in issuer or "asks for authentication again" in issuer:
        p.answers = ["authentication_required"]
    elif "declines" in issuer:
        p.answers = ["declined"]
    c = case["complete"]
    p.now = when(c.get("at"))
    calls, charges, orders = p.calls, len(p.charges), len(s.orders)
    a = s.complete(c.get("idempotency_key", "K0"), body_of(c, "spt"))
    return s, p, a, p.calls - calls, p.charges[charges:], len(s.orders) - orders


def check(case):
    s, p, a, calls, charges, orders = run(case)
    e, bad = case["expect"], []

    def need(ok, what):
        if not ok:
            bad.append(what)
    st = e.get("status")
    if isinstance(st, int):
        need(a["http"] == st, "http %s" % a["http"])
    elif st == "4xx" or (st and "decline" in st):
        need(400 <= a["http"] < 500, "http %s" % a["http"])
        if "decline" in st:
            need(a["code"] == "payment_declined", a.get("code"))
    elif st == "refused, without charging":
        need(400 <= a["http"] < 500, "http %s" % a["http"])
    elif st:  # refused as for an expired token
        need(a.get("code") == "token_expired", a.get("code"))
    for k in ("code", "param", "type"):
        if k in e:
            need(a.get(k) == e[k], "%s %s" % (k, a.get(k)))
    if "code_not" in e:
        need(a.get("code") != e["code_not"], a.get("code"))
    if "authentication_metadata" in e:
        need(a.get("authentication_metadata"), "no authentication_metadata")
    if e.get("refused_by") == "delegated_token":
        need(a.get("code") == "token_expired" and calls == 1, "%s, calls %d" % (a.get("code"), calls))
    if e.get("refused_by") == "not approved_purchase":
        need(a.get("code") != "purchase_changed", a.get("code"))
    if "psp_called" in e:
        need((calls > 0) == e["psp_called"], "processor calls %d" % calls)
    if "charged_total" in e:
        total = sum(x["amount"] for x in p.charges)
        need(total == e["charged_total"], "charged %d" % total)
    if "orders_created" in e:
        need(orders == e["orders_created"], "orders %d" % orders)
    if "session_status" in e:
        need(s.status == e["session_status"], s.status)
    if "session_status_not" in e:
        need(s.status != e["session_status_not"], s.status)
    if "revision_after" in e:
        need(s.revision == rev(e["revision_after"]) == a.get("revision"), "%s, answer says %s" % (s.revision, a.get("revision")))
    if "revision_after_update" in e:
        need(s.revision == rev(e["revision_after_update"]), s.revision)
    if "message_resolution" in e:
        m = [x for x in a.get("session", {}).get("messages", [])
             if x["resolution"] == e["message_resolution"] and x["param"] == e["message_param"]]
        need(m, "messages %s" % a.get("session", {}).get("messages"))
    if "refusal_record" in e:
        r = s.refusals[-1] if s.refusals else {}
        w = e["refusal_record"]
        need(all(r.get(k) == w[k] for k in ("code", "approved_purchase", "recomputed")) and r.get("charged") is False,
             "record %s" % r)
        for k in ("expected_revision", "revision"):
            if k in w:
                need(r.get(k) == rev(w[k]), "record has %s %s" % (k, r.get(k)))
    if "session" in e:
        now = a.get("session", {})
        need(now.get("revision") == rev(e["session"]["revision"]) and now.get("total") == e["session"]["total"], "session %s" % now)
    if "snapshot" in e:
        kept, w = (s.snapshots[-1] if s.snapshots else {}), e["snapshot"]
        need(kept.get("revision") == rev(w["revision"]) and kept.get("approved_purchase") == w["approved_purchase"]
             and kept.get("terms", {}).get("$.line_items[0].disclosures") == w["disclosures"], "snapshot %s" % kept)
    known = {"status", "code", "param", "type", "refused_by", "psp_called", "charged_total", "orders_created",
             "session_status", "session_status_not", "revision_after", "revision_after_update", "message_resolution",
             "message_param", "refusal_record", "session", "snapshot", "note", "not", "level", "code_not",
             "authentication_metadata"}
    need(not set(e) - known, "expectation not read: %s" % (set(e) - known))
    return bad


good = 0
for case in doc["cases"]:
    try:
        bad = check(case)
    except Exception as x:
        bad = ["%s: %s" % (type(x).__name__, x)]
    good += not bad
    print("%s  %s%s" % ("ok " if not bad else "NO ", case["id"], "" if not bad else "  " + "; ".join(map(str, bad))))
print("%d of %d" % (good, len(doc["cases"])))
sys.exit(good != len(doc["cases"]))
