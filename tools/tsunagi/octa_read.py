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
The clock ("at") is each Worker's own and is counted apart, as witness minus journal in seconds.
"""
import collections, hashlib, json, sys

NON_EVENT = {"EPOCH_START", "END", "DROP", "COVERAGE", "POLICY"}
OWN = {"class", "hash", "seq", "at", "reason", "status", "decision_seq"}   # each log's own; "at" is compared apart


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
            r = json.loads(ln.decode("utf-8"))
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
            if r.get("lost_total") != sum(int(x.get("lost", 0)) for x in recs if x.get("class") == "DROP"):
                probs.append("%s: END lost_total is not the sum of DROP records" % name)
        prev = r["hash"]
    if recs[-1].get("class") != "END":
        probs.append("%s: no END record" % name)
    days = {x.get("day") for x in recs if "day" in x}
    if len(days) > 1:
        probs.append("%s: more than one day named" % name)
    return recs, probs


def read(jraw, wraw):
    J, pj = chain(jraw, "journal")
    W, pw = chain(wraw, "witness")
    out = {"chain": J[0].get("chain", "octa-chain.v1") if J else None, "journal_sha256": hashlib.sha256(jraw).hexdigest(), "witness_sha256": hashlib.sha256(wraw).hexdigest(),
           "journal_problems": pj, "witness_problems": pw}
    dec = [r for r in J if r.get("class") in ("decision", "request")]   # the office journal says decision, the site's request
    req = [r for r in W if r.get("class") == "REQUEST"]
    out["decisions"], out["requests"] = len(dec), len(req)
    seqs = [r.get("seq") for r in dec]
    out["decision_numbers_in_order"] = seqs == list(range(len(dec)))
    by_seq = {r.get("seq"): r for r in dec}
    answered = [r for r in req if r.get("status") == 200]
    out["requests_answered_200"] = len(answered)
    paired, differs, unknown, skews, only_j, only_w = set(), [], [], [], set(), set()
    for r in answered:
        s = r.get("decision_seq")
        d = by_seq.get(s)
        if d is None:
            unknown.append(s)
            continue
        if s in paired:
            differs.append({"decision_seq": s, "field": "(witnessed twice)"})
        paired.add(s)
        only_j.update(set(d) - set(r) - OWN); only_w.update(set(r) - set(d) - OWN)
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
    out["journal_end_hash"] = J[-1]["hash"] if J and J[-1].get("class") == "END" else None
    out["witness_end_hash"] = W[-1]["hash"] if W and W[-1].get("class") == "END" else None
    out["consistent"] = not (pj or pw or unknown or out["decisions_not_witnessed"] or differs
                             or not out["decision_numbers_in_order"])
    return out


if __name__ == "__main__":
    print(json.dumps(read(open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read()), indent=1))
