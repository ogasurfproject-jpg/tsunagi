"""A small store for order-same-key-v0, in the form run_store.py calls (README.md): SQLite, standard library only, Python
3.9 or later. It writes a refusal to its record, and commits it, before it answers. The same terms sent again are
refused from the same entry: its count goes up, its at stays the time of the first refusal, and last_at is the latest.

    python3 example_store.py [--code-only] [--in-progress] [--text-only] [--raw-bytes] [--wrong NAME] [--die-once POINT] request STATE_DIR   one request on stdin, the answer on stdout
    python3 example_store.py log STATE_DIR                                          the store's record, as SPEC.md writes it

--wrong NAME makes one of the plausible wrong stores that run_store.py must catch:
    items-only     compares only the items
    first-answer   answers other terms with the first order's answer
    no-record      refuses, and keeps no record of it
    answer-first   answers, and writes the record after (right until it stops in between: --die-once before-record)
    unnamed        refuses with the code failed
    leak-digest    puts the first terms' digest in its refusal
    rewrites-at    writes the time of the last refusal in at, not the time of the first
and four that are right one request at a time and wrong when requests come at once, which run_race.py must catch
(each waits 0.3 s at the point where another request can come in between, so that two requests at once always meet it):
    read-then-write  reads whether the key has an order, then writes a new one over it, outside one transaction
    refusal-rows     looks for the refusal entry, then adds one if it saw none, outside one transaction: two entries
    lost-count       reads the refusal entry's count, then writes that count plus one: refusals at once are lost
    double-amounts   reads amounts as doubles, as many JSON parsers do: 9007199254740993 is 9007199254740992
and one that run_store.py --amounts text must catch:
    text-as-double   turns an amount written as text into a double before it compares: "1000000000000000001" is
                     "1000000000000000000"
The store compares amounts as they come, as text or as numbers (SPEC.md, "How amounts are sent").
--text-only reads amounts only as text: it refuses a request whose amount.value is a JSON number with
{"status": "refused", "code": "amount_not_text"}, and never compares it (run_store.py --unreadable-codes amount_not_text).
--in-progress keeps a new order "in progress" for 0.3 s before it answers, and answers any request for the key in that
time with {"status": "refused", "code": "in_progress"} (the IETF draft's 409); run_race.py --busy-codes in_progress
sends those again.
--raw-bytes takes only the same bytes for the same request (SPEC.md, "What counts as the same request"): it refuses the
same terms written otherwise, with its reuse code, and records that no term differs (run_store.py --same bytes).
--code-only refuses with the code and nothing else (SPEC.md asks for no more).
--die-once POINT stops the process once, at the first refusal in STATE_DIR: before-record or after-record.
Its reuse code is key_reused."""
import hashlib
import json
import os
import sqlite3
import sys
import time

TERMS = (("items_digest",), ("amount", "value"), ("amount", "currency"), ("payee",), ("network",))
NAMES = ("items_digest", "amount.value", "amount.currency", "payee", "network")
WRONG = ("items-only", "first-answer", "no-record", "answer-first", "unnamed", "leak-digest", "rewrites-at",
         "read-then-write", "refusal-rows", "lost-count", "double-amounts", "text-as-double")
WAIT = 0.3
MISSING = object()


def get(terms, path):
    for p in path:
        if not isinstance(terms, dict) or p not in terms:
            return MISSING
        terms = terms[p]
    return terms


