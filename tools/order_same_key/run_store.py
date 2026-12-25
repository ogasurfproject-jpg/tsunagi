"""Runs the pairs of order-same-key-v0 (pairs.json beside this file) against a store, and judges what it answered and
recorded with reader.py by the rules of SPEC.md. Standard library only, Python 3.9 or later; it uses no network.

    python3 run_store.py --store "COMMAND" --reuse-codes CODE[,CODE] [--pairs FILE] [--timeout SECONDS] [--json OUT]

The store is a command, run once per request (README.md):
    COMMAND request STATE_DIR     one request {order_key, terms, terms_digest} on stdin; one answer on stdout
    COMMAND log STATE_DIR         the store's record on stdout: a list of entries as SPEC.md writes them
Each pair gets a new, empty STATE_DIR. The first request is sent once. The second is sent as many times as the pair says;
a call that prints no answer (it stopped, or printed something that is not one JSON object) counts as sent and not
answered, and the request is sent again, at most twice in a row. An answer is what the call printed, whatever its exit
status. A pair whose store fails where nothing can be judged is one wrong row, and the others still run.

A pair whose second request is sent more than once is also read in time: after the first answer to the second request
the store's record is read, and the next one is sent a little over a second later (so that a store that keeps whole
seconds shows a moved time). If the record then held one refusal entry for the key and the offered digest, the record
read at the end must still hold that one entry, with the same `at` and the same `code` (SPEC.md: `at` is the time of the
first refusal). If it does not, a pair that would be refused_named is record_unclear, and the row says what moved.

--reuse-codes names the codes the store uses for one meaning only: this key was already used for other terms. Give an
empty value (--reuse-codes "") for a store that has none. Exit 0 when every pair is answered as SPEC.md asks, else 1."""
import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402


class Broken(Exception):
    """The store gave nothing that can be judged."""


def call(store, what, state, data, timeout):
    """The JSON value the store printed, or None when it printed none."""
    try:
        p = subprocess.run(store + [what, state], input=data, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    except OSError as e:
        raise Broken("the store could not be started: %s" % e)
    try:
        return json.loads(p.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None


def ask(store, state, req, timeout):
    """Send one request until it is answered: (answer, times sent)."""
    data = json.dumps({k: req[k] for k in ("order_key", "terms", "terms_digest")}).encode("utf-8")
    for sent in (1, 2, 3):
        got = call(store, "request", state, data, timeout)
        if isinstance(got, dict):
            return got, sent
    raise Broken("no answer to a request, three times in a row")


def read_log(store, state, timeout):
    log = call(store, "log", state, b"", timeout)
    if not isinstance(log, list) or not all(isinstance(e, dict) for e in log):
        raise Broken("the store's log is not a list of entries")
    return log


def entries(log, req):
    """The refusal entries for the key and the offered digest of a request."""
    return [e for e in log if e.get("event") == "refused" and e.get("order_key") == req["order_key"]
            and e.get("offered_digest") == req["terms_digest"]]


def moved(before, after):
    """What changed in the refusal entry between the first refusal and the last, or None."""
    if len(before) != 1:
        return None
    if len(after) != 1:
        return "the refusal was one entry after the first answer and is %d after the last" % len(after)
    for m in ("at", "code"):
        if after[0].get(m) != before[0].get(m):
            return "%s was %s after the first answer and is %s after the last" % (
                m, json.dumps(before[0].get(m)), json.dumps(after[0].get(m)))
    return None


def run_pair(store, codes, p, timeout):
    with tempfile.TemporaryDirectory(prefix="same-key-") as state:
        first, n = ask(store, state, p["first"], timeout)
        if first.get("status") != "accepted" or not isinstance(first.get("order_id"), str):
            raise Broken("the first request was not accepted: %s" % json.dumps(first)[:200])
        sent = answered = 0
        reply = before = None
        for i in range(p["second"]["times"]):
            if i == 1:
                before = entries(read_log(store, state, timeout), p["second"])
                time.sleep(1.1)
            reply, n = ask(store, state, p["second"], timeout)
            sent, answered = sent + n, answered + 1
        log = read_log(store, state, timeout)
    case = {"first": dict(p["first"], answer=first),
            "second": {k: p["second"][k] for k in ("order_key", "terms", "terms_digest")},
            "reply": reply, "store_log": log, "reuse_codes": codes}
    case["second"].update(sent=sent, answered=answered)
    try:
        got = reader.read(case)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise Broken("the answers and the record cannot be read (%s: %s)" % (type(e).__name__, e))
    why = moved(before, entries(log, p["second"])) if before is not None else None
    if why and got["verdict"] == "refused_named":
        got = dict(got, verdict="record_unclear")
    return got, case, why


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--reuse-codes", required=True)
    ap.add_argument("--pairs", default=os.path.join(HERE, "pairs.json"))
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--json", metavar="OUT")
    a = ap.parse_args(argv)
    store = shlex.split(a.store)
    codes = [c for c in a.reuse_codes.split(",") if c]
    pairs = json.load(open(a.pairs, encoding="utf-8"))["pairs"]
    rows, wrong = [], 0
    for p in pairs:
        try:
            got, case, why = run_pair(store, codes, p, a.timeout)
            row = {"name": p["name"], "want": p["want"], "got": got["verdict"], "orders": got["orders"],
                   "sent": case["second"]["sent"], "answered": case["second"]["answered"], "case": case}
            if why:
                row["moved"] = why
        except Broken as e:
            row = {"name": p["name"], "want": p["want"], "got": "error", "error": str(e)}
        row["ok"] = row["got"] == p["want"] and row.get("orders") == 1
        wrong += not row["ok"]
        rows.append(row)
        print("%-4s %-30s want %-16s got %-18s%s" % ("ok" if row["ok"] else "NG", p["name"], p["want"], row["got"],
                                                     " " + row["error"] if "error" in row else
                                                     " " + row["moved"] if "moved" in row else
                                                     "" if row["ok"] else " (orders %s)" % row["orders"]))
    print("%d of %d pairs as SPEC.md asks" % (len(rows) - wrong, len(rows)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"store": a.store, "reuse_codes": codes, "rows": rows}, f, indent=1, ensure_ascii=False)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
