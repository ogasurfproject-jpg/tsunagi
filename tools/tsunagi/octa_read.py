#!/usr/bin/env python3
"""A second reader for one OCTA day: the journal (decisions) and the witness (REQUESTs), written from the published bytes
alone, without the producer's own tools.

    python3 -I octa_read.py JOURNAL.jsonl WITNESS.jsonl

Standard library only. It recomputes both chains: octa-chain.v1, whose first hash is sha256 of the policy digest as hex
text, and octa-chain.v2, whose first hash is sha256 of the first record's canonical JSON without "hash"; in both, each
later hash is sha256 of the previous hash, as hex text, followed by the record's canonical JSON without "hash". It checks
the END record (head = the hash before it, records = the event records, lost_total = the DROP records' sum) and that the
decision numbers run 0, 1, 2, ... Then it pairs the two logs: each witness REQUEST answered 200 names the decision it
carried (decision_seq), so the pairing is one to one, not a multiset, and every field both records carry is compared.
The clock ("at") is each Worker's own and is counted apart, as witness minus journal in seconds. The loss a door
declares in DROP records (its "lost" counts, an upper bound) is read from both logs and must be declared in both, with
the same total; "drop" says what was found, apart from the pairing.

Given the front door (office or site) and the day, it also holds each log to the shapes the published logs have: every
event record of the journal is of the door's one class (the office's decision, the site's request) and every event of
the witness a REQUEST, each log names its own producer and that day, a sequence number is an integer and not true or
1.0, and a witness record carries every field of the decision it names (the office journal's run_id apart). In
octa-chain.v1 the first record is not bound by the chain (its hash is the policy digest's), so the day it names is read
but is not evidence; day_bound_by_chain says which.

A line is read strictly (loads). The hash is taken over the record as it was read, so a text that reads as another
record under the same hash must not be read at all: a member named twice (one parser keeps the first value, another the
last), and a number no double can hold (1e999 and 7e400 are both read as infinity, and both were hashed as the word
Infinity). NaN, Infinity and half a surrogate pair are refused with them. The author found the number in his own checker on
2026-12-27 (vlc-1 1.4.22-draft) and told us; until then this reader took both.

An integer is kept digit for digit, up to 640 digits. Python itself reads one of up to 4,300, and of as few as 640 where
PYTHONINTMAXSTRDIGITS says so (sys.int_info.str_digits_check_threshold), so without a limit of its own this reader gave the
same bytes two answers on two machines. A longer one is refused here, everywhere with the same words.
"""
import collections, hashlib, json, math, sys

NON_EVENT = {"EPOCH_START", "END", "DROP", "COVERAGE", "POLICY"}
OWN = {"class", "hash", "seq", "at", "reason", "status", "decision_seq"}   # each log's own; "at" is compared apart
DOOR = {   # the published logs' shapes: the journal's event class, the two producers, the journal's own fields
    "office": {"event": "decision", "producers": ("octa-edge", "octa-edge-witness"), "journal_only": {"run_id"}},
    "site": {"event": "request", "producers": ("octa-edge-site", "octa-witness-site"), "journal_only": set()},
}


def _int(x):
    return type(x) is int


class Unclear(ValueError):
    """a text that is JSON for some parsers and that this reader does not take, with the reason"""