def equal(a, b, doubles=False):
    """JSON values: a boolean is not a number, a number is its value, members in any order."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b) if doubles else a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(equal(a[k], b[k], doubles) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y, doubles) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def as_double(terms):
    """The terms with an amount written as text turned into a double (the wrong store text-as-double)."""
    v = get(terms, ("amount", "value"))
    if isinstance(v, str) and v.isdigit():
        terms = dict(terms, amount=dict(terms["amount"], value=float(v)))
    return terms


def differing(held, offered, items_only, doubles=False):
    out = []
    for name, path in zip(NAMES, TERMS):
        if items_only and name != "items_digest":
            continue
        a, b = get(held, path), get(offered, path)
        if (a is MISSING) != (b is MISSING) or (a is not MISSING and not equal(a, b, doubles)):
            out.append(name)
    return out


def db(state):
    c = sqlite3.connect(os.path.join(state, "store.sqlite"), isolation_level=None, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS orders (order_key TEXT PRIMARY KEY, terms TEXT, digest TEXT, answer TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS refusals (order_key TEXT, offered_digest TEXT, previous_digest TEXT, code TEXT,"
              " differs TEXT, count INTEGER, at TEXT, last_at TEXT, PRIMARY KEY (order_key, offered_digest))")
    c.execute("CREATE TABLE IF NOT EXISTS bodies (order_key TEXT PRIMARY KEY, sha256 TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS loose (order_key TEXT, offered_digest TEXT, previous_digest TEXT, code TEXT,"
              " differs TEXT, count INTEGER, at TEXT, last_at TEXT)")
    return c


def die(state, point, want):
    """Stop here once in this STATE_DIR, when --die-once names this point."""
    mark = os.path.join(state, "died")
    if point == want and not os.path.exists(mark):
        open(mark, "w", encoding="utf-8", newline="\n").close()
        os._exit(3)


def say(answer):
    sys.stdout.write(json.dumps(answer, sort_keys=True) + "\n")
    sys.stdout.flush()


def request(state, wrong, point, code_only, in_progress=False, text_only=False, raw_bytes=False):
    sent = sys.stdin.buffer.read()
    req, sent = json.loads(sent.decode("utf-8")), hashlib.sha256(sent).hexdigest()
    key, terms, digest = req["order_key"], req["terms"], req["terms_digest"]
    v = get(terms, ("amount", "value"))
    if text_only and isinstance(v, (int, float)) and not isinstance(v, bool):
        return say({"status": "refused", "code": "amount_not_text"})
    c = db(state)
    if wrong == "read-then-write":   # wrong: the read and the write are not one transaction
        row = c.execute("SELECT terms, digest, answer FROM orders WHERE order_key = ?", (key,)).fetchone()
        if row is None:
            time.sleep(WAIT)
            answer = {"status": "accepted", "order_id": "o-%d" % os.getpid()}
            c.execute("INSERT OR REPLACE INTO orders VALUES (?, ?, ?, ?)", (key, json.dumps(terms), digest, json.dumps(answer)))
            return say(answer)
    c.execute("BEGIN IMMEDIATE")
    row = c.execute("SELECT terms, digest, answer FROM orders WHERE order_key = ?", (key,)).fetchone()
    if row is None:
        n = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] + 2001
        answer = {"status": "accepted", "order_id": "o-%d" % n}
        c.execute("INSERT INTO bodies VALUES (?, ?)", (key, sent))
        if in_progress:
            c.execute("INSERT INTO orders VALUES (?, ?, ?, NULL)", (key, json.dumps(terms), digest))
            c.execute("COMMIT")
            time.sleep(WAIT)
            c.execute("UPDATE orders SET answer = ? WHERE order_key = ?", (json.dumps(answer), key))
            return say(answer)
        c.execute("INSERT INTO orders VALUES (?, ?, ?, ?)", (key, json.dumps(terms), digest, json.dumps(answer)))
        c.execute("COMMIT")
        return say(answer)
    if row[2] is None:
        c.execute("COMMIT")
        return say({"status": "refused", "code": "in_progress"})
    held, held_digest, first = json.loads(row[0]), row[1], json.loads(row[2])
    if wrong == "text-as-double":
        held, terms = as_double(held), as_double(terms)
    diff = differing(held, terms, wrong == "items-only", wrong in ("double-amounts", "text-as-double"))
    other = raw_bytes and c.execute("SELECT sha256 FROM bodies WHERE order_key = ?", (key,)).fetchone()[0] != sent
    if not (diff or other) or wrong == "first-answer":
        c.execute("COMMIT")
        return say(first)
    code = "failed" if wrong == "unnamed" else "key_reused"
    answer = {"status": "refused", "code": code, "offered_digest": digest}
    if code_only:
        del answer["offered_digest"]
    if wrong == "leak-digest":
        answer["previous_digest"] = held_digest

    def record():
        if wrong == "no-record":
            return
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if wrong in ("refusal-rows", "lost-count"):   # wrong: read, wait, then write, outside one transaction
            c.execute("COMMIT")
            table = "loose" if wrong == "refusal-rows" else "refusals"
            seen = c.execute("SELECT count FROM %s WHERE order_key = ? AND offered_digest = ?" % table, (key, digest)).fetchone()
            time.sleep(WAIT)
            if seen is None and wrong == "refusal-rows":
                c.execute("INSERT INTO loose VALUES (?, ?, ?, ?, ?, 1, ?, ?)", (key, digest, held_digest, code, json.dumps(diff), at, at))
            elif seen is None:
                c.execute("INSERT OR REPLACE INTO refusals VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                          (key, digest, held_digest, code, json.dumps(diff), at, at))
            else:
                c.execute("UPDATE %s SET count = ?, last_at = ? WHERE order_key = ? AND offered_digest = ?" % table,
                          (seen[0] + 1, at, key, digest))
            c.execute("BEGIN IMMEDIATE")
            return
        moved = ", at = excluded.at" if wrong == "rewrites-at" else ""
        c.execute("INSERT INTO refusals VALUES (?, ?, ?, ?, ?, 1, ?, ?) ON CONFLICT (order_key, offered_digest) DO UPDATE"
                  " SET count = count + 1, last_at = excluded.last_at" + moved,
                  (key, digest, held_digest, code, json.dumps(diff), at, at))
    if wrong == "answer-first":
        c.execute("COMMIT")
        say(answer)
        die(state, point, "before-record")
        c.execute("BEGIN IMMEDIATE")
        record()
        c.execute("COMMIT")
        die(state, point, "after-record")
        return None
    die(state, point, "before-record")
    record()
    c.execute("COMMIT")
    die(state, point, "after-record")
    return say(answer)


def log(state):
    c = db(state)
    out = [{"event": "accepted", "order_key": k, "order_id": json.loads(a)["order_id"]}
           for k, a in c.execute("SELECT order_key, answer FROM orders WHERE answer IS NOT NULL ORDER BY order_key")]
    out += [{"event": "refused", "order_key": k, "code": code, "offered_digest": o, "previous_digest": p,
             "differs": json.loads(d), "count": n, "at": at, "last_at": last}
            for k, o, p, code, d, n, at, last in c.execute("SELECT order_key, offered_digest, previous_digest, code, differs,"
                                                           " count, at, last_at FROM refusals ORDER BY order_key,"
                                                           " offered_digest")]
    out += [{"event": "refused", "order_key": k, "code": code, "offered_digest": o, "previous_digest": p,
             "differs": json.loads(d), "count": n, "at": at, "last_at": last}
            for k, o, p, code, d, n, at, last in c.execute("SELECT * FROM loose ORDER BY order_key, offered_digest")]
    say(out)


def main(argv):
    wrong = point = None
    flags = set()
    while argv[:1] in (["--wrong"], ["--die-once"], ["--code-only"], ["--in-progress"], ["--text-only"], ["--raw-bytes"]) \
            and len(argv) >= 2:
        if argv[0] in ("--code-only", "--in-progress", "--text-only", "--raw-bytes"):
            flags.add(argv[0])
            argv = argv[1:]
            continue
        if argv[0] == "--wrong":
            wrong = argv[1]
        else:
            point = argv[1]
        argv = argv[2:]
    if wrong not in (None,) + WRONG or point not in (None, "before-record", "after-record") or len(argv) != 2 \
            or argv[0] not in ("request", "log"):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] == "request":
        request(argv[1], wrong, point, "--code-only" in flags, "--in-progress" in flags, "--text-only" in flags,
                "--raw-bytes" in flags)
    else:
        log(argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
