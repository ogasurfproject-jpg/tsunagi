"""A small seller for "completion against the approved session" (ACP SEP #325).

Written from rfcs/rfc.agentic_checkout.md 4.4, 4.4.1, 6 and 6.9 at f987612,
before the conformance cases of that change were opened. In memory, no network.
Two things were wrong at the first run and are marked "first run". A third was found
when the text changed (48ad608): the end of a mandate was reported as the token having expired.
Since 317c9fc the text says that a refused `complete` leaves the session as it was. The seller
kept the update that such a call carried, and no longer does.
"""
import copy
import hashlib
import json


def jcs(value):
    """RFC 8785 for what this hash needs: arrays, strings and integers."""
    if isinstance(value, bool) or value is None or isinstance(value, float):
        raise TypeError("only strings, integers and arrays occur in this hash")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return "[" + ",".join(jcs(v) for v in value) + "]"


def line_items_hash(line_items):
    rows = [[i["id"], i["quantity"], i["total"]] for i in line_items]
    return hashlib.sha256(jcs(rows).encode("utf-8")).hexdigest()


def canonical_body(body):
    """6.2: semantic JSON equality. Key order does not matter, null is not absent, 1.0 is 1."""
    def norm(v):
        if isinstance(v, dict):
            return {k: norm(x) for k, x in v.items()}
        if isinstance(v, list):
            return [norm(x) for x in v]
        if isinstance(v, float) and v.is_integer():
            return int(v)
        return v
    return json.dumps(norm(body), sort_keys=True, ensure_ascii=False)


class Processor:
    """The party that commits the charge. Its clock decides whether a token has expired."""

    def __init__(self):
        self.now = 0
        self.tokens = {}     # token -> {"expires_at", "used"}
        self.answers = []    # scripted answers of the issuer, used in order; default "ok"
        self.calls = 0
        self.charges = []

    def add_token(self, token, expires_at):
        self.tokens[token] = {"expires_at": expires_at, "used": False}

    def expired(self, token):
        return self.now >= self.tokens[token]["expires_at"]

    def charge(self, token, amount, currency):
        self.calls += 1
        t = self.tokens[token]
        if t["used"]:
            return "token_used"
        if self.expired(token):
            return "token_expired"
        answer = self.answers.pop(0) if self.answers else "ok"
        if answer == "ok":
            t["used"] = True
            self.charges.append({"token": token, "amount": amount, "currency": currency})
        return answer