def _once(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Unclear("a member is named twice")
        d[k] = v
    return d


def _double(text):
    x = float(text)
    if math.isinf(x):
        raise Unclear("a number no double can hold")
    return x


MAX_DIGITS = 640


def _integer(text):
    if len(text.lstrip("-")) > MAX_DIGITS:
        raise Unclear("an integer of more than %d digits" % MAX_DIGITS)
    return int(text)


def _no_constant(text):
    raise Unclear("%s is not a number of JSON" % text)


def loads(b):
    """One JSON text (bytes or str), read so that it can be read in one way only; ValueError otherwise."""
    o = json.loads(b.decode("utf-8") if isinstance(b, bytes) else b, object_pairs_hook=_once, parse_float=_double,
                   parse_int=_integer, parse_constant=_no_constant)
    try:
        canon(o)
    except UnicodeEncodeError:
        raise Unclear("half a surrogate pair") from None
    return o


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def chain(raw, name):
    """(records, problems): the log's records, and what in its chain does not hold."""
    probs, recs = [], []
    lines = raw.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    for i, ln in enumerate(lines, 1):
        try:
            r = loads(ln)
        except Unclear as e:
            return [], ["%s line %d: %s" % (name, i, e)]
        except Exception as e:  # noqa: BLE001
            return [], ["%s line %d: not JSON (%s)" % (name, i, type(e).__name__)]
        if not isinstance(r, dict) or not isinstance(r.get("hash"), str):
            return [], ["%s line %d: not a record with a hash" % (name, i)]
        recs.append(r)
    if not recs:
        return [], ["%s: empty" % name]
    first = recs[0]
    if first.get("class") != "EPOCH_START":
        return recs, probs + ["%s: the first record is not EPOCH_START" % name]
    v2 = first.get("chain") == "octa-chain.v2"
    if not v2 and "chain" in first:
        return recs, probs + ["%s: chain %r is not one this reader knows" % (name, first.get("chain"))]
    prev = None
    for i, r in enumerate(recs, 1):
        body = {k: v for k, v in r.items() if k != "hash"}
        if i == 1 and not v2:   # octa-chain.v1: the root is sha256 of the policy digest as hex text; day, producer
            want = hashlib.sha256(str(r.get("policy_digest", "")).encode()).hexdigest()   # and started_at are unbound
        else:
            want = hashlib.sha256((prev.encode() if prev else b"") + canon(body)).hexdigest()
        if r["hash"] != want:
            probs.append("%s line %d: hash is not the recomputed one" % (name, i))
        if r.get("class") == "END":
            if i != len(recs):
                probs.append("%s line %d: END is not the last record" % (name, i))
            if r.get("head") != prev:
                probs.append("%s: END head is not the hash before it" % name)
            events = sum(1 for x in recs[:-1] if x.get("class") not in NON_EVENT)
            if r.get("records") != events:
                probs.append("%s: END says %r records, the log has %d" % (name, r.get("records"), events))
            if r.get("lost_total") != sum(x["lost"] for x in recs if x.get("class") == "DROP" and _int(x.get("lost"))):
                probs.append("%s: END lost_total is not the sum of DROP records" % name)
        prev = r["hash"]
    if recs[-1].get("class") != "END":
        probs.append("%s: no END record" % name)
    days = {x.get("day") for x in recs if "day" in x}
    if len(days) > 1:
        probs.append("%s: more than one day named" % name)
    return recs, probs


def shape(recs, name, event, producer, day):
    """what in a log's records is not the shape that door's log has"""
    probs = []
    if not recs:
        return probs
    if recs[0].get("producer") != producer:
        probs.append("%s: the producer is %r, not %s" % (name, recs[0].get("producer"), producer))
    for i, r in enumerate(recs, 1):
        c = r.get("class")
        if c not in NON_EVENT and c != event:
            probs.append("%s line %d: an event of class %r (this log's events are %s)" % (name, i, c, event))
        if "day" in r and r.get("day") != day:
            probs.append("%s line %d: names the day %r, not %s" % (name, i, r.get("day"), day))
        if c == event and not _int(r.get("seq")):
            probs.append("%s line %d: seq is not an integer" % (name, i))
        if event == "REQUEST" and c == event and r.get("status") == 200 and not _int(r.get("decision_seq")):
            probs.append("%s line %d: decision_seq is not an integer" % (name, i))
    return probs


def drops(J, W):
    """The loss a door declares in DROP records (from 2026-12-22 the site writes one into both its logs when an ask could
    not be confirmed; the count, "lost", is an upper bound). Both logs must declare it, and the same total; a DROP in one
    log only, totals that differ, or a count that is not a positive integer are problems. "lost" is None on a day with
    no DROP record."""
    out, probs = {"journal_records": 0, "witness_records": 0, "journal_lost": 0, "witness_lost": 0}, []
    for name, recs in (("journal", J), ("witness", W)):
        for i, r in enumerate(recs, 1):
            if r.get("class") != "DROP":
                continue
            out[name + "_records"] += 1
            n = r.get("lost")
            if _int(n) and n > 0:
                out[name + "_lost"] += n
            else:
                probs.append("%s line %d: a DROP whose lost is not a positive integer (%r)" % (name, i, n))
    if bool(out["journal_records"]) != bool(out["witness_records"]):
        probs.append("a DROP record in the %s only" % ("journal" if out["journal_records"] else "witness"))
    elif out["journal_lost"] != out["witness_lost"]:
        probs.append("the journal declares %d lost, the witness %d" % (out["journal_lost"], out["witness_lost"]))
    out["lost"] = (max(out["journal_lost"], out["witness_lost"])
                   if out["journal_records"] or out["witness_records"] else None)
    out["problems"] = probs
    return out


def read(jraw, wraw, door=None, day=None):
    """door ("office" or "site") and day add the shape checks; without them the reader is as it was."""
    J, pj = chain(jraw, "journal")
    W, pw = chain(wraw, "witness")
    if door is not None:
        D = DOOR[door]
        pj = pj + shape(J, "journal", D["event"], D["producers"][0], day)
        pw = pw + shape(W, "witness", "REQUEST", D["producers"][1], day)
    out = {"chain": J[0].get("chain", "octa-chain.v1") if J else None,
           "day_bound_by_chain": bool(J and W and J[0].get("chain") == "octa-chain.v2" and W[0].get("chain") == "octa-chain.v2"), "journal_sha256": hashlib.sha256(jraw).hexdigest(), "witness_sha256": hashlib.sha256(wraw).hexdigest(),
           "journal_problems": pj, "witness_problems": pw}
    dec = [r for r in J if r.get("class") in ("decision", "request")]   # the office journal says decision, the site's request
    req = [r for r in W if r.get("class") == "REQUEST"]
    out["decisions"], out["requests"] = len(dec), len(req)
    seqs = [r.get("seq") for r in dec]
    out["decision_numbers_in_order"] = all(_int(x) for x in seqs) and seqs == list(range(len(dec)))
    by_seq = {r.get("seq"): r for r in dec if _int(r.get("seq"))}   # True == 1 and 1.0 == 1 in a dict: integers only
    answered = [r for r in req if r.get("status") == 200]
    out["requests_answered_200"] = len(answered)
    paired, differs, unknown, skews, only_j, only_w = set(), [], [], [], set(), set()
    for r in answered:
        s = r.get("decision_seq")
        d = by_seq.get(s) if _int(s) else None
        if d is None:
            unknown.append(s)
            continue
        if s in paired:
            differs.append({"decision_seq": s, "field": "(witnessed twice)"})
        paired.add(s)
        only_j.update(set(d) - set(r) - OWN); only_w.update(set(r) - set(d) - OWN)
        if door is not None:   # a witness record that names the decision must carry what the decision says
            for f in sorted(set(d) - set(r) - OWN - DOOR[door]["journal_only"]):
                differs.append({"decision_seq": s, "field": f + " (not in the witness record)"})
            if "allowed" not in d or "allowed" not in r:
                differs.append({"decision_seq": s, "field": "allowed (not in both records)"})
        for f in sorted((set(r) & set(d)) - OWN):   # the fields both logs carry; each log's own extras are listed
            if r.get(f) != d.get(f):
                differs.append({"decision_seq": s, "field": f})
        if isinstance(r.get("at"), int) and isinstance(d.get("at"), int):
            skews.append(r["at"] - d["at"])
    out["witnessed_naming_no_decision"] = unknown
    out["decisions_not_witnessed"] = sorted(set(by_seq) - paired)
    out["field_differences"] = differs
    out["fields_only_in_journal"], out["fields_only_in_witness"] = sorted(only_j), sorted(only_w)
    out["at_witness_minus_journal"] = dict(sorted(collections.Counter(skews).items()))
    both = None
    for r in dec + answered:
        ks = set(r) - OWN
        both = ks if both is None else both & ks
    key = lambda r: tuple((k, json.dumps(r.get(k))) for k in sorted(both or ()))
    cj, cw = collections.Counter(map(key, dec)), collections.Counter(map(key, answered))
    out["multiset_claimed_not_witnessed"] = sum((cj - cw).values())
    out["multiset_witnessed_not_claimed"] = sum((cw - cj).values())
    out["drop"] = drops(J, W)
    out["journal_end_hash"] = J[-1]["hash"] if J and J[-1].get("class") == "END" else None
    out["witness_end_hash"] = W[-1]["hash"] if W and W[-1].get("class") == "END" else None
    out["consistent"] = not (pj or pw or unknown or out["decisions_not_witnessed"] or differs
                             or not out["decision_numbers_in_order"])
    return out


if __name__ == "__main__":
    print(json.dumps(read(open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read()), indent=1))