class Seller:
    """terms: every buyer-visible field. line_items: [{"id", "quantity", "total"}]."""

    def __init__(self, terms, processor, clock_offset=0):
        self.terms = copy.deepcopy(terms)
        self.processor = processor
        self.clock_offset = clock_offset  # advisory only, never decides (6.9)
        self.rev = 1
        self.status = "ready_for_payment"
        self.hold = None                  # {"credential", "ends_at"}
        self.orders = []
        self.outcomes = {}                # key -> {"body", "answer", "approved_purchase"}
        self.refusals = []
        self.snapshots = []
        self.seen = {self.revision: copy.deepcopy(self.terms)}

    # session

    @property
    def revision(self):
        return "r%d" % self.rev

    def amount(self):
        return total_of(self.terms)

    def digest(self):
        return {"amount": self.amount(), "currency": self.terms["currency"],
                "line_items_hash": line_items_hash(self.terms["line_items"])}

    def session(self):
        return {"revision": self.revision, "status": self.status, "total": self.amount(),
                "terms": copy.deepcopy(self.terms), "messages": []}

    def update(self, change):
        """A buyer-visible change makes a new revision and ends a hold. A write that changes nothing does neither."""
        after = dict(self.terms, **copy.deepcopy(change))
        if after == self.terms:
            return self.session()
        self.terms = after
        self.rev += 1
        self.seen[self.revision] = copy.deepcopy(self.terms)
        if self.hold:
            self.hold = None
            self.status = "ready_for_payment"
        return self.session()

    def _end_hold_if_over(self):
        if self.hold and self.processor.now >= self.hold["ends_at"]:
            self.hold = None
            self.status = "ready_for_payment"
            return True
        return False

    # complete

    def complete(self, key, body):
        if not key:
            return self._error(400, "idempotency_key_required", None)
        fingerprint = canonical_body(body)
        kept = self.outcomes.get(key)
        if kept:
            if kept["body"] != fingerprint:
                return self._error(422, "idempotency_conflict", None)
            return dict(copy.deepcopy(kept["answer"]), replayed=True)
        answer = self._first(body)
        if answer["http"] >= 500:      # 6.5, first run: this was missing
            return answer
        self.outcomes[key] = {"body": fingerprint, "answer": copy.deepcopy(answer),
                              "approved_purchase": copy.deepcopy(body.get("approved_purchase"))}
        return answer

    def _first(self, body):
        credential = body.get("credential")  # first run: body["credential"] fell over while held
        result = body.get("authentication_result")
        held = self.hold
        over = self._end_hold_if_over()
        if over and result is not None and credential == held["credential"]:
            # 6.9: only the clock of the party that commits says that the token has expired. A mandate ending is not that.
            return self._error(400, "token_expired" if self.processor.expired(credential) else "mandate_expired", None)
        if self.hold:
            if result is None:
                return self._error(400, "requires_3ds", "$.authentication_result")
            if credential != self.hold["credential"]:
                return self._error(400, "invalid_credential", "$.payment_data.instrument.credential")

        before = (self.terms, self.rev, dict(self.seen), self.hold, self.status)
        if body.get("update"):
            self.update(body["update"])

        expected = body.get("expected_revision")
        approved = body.get("approved_purchase")
        now = self.digest()
        if expected is not None and expected != self.revision:
            return self._refuse("session_changed", "$.expected_revision", expected, approved, now, before)
        if approved is not None and approved != now:
            return self._refuse("purchase_changed", "$.approved_purchase", expected, approved, now, before)

        if credential not in self.processor.tokens:
            self._as_it_was(before)
            return self._error(400, "missing", "$.payment_data")
        second = self.hold is not None
        said = self.processor.charge(credential, now["amount"], now["currency"])
        if said == "ok":
            self.hold = None
            self.status = "completed"
            self.orders.append({"amount": now["amount"], "currency": now["currency"]})
            self.snapshots.append({"revision": self.revision, "terms": copy.deepcopy(self.terms),
                                   "approved_purchase": copy.deepcopy(approved)})
            return {"http": 200, "status": "completed", "order": len(self.orders), "revision": self.revision}
        if said == "unavailable":
            self._as_it_was(before)
            return self._error(503, "processor_unavailable", None)
        if said == "authentication_required" and not second:
            mandate = body.get("mandate_expires_at")
            ends = self.processor.tokens[credential]["expires_at"]
            self.hold = {"credential": credential, "ends_at": min(ends, mandate) if mandate is not None else ends}
            self.status = "authentication_required"
            return {"http": 200, "status": "authentication_required", "revision": self.revision,
                    "authentication_metadata": True}
        self._as_it_was(before)
        if second:                         # the issuer has answered, so there is nothing left to hold for (7i)
            self.hold = None
            self.status = "ready_for_payment"
        if said in ("token_expired", "token_used"):
            return self._error(400, said, None)
        return self._error(400, "payment_declined", None)  # also a challenge with no metadata, or a second one

    def _as_it_was(self, before):
        """4.4.1 since 317c9fc: a refused complete keeps none of the updates it carried."""
        self.terms, self.rev, self.seen, self.hold, self.status = before

    def _error(self, http, code, param):
        return {"http": http, "type": "invalid_request", "code": code, "param": param,
                "status": self.status, "revision": self.revision}

    def _refuse(self, code, param, expected, approved, now, before):
        checked = self.terms               # the session as it would have been
        self._as_it_was(before)
        self.refusals.append({"approved_purchase": copy.deepcopy(approved), "recomputed": copy.deepcopy(now),
                              "code": code, "expected_revision": expected, "revision": self.revision,
                              "charged": False})
        answer = self._error(409, code, param)
        answer["session"] = self.session()
        if code == "session_changed" and expected in self.seen:
            approved_terms = self.seen[expected]
            moved = [k for k in sorted(set(approved_terms) | set(checked)) if approved_terms.get(k) != checked.get(k)]
            answer["changes"] = [{"field": k, "from": approved_terms.get(k), "to": checked.get(k)} for k in moved]
            if total_of(approved_terms) == total_of(checked):
                answer["session"]["messages"] = [{"resolution": "requires_buyer_review", "param": k} for k in moved]
        return answer


def total_of(t):
    return sum(i["total"] for i in t["line_items"]) + t.get("fulfillment", 0) + t.get("tax", 0) + t.get("fees", 0)
