#!/usr/bin/env python3
"""Offline checks of fresh_cases.py, the maker of each night's fresh cases, and of how the board reads them:
python3 -I tools/tsunagi/fresh_cases_test.py

No network and no outside code: our own rows read the cases, and a program made here answers them wrong on purpose.
"""
import base64
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fresh_cases as F  # noqa: E402
import keep_board as KB  # noqa: E402

RB = KB.RB
FAILS, COUNT = [], [0]
A, B = "ab" * 32, "0123456789abcdef" * 4


def check(what, cond):
    COUNT[0] += 1
    print(("ok  " if cond else "NG  ") + what)
    if not cond:
        FAILS.append(what)


def refused_with(fn, word):
    try:
        fn()
        return False
    except (ValueError, SystemExit) as e:
        return word in str(e)


def loaded(corpus):
    """(cases, batch) as the board loads the frozen corpus."""
    parse = F.CORPORA[corpus][0]
    if parse == "batch_canonical_referee":
        return RB.load_canonical_corpus(corpus)
    if parse == "batch_approval_referee":
        return RB.load_approval_corpus(corpus)
    if parse == "batch_referee":
        cases, _ = RB.REFEREE.load_corpus(corpus, RB.NENRIN)
        return cases, RB.REFEREE.batch_text(corpus, RB.NENRIN)
    return {"batch_trace_referee": RB.TRACE, "batch_payment_referee": RB.PAYMENT, "batch_receipt_referee": RB.RECEIPT}[parse].load(corpus)


def items(batch):
    b = json.loads(batch) if isinstance(batch, str) else batch
    return b if isinstance(b, list) else b.get("vectors", b.get("cases"))


def shape(x):
    return sorted(x) if isinstance(x, dict) else type(x).__name__


def main():
    reg = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
    made = {(c, s): F.make(c, s) for c in F.CORPORA for s in (A, B)}

    # the seed decides everything
    check("the same seed gives the same cases, answers and notes, in this process", all(F.make(c, s) == m for (c, s), m in made.items()))
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "fresh_cases.py"), "--seed", A], capture_output=True, text=True,
                         env={"PYTHONHASHSEED": "7", "TZ": "Asia/Tokyo"}, cwd=tempfile.gettempdir()).stdout.split("\n")
    check("and in another process, with another hash seed, clock zone and directory: the sha256 of every corpus's cases is the same",
          [x for x in out if x] == ["%s %d cases %s" % (c, len(made[c, A][0]), F.digest(*made[c, A][:2])) for c in F.CORPORA])
    check("another seed gives other cases in every corpus", all(F.digest(*made[c, A][:2]) != F.digest(*made[c, B][:2]) for c in F.CORPORA))
    check("a fixed seed gives these exact cases: a change to a maker is a change to this line",
          hashlib.sha256("".join(F.digest(*made[c, A][:2]) for c in F.CORPORA).encode()).hexdigest() == FIXED)
    check("a seed that is not 64 lowercase hex digits is refused",
          all(refused_with(lambda s=s: F.Draw(s, "x"), "64 lowercase hex") for s in ("", "ab", A.upper(), A + "\n", A[:-1] + "g", None)))
    check("a corpus with no maker is refused", refused_with(lambda: F.make("nenrin-interop-v0", A), "no fresh cases"))
    d = F.Draw(A, "below")
    seen = [d.below(3) for _ in range(3000)]
    check("below(n) gives every number under n about as often, and nothing else", sorted(set(seen)) == [0, 1, 2] and min(map(seen.count, (0, 1, 2))) > 900)
    d, blocks = F.Draw(A, "again"), [b"\xff" * 8, (5).to_bytes(8, "big")]
    d.bytes = lambda n: blocks.pop(0)
    check("a value past the last whole multiple of n is drawn again", d.below(3) == 2 and not blocks)
    src = open(os.path.join(HERE, "fresh_cases.py"), encoding="utf-8").read()
    mods = set(re.findall(r"^\s*(?:import|from)\s+([a-z_0-9]+)", src, re.M))
    check("the file imports the standard library only, and no clock, random source or network", mods == {"argparse", "base64", "hashlib", "json", "lzma", "os", "re", "sys"})

    # what goes in the batch
    for c in F.CORPORA:
        cases, batch = loaded(c)
        (ans, b, notes) = made[c, A]
        ids = [x.get("id", x.get("name")) for x in items(b)]
        check("%s: each case is in the batch once, has one answer and one note, and its name is a number" % c,
              len(ids) == len(set(ids)) == len(ans) and set(ids) == set(ans) == set(notes) and all(re.fullmatch(r"fresh-[0-9]{3}", i) for i in ids))
        check("%s: the batch has the members of the corpus's own batch, and no note or answer" % c,
              {json.dumps(shape(x)) for x in items(b)} <= {json.dumps(shape(x)) for x in items(batch)}
              and (not isinstance(b, dict) or (set(b) == set(batch) and b["schema"] == batch["schema"] and b["corpus"] == c))
              and not any(n in (b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)) for n in set(notes.values()) if len(n) > 20))
        kinds = {json.dumps(v, sort_keys=True) if not (isinstance(v, dict) and "canonical_hex" in v) else "bytes" for v in ans.values()}
        check("%s: more than one answer is right somewhere, or every answer is its own bytes" % c,
              len(kinds) > 1 or kinds == {"bytes"} and len({v["canonical_hex"] for v in ans.values()}) == len(ans))
        words = {json.dumps(v["expect"] if "expect" in v else v, sort_keys=True) if isinstance(v, dict) and "canonical_hex" not in v else json.dumps(v) for v in ans.values()}
        if not (kinds == {"bytes"}) and "bytes" not in kinds:
            check("%s: every answer has the form of an answer the frozen corpus expects" % c,
                  {shape(json.loads(w)).__repr__() for w in words} <= {shape(json.loads(json.dumps(v["expect"] if isinstance(v, dict) and "expect" in v else v))).__repr__() for v in cases.values()} | {"'NoneType'"})
        check("%s: every note is plain words" % c, all(KB.is_plain(n, 200) and RB.plain_head(n, 200) == n for n in notes.values()))

    # the two corpora made from one recorded purchase: comparing with the public files gives no full night
    for c, name, yes in (("x402-delivered-resource-v1", None, True), ("check-payment-v1", "accept-onesource-reviewed-with-args", ("VERIFIED", "VERIFIED"))):
        doc = F.recorded(c + ".json")
        base = doc["files"] if name is None else next(x["files"] for x in doc["cases"] if x["name"] == name)
        for s in (A, B):
            ans, b, notes = made[c, s]
            same = {x["name"]: x["files"] == base for x in b}
            good = [k for k, a in ans.items() if (a is True if yes is True else tuple(a) == yes)]
            check("%s: a program that only compares bytes with the published files misses the accepted cases but one" % c,
                  sum(same[k] for k in good) == 1 and len(good) >= 5 and not any(same[k] for k in ans if k not in good))
            read = lambda fs: {n: json.loads(t) if n.endswith(".json") and n != "delivered_body.json" else t for n, t in fs.items()}  # noqa: E731
            check("%s: the bytes of a file written anew say nothing of the answer" % c,
                  all(x["files"][n] != base[n] for x in b if not same[x["name"]] for n in x["files"] if n in base and n.endswith(".json") and n != "delivered_body.json"))
            check("%s: an accepted copy holds the same values, its free words aside" % c,
                  all(read(x["files"]) == read(base) for x in b if x["name"] in good and "other words" not in notes[x["name"]]))
    d = F.Draw(A, "relaid")
    deep = {"b": [1, {"z": "\u00e9\U0001f600", "a": None}], "a": {"y": 0.5, "x": [True, "/"]}, "c": 12345678901234567890}
    t = [F.relaid(d, json.dumps(deep)) for _ in range(60)]
    check("a JSON text written anew holds the same values, in other orders and spaces", all(json.loads(x) == deep for x in t) and len(set(t)) > 30)
    check("the edge of the 300 seconds is asked on both sides", all(
        {"issued 301 seconds after now", "a signed record, issued 300 seconds after now"} <= set(made["nenrin-trace-intake-v0", s][2].values()) for s in (A, B)))

    import calendar
    d = F.Draw(A, "moments")
    at = [d.below(4102444800) * 1000 + d.below(1000) for _ in range(2000)] + [951782400000, 951868800000, 1709164800000, 4107542400000 - 1000]
    check("a moment is written as the calendar has it", all(calendar.timegm(time.strptime(F.moment(x)[:19], "%Y-%m-%dT%H:%M:%S")) * 1000
                                                            + int((F.moment(x)[19:-1] or ".000")[1:]) == x for x in at))
    edge = "nenrin-interop-v0.2-edge"
    every = [w for g in F.GROUPS for w in g.values()]
    alone = {k: F.says(F.make_bundle(F.Draw(A, "alone " + k), (k,))[1]) for g in F.GROUPS for k in g}
    named = {w: k for g in F.GROUPS for k, w in g.items()}

    def asked(s):
        """The kinds a night asks so that a reader which misses them is wrong somewhere: alone, or where the answer names them."""
        out = set()
        for i, w in made[edge, s][2].items():
            kinds = [named[x] for x in w.split("; and ") if x in named]
            told = F.says(made[edge, s][0][i]["expect"])
            out |= {k for k in kinds if len(kinds) == 1 or alone[k] and alone[k] <= told and not any(alone[k] <= alone[o] for o in kinds if o != k)}
        return out
    check("and every kind shows every night: alone in a bundle, or beside one that neither hides it nor says the same",
          all(asked(s) == set(alone) for s in (A, B)))
    together = {p: F.says(F.make_bundle(F.Draw(A, "together %s %s" % p), p)[1]) for p in F.TOGETHER}
    new = [together[p] - alone[p[0]] - alone[p[1]] for p in F.TOGETHER]
    check("and so are four pairs that give a name neither of their two faults gives alone, each pair another name",
          [len(x) for x in new] == [1] * 4 and len(set().union(*new)) == 4 and all(
              any({named.get(x) for x in w.split("; and ")} == set(p) for w in made[edge, s][2].values()) for s in (A, B) for p in F.TOGETHER))
    check("the bundles ask every kind every night, alone or beside one of another group, and some bundles have nothing wrong", all(
        {x for w in made[edge, s][2].values() for x in w.split("; and ")} == set(every) | {"a bundle with nothing wrong in it"}
        and list(made[edge, s][2].values()).count("a bundle with nothing wrong in it") == 3 for s in (A, B)) and len(every) == len(set(every)))
    check("and over eight nights the answers name every refusal and finding of the rule's steps 0 to 5",
          {x for k in range(8) for v in F.make(edge, "%02x" % k * 32)[0].values() for x in v["expect"]["refusals"] + v["expect"]["findings"]} == {
              "task_id_missing", "task_id_mismatch", "delegation_observation_invalid", "delegation_chain_broken", "execution_incomplete_pair", "execution_invalid",
              "execution_signature_invalid", "execution_unreconciled", "execution_equivocation", "preflight_without_grant", "preflight_invalid", "preflight_signature_invalid",
              "evidence_invalid", "linkage_receipt_mismatch", "no_delegation_observations", "witness_disagreement", "no_execution_records", "open_grant", "self_authorized",
              "declared_executed_divergence", "no_evidence_bound", "evidence_bound_unchecked", "no_digest_link"})

    acts = "nenrin-interop-v0.2-action-presence"
    none = [w for w, _ in F.NO_ACTION]
    check("the five things that are no action are the rule's: missing, null, false, 0 and the empty string",
          none == ["missing", "null", "0", "an empty string", "false"] and [repr(v) for _, v in F.NO_ACTION[1:]] == ["None", "0", "''", "False"])

    def named_by(bundle):
        """What the grant, the receipt and the intent of a bundle name as the action: one of the five things that are none, "{}",
        "an action", or "-" where there is no intent."""
        said = [bundle["grant"].get("action", F.ABSENT), bundle["receipt"].get("executed_action", F.ABSENT)]
        said += [bundle["intent"].get("proposed_action", F.ABSENT)] if "intent" in bundle else []
        return tuple([next((w for w, v in F.NO_ACTION if v is x or type(v) is type(x) and v == x), "{}" if x == {} else "an action") for x in said] + ["-"])[:3]
    R1, R3, OK = ("refused", ("execution_invalid",)), ("refused", ("preflight_invalid",)), ("accepted", ())
    for s in (A, B):
        ans, b, notes = made[acts, s]
        names = {x["name"]: named_by(x["bundle"]) for x in b}
        says = {k: (a["expect"]["verdict"], tuple(a["expect"]["refusals"])) for k, a in ans.items()}
        check("each of the five things that are no action stands on both sides of each of the rule's three comparisons", all(
            {(w, w, "-"), ("an action", w, w), (w, "an action", w)} <= set(names.values()) for w in none))
        check("whoever names none, the grant's comparisons with the receipt and with the intent refuse, and a receipt beside an intent is found to diverge", all(
            (set(n[:2]) & set(none) != set()) == ("execution_invalid" in says[k][1]) and ({n[0], n[2]} & set(none) != set() and n[2] != "-") == ("preflight_invalid" in says[k][1])
            and (set(n[1:]) & set(none) != set() and n[2] != "-") == ("declared_executed_divergence" in ans[k]["expect"]["findings"])
            for k, n in names.items() if set(n) & set(none)))
        check("{} on both sides is an action like any other, and {} against another action is not the same", sorted(
            (n, says[k]) for k, n in names.items() if "{}" in n) == [(("{}", "an action", "-"), R1), (("{}", "{}", "-"), OK), (("{}",) * 3, OK)])
        check("and a reader that refuses every bundle, or none, or compares only, is wrong somewhere", {R1, R3, OK} <= set(says.values()) and any(
            n[0] == n[1] in none for n in names.values()))
    check("the bundles give their records the way the frozen corpus gives them: one receipt, under `receipt`, and signatures asked", all(
        {"task_id", "grant", "receipt"} <= set(x["bundle"]) <= {"task_id", "grant", "receipt", "intent", "observations"} for s in (A, B) for x in made[acts, s][1]))
    check("every pair or three of actions the frozen corpus holds is asked every night", all(
        {named_by(x["bundle"]) for x in items(loaded(acts)[1])} <= {named_by(x["bundle"]) for x in made[acts, s][1]} for s in (A, B)))

    def around(b):
        """What a bundle holds beside its actions: how many observations at which hops, the grant's members and window, and whom it lets act."""
        return (tuple(o["hop"]["seq"] for o in b["observations"]), tuple(sorted(set(b["grant"]) - {"action"})),
                all(isinstance(b["grant"][k], str) for k in ("not_before", "not_after")), b["grant"]["caller_id"] == b["grant"]["provider_id"])
    check("and around the actions they have the one form the frozen bundles have, so a program is asked about nothing else", len(
        {around(x["bundle"]) for b in [items(loaded(acts)[1]), made[acts, A][1], made[acts, B][1]] for x in b}) == 1)
    check("1 and true are not the same action, and 1 and 1 are", F.differ({"n": 1}, {"n": True}) and F.differ({"n": 0}, {"n": False}) and not F.differ({"n": 1}, {"n": 1}))

    # names that do not survive a writer which puts the sorted members back into a JavaScript object (two runners did, until 2 January 2027)
    def put_back(x, drop, number_order):
        if isinstance(x, list):
            return [put_back(y, drop, number_order) for y in x]
        if not isinstance(x, dict):
            return x
        whole = lambda k: number_order and k.isascii() and k.isdigit() and str(int(k)) == k and int(k) < 2 ** 32 - 1  # noqa: E731
        keys = sorted((k for k in x if not (drop and k == "__proto__")), key=lambda k: (not whole(k), int(k) if whole(k) else 0, k))
        return {k: put_back(x[k], drop, number_order) for k in keys}
    wrong = {"drops __proto__": [], "puts numbers in order": [], "neither": []}
    for s in [A, B] + ["%064x" % (7 * n + 1) for n in range(30)]:
        want, batch = F.make("a2a-task-evidence-canon-v0/codepoint-ascii-integer", s)[:2]
        made_ = {x["name"]: json.loads(x["input"], parse_float=lambda t: int(Decimal(t))) for x in items(batch)}  # the rule writes 5.0 as 5
        for what, drop, number_order in (("drops __proto__", True, False), ("puts numbers in order", False, True), ("neither", False, False)):
            wrong[what].append(sum(json.dumps(put_back(made_[i], drop, number_order), separators=(",", ":")).encode().hex() != want[i]["canonical_hex"] for i in want))
    check("AER-1's rule: each night has at least six objects that a writer spoils by dropping __proto__ and six by ordering whole numbers, and none by neither "
          "(least %d and %d of 24)" % (min(wrong["drops __proto__"]), min(wrong["puts numbers in order"])),
          min(wrong["drops __proto__"]) >= 6 and min(wrong["puts numbers in order"]) >= 6 and not any(wrong["neither"]))
    check("no other corpus gets a member named __proto__ from us", all("__proto__" not in json.dumps(made[c, s], default=str) for c in F.CORPORA for s in (A, B)
          if c != "a2a-task-evidence-canon-v0/codepoint-ascii-integer"))

    # our own rows, each with its registered command, on two seeds; then programs that answer wrong
    ours = {"implementations": [i for i in reg["implementations"] if i["ours"]]}
    on = lambda c: [i["id"] for i in ours["implementations"] for r in i["runs"] if r["corpus"] == c and r["parse"] == F.CORPORA[c][0]]  # noqa: E731
    check("every corpus has a row of this project and a row of someone else, so the makers are read by both",
          all(on(c) and any(r["corpus"] == c and r["parse"] == F.CORPORA[c][0] for i in reg["implementations"] if not i["ours"] for r in i["runs"]) for c in F.CORPORA))
    NEEDS = {"hs-nenrin-go": "go", "hs-nenrin-reference": "node", "hs-ledger-trace-pin": "node"}
    have = lambda p: subprocess.run(["sh", "-c", "command -v " + p], capture_output=True).returncode == 0  # noqa: E731
    left = [i for i, p in NEEDS.items() if not have(p)]
    here = {"implementations": [i for i in ours["implementations"] if i["id"] not in left]}
    heads = {i["id"]: {} for i in here["implementations"]}
    rows = [{"implementation": i["id"], "corpus": r["corpus"], "status": "ran"} for i in here["implementations"] for r in i["runs"]]
    for s in (A, B):
        RB.FRESH_SEED = s
        f = RB.fresh_cases(here, heads, dict.fromkeys(heads), {}, rows)
        check("seed %s..: each of this project's readers gives every answer the cases were made from (%d corpora, %d rows, %d answers%s)" % (
            s[:6], len(f["corpora"]), sum(len(c["rows"]) for c in f["corpora"]), sum(r["of"] for c in f["corpora"] for r in c["rows"]),
            "; not here: " + ", ".join(left) if left else ""),
              [c["corpus"] for c in f["corpora"]] == list(F.CORPORA) and all(r["right"] == r["of"] and not r["wrong"] for c in f["corpora"] for r in c["rows"])
              and not any(c["skipped"] for c in f["corpora"]) and all(c["all_right"] == c["cases"] for c in f["corpora"]))
    RB.FRESH_SEED = None
    check("a run without a seed makes none", RB.fresh_cases(here, heads, dict.fromkeys(heads), {}, rows) is None)

    with tempfile.TemporaryDirectory() as td:
        open(os.path.join(td, "frozen.py"), "w").write(FROZEN)
        frozen = {c: loaded(c) for c in F.CORPORA}
        table = {}
        for c, (cases, batch) in frozen.items():
            for x in items(batch):
                i = x.get("id", x.get("name"))
                table[c + "|" + i] = answer_of(c, cases[i])
        json.dump(table, open(os.path.join(td, "table.json"), "w"))
        spec = {"implementations": [{"id": "knows-the-frozen-answers", "ours": False, "author": "x", "runs": [
            {"corpus": c, "parse": F.CORPORA[c][0], "total": len(frozen[c][0]), "cwd": td,
             "cmd": [sys.executable, "frozen.py", "table.json", c, "@in", "@out"]} for c in F.CORPORA]}]}
        RB.FRESH_SEED = A
        h = {"knows-the-frozen-answers": {}}
        r2 = [{"implementation": "knows-the-frozen-answers", "corpus": c, "status": "ran"} for c in F.CORPORA]
        f = RB.fresh_cases(spec, h, {"knows-the-frozen-answers": None}, {}, r2)
        ran = RB.run_board(dict(spec, pairs=[]), td)[0]
        check("a program that only knows the published answers passes every frozen corpus", all(r["passed"] for r in ran) and len(ran) == len(F.CORPORA))
        check("and no fresh one: its wrong answers are listed for each, at most %d a row, the rest counted" % RB.FRESH_WRONG_KEPT,
              all(c["rows"][0]["right"] < c["cases"] and len(c["rows"][0]["wrong"]) == min(RB.FRESH_WRONG_KEPT, c["cases"] - c["rows"][0]["right"]) for c in f["corpora"]))

        # the keep job makes the cases again
        why = []
        KB._fresh(f, spec, why)
        check("the keep job accepts the record the board made", why == [])

        def refused(name, change, word="fresh cases"):
            g = copy.deepcopy(f)
            change(g)
            w = []
            KB._fresh(g, spec, w)
            check("the keep job refuses " + name, bool(w) and all(word in x for x in w))
        refused("another seed than the cases were made from", lambda g: g.update(seed=B))
        refused("a seed that is not hex", lambda g: g.update(seed=A[:-2] + "|x"))
        refused("a sha256 that is not the cases'", lambda g: g["corpora"][0].update(cases_sha256="0" * 64))
        refused("another number of cases", lambda g: g["corpora"][0].update(cases=5))
        refused("a corpus left out", lambda g: g["corpora"].pop())
        refused("a row nobody registered", lambda g: g["corpora"][0]["rows"][0].update(implementation="someone-else"))
        refused("a row left out", lambda g: g["corpora"][0]["rows"].pop())
        refused("a row both read and skipped", lambda g: g["corpora"][0]["skipped"].update({"knows-the-frozen-answers": "x"}))
        refused("a skipped row with a link in its reason", lambda g: (g["corpora"][0]["rows"].pop(), g["corpora"][0].update(
            all_right=None, skipped={"knows-the-frozen-answers": "see https://example.org"})))
        refused("more right answers than it lists wrong ones for", lambda g: g["corpora"][0]["rows"][0].update(right=g["corpora"][0]["cases"]))
        refused("a wrong answer hidden", lambda g: g["corpora"][0]["rows"][0]["wrong"].pop())
        refused("the same wrong answer listed twice", lambda g: g["corpora"][0]["rows"][0]["wrong"].__setitem__(1, g["corpora"][0]["rows"][0]["wrong"][0]))
        refused("a wrong answer whose case does not exist", lambda g: g["corpora"][0]["rows"][0]["wrong"][0].update(case="fresh-999"))
        refused("another answer than the case was made from", lambda g: g["corpora"][0]["rows"][0]["wrong"][0].update(want="anything at all"))
        refused("a note that is not what the case is", lambda g: g["corpora"][0]["rows"][0]["wrong"][0].update(what="an easy one"))
        refused("an answer with a table bar in it", lambda g: g["corpora"][0]["rows"][0]["wrong"][0].update(got="a | b"))
        refused("more cases right for everybody than for one", lambda g: g["corpora"][0].update(all_right=g["corpora"][0]["cases"]))
        refused("a row said to be this project's that is not", lambda g: g["corpora"][0]["rows"][0].update(ours=True))
        refused("an unknown member", lambda g: g["corpora"][0].update(extra=1))

        md = "\n".join(RB.fresh_md(f))
        check("BOARD.md names the seed, every corpus and every listed wrong answer, and counts the rest",
              A in md and all("| %s | %d |" % (c, len(made[c, A][0])) in md for c in F.CORPORA)
              and md.count("| knows-the-frozen-answers | fresh-") == sum(len(c["rows"][0]["wrong"]) for c in f["corpora"]) and "more wrong answers are counted" in md)
        check("no line of the page breaks its table: every row has its table's number of bars",
              all(x.count("|") in (4, 7) for x in md.split("\n") if x.startswith("|")))

        # a program that stops, prints no JSON, or answers cases nobody asked
        for name, body, want in (("one that stops", "import sys; sys.exit(3)", "exit 3"), ("one that writes no JSON", "import sys; open(sys.argv[-1],'w').write('{')", "no readable")):
            open(os.path.join(td, "bad.py"), "w").write(body)
            one = {"implementations": [dict(spec["implementations"][0], runs=[dict(spec["implementations"][0]["runs"][0], cmd=[sys.executable, "bad.py", "@in", "@out"])])]}
            g = RB.fresh_cases(one, h, {"knows-the-frozen-answers": None}, {}, r2)
            check("a program that fails is skipped with the reason: " + name, not g["corpora"][0]["rows"] and want in g["corpora"][0]["skipped"]["knows-the-frozen-answers"])
        # two programs beside each other: one right everywhere but on every third case, one right on every third case only
        json.dump(json.loads(json.dumps({c: {k: answer_of(c, v) for k, v in made[c, A][0].items()} for c in F.CORPORA})), open(os.path.join(td, "right.json"), "w"))
        open(os.path.join(td, "third.py"), "w").write(THIRD)
        c0 = "trace-anchor-inclusion-v1"
        row = lambda i, n, rc: {"id": i, "ours": False, "author": "x", "runs": [dict(corpus=c0, parse=F.CORPORA[c0][0], total=1, cwd=td,  # noqa: E731
                                                                                 cmd=[sys.executable, "third.py", c0, n, rc, "@in", "@out"])]}
        two = {"implementations": [row("a", "0", "0"), row("b", "1", "0"), row("c", "all", "1")]}
        g = RB.fresh_cases(two, {"a": {}, "b": {}, "c": {}}, dict.fromkeys("abc"), {}, [{"implementation": i, "corpus": c0, "status": "ran"} for i in "abc"])["corpora"][0]
        n = g["cases"]
        check("all_right counts the cases every row answered right, not the cases one of them did",
              [r["right"] for r in g["rows"]] == [n - len(range(0, n, 3)), n - len(range(1, n, 3))] and g["all_right"] == n - len(range(0, n, 3)) - len(range(1, n, 3)))
        check("a program that answers everything right and ends with an error is not read", "c" in g["skipped"] and "exit 1" in g["skipped"]["c"])
        w = []
        KB._fresh({"schema": F.SCHEMA, "seed": A, "corpora": [g]}, two, w)
        check("the keep job accepts two rows that are wrong on different cases, and one that was not read", w == [])
        g = RB.fresh_cases(spec, h, {"knows-the-frozen-answers": None}, {}, [])
        check("a row whose run on the corpus itself did not run is skipped", all(not c["rows"] and "did not run" in c["skipped"]["knows-the-frozen-answers"] for c in g["corpora"]))
        g = RB.fresh_cases(spec, {"knows-the-frozen-answers": {"clone_error": "x"}}, {"knows-the-frozen-answers": None}, {}, r2)
        check("a row that could not be cloned is skipped", all(c["skipped"] == {"knows-the-frozen-answers": "not cloned"} for c in g["corpora"]))

        # everything right, and two answers to cases nobody asked
        g = RB.fresh_cases({"implementations": [row("more", "more", "0")]}, {"more": {}}, {"more": None}, {}, [{"implementation": "more", "corpus": c0, "status": "ran"}])["corpora"][0]
        check("answers to cases nobody asked are counted beside the right ones", g["rows"][0]["extra"] == 2 and g["rows"][0]["right"] == n and "extra" not in f["corpora"][0]["rows"][0])
        w = []
        KB._fresh({"schema": F.SCHEMA, "seed": A, "corpora": [g]}, {"implementations": [row("more", "more", "0")]}, w)
        check("and the keep job accepts that count", w == [])
        # the differential's own record stays what it is when fresh cases are written beside it
        was, RB.differential = RB.differential, lambda *a: {"status": "ran", "fresh_bundles": 7}
        try:
            d = RB.run_board(dict(spec, pairs=[]), td)[3]
        finally:
            RB.differential = was
        check("the nightly differential's own record is kept beside the fresh cases", d["status"] == "ran" and d["fresh_bundles"] == 7 and d["fresh"]["seed"] == A)
        d = RB.run_board(dict(spec, pairs=[]), td)[3]
        check("and a run with no differential says so beside them", d["status"] == "not_run" and d["fresh"]["seed"] == A)

        # a program that hangs on the new cases: its job's time is kept for what it ran before
        open(os.path.join(td, "hang.py"), "w").write("import time; time.sleep(60)")
        slow = {"implementations": [{"id": "hangs", "ours": False, "author": "x", "runs": [
            {"corpus": c, "parse": F.CORPORA[c][0], "total": 1, "cwd": td, "cmd": [sys.executable, "hang.py", "@in", "@out"]} for c in F.CORPORA]}]}
        r3 = [{"implementation": "hangs", "corpus": c, "status": "ran"} for c in F.CORPORA]
        times, RB.FRESH_CALL, RB.FRESH_BUDGET, t0 = (RB.FRESH_CALL, RB.FRESH_BUDGET, RB.BEGAN), 5, 9, time.monotonic()
        try:
            g = RB.fresh_cases(slow, {"hangs": {}}, {"hangs": None}, {}, r3)
            took = time.monotonic() - t0
            RB.FRESH_CALL, RB.FRESH_BUDGET, RB.BEGAN = times[0], times[1], time.monotonic() - RB.FRESH_LATEST
            late = RB.fresh_cases(slow, {"hangs": {}}, {"hangs": None}, {}, r3)
        finally:
            RB.FRESH_CALL, RB.FRESH_BUDGET, RB.BEGAN = times
        why = [c["skipped"]["hangs"] for c in g["corpora"]]
        check("a program that hangs is ended, and the cases after it are not started", "timeout after 5s" in why[0] and why[1:] == [RB.NO_TIME] * (len(why) - 1) and took < 20)
        check("nothing is started late in the job", all(c["skipped"]["hangs"] == RB.NO_TIME for c in late["corpora"]))
        check("the row's 60 minutes hold its own runs and all of the fresh cases' time", RB.FRESH_LATEST + RB.FRESH_CALL <= 46 * 60 and RB.FRESH_BUDGET <= 600)

        # recorded in its own job, which is handed the cases and not the seed; scored in another
        open(os.path.join(td, "spec.json"), "w").write(json.dumps(dict(spec, pairs=[])))
        common = ["--implementations", os.path.join(td, "spec.json"), "--no-ledger-vlc", "--no-octa-vlc", "--fresh-seed", A]
        tool = [sys.executable, os.path.join(HERE, "run_board.py")]
        batches = {c: made[c, A][1] for c in F.CORPORA}
        handed = F.batch_bytes(batches)
        back = F.read_batches(handed)
        check("the cases handed to the jobs are the batches, and nothing else", back == json.loads(json.dumps(batches)) and list(back) == list(F.CORPORA)
              and A not in json.dumps(back) and all(F.batch_sha256(back[c]) == F.batch_sha256(made[c, A][1]) for c in F.CORPORA))
        for name, raw in (("cut short", handed[:-9]), ("with bytes after it", handed + b"x"), ("not xz", b"{}"), ("for a corpus nobody makes", F.batch_bytes({"x": []})),
                          ("a list", F.batch_bytes([1])), ("a number as a batch", F.batch_bytes({c0: 7}))):
            check("a file of cases that is refused: " + name, refused_with(lambda raw=raw: F.read_batches(raw), ""))
        handed_file = os.path.join(td, "handed.xz")
        open(handed_file, "wb").write(handed)
        os.makedirs(os.path.join(td, "tapes"))
        tape = os.path.join(td, "tapes", "knows-the-frozen-answers.json")
        rec = ["--record", tape, "--only", "knows-the-frozen-answers", "--out", os.path.join(td, "o1"), "--fresh-batches", handed_file]
        p = subprocess.run(tool + rec + common[:-2], check=True, capture_output=True, text=True)
        o1 = json.load(open(os.path.join(td, "o1", "board.json")))
        check("the job that ran the program says nothing about its answers to fresh cases: it does not know them",
              "fresh" not in (o1["differential"] or {}) and "fresh cases:" not in p.stdout and A not in p.stdout + p.stderr)
        for name, more in (("with a seed too", common[-2:]), ("without --record", None)):
            r = subprocess.run(tool + (rec + common[:-2] + more if more else rec[4:] + common[:-2]), capture_output=True, text=True)
            check("the cases alone are refused " + name, r.returncode == 2 and "--fresh-batches goes with --record" in r.stderr)
        os.rename(os.path.join(td, "frozen.py"), os.path.join(td, "gone.py"))   # nothing can run when it is scored
        t = json.load(open(tape))
        check("the record holds one call for each corpus and the sha256 of each batch, and no seed",
              t["fresh_batches"] == {c: F.batch_sha256(made[c, A][1]) for c in F.CORPORA} and sum(k.startswith("fresh|") for k in t["steps"]) == len(F.CORPORA)
              and A not in open(tape).read())

        def replay(name, change=None, seed=A):
            p = os.path.join(td, name)
            os.makedirs(p)
            x = copy.deepcopy(t)
            if change:
                change(x)
            json.dump(x, open(os.path.join(p, "knows-the-frozen-answers.json"), "w"))
            subprocess.run(tool + ["--replay", p, "--out", os.path.join(td, name + "-o")] + common[:-1] + [seed], check=True, capture_output=True)
            return json.load(open(os.path.join(td, name + "-o", "board.json")))["differential"]["fresh"]
        check("scored from the record, where nothing runs, the fresh cases are what they were in place", replay("same") == json.loads(json.dumps(f)))
        g = replay("other", lambda x: x["fresh_batches"].update({c0: F.batch_sha256(made[c0, B][1])}))
        check("a record of other cases is not read, for that corpus", all(("other fresh cases" in c["skipped"].get("knows-the-frozen-answers", "")) == (c["corpus"] == c0)
                                                                         and bool(c["rows"]) == (c["corpus"] != c0) for c in g["corpora"]))
        g = replay("otherseed", seed=B)
        check("nor is any of it when the cases are made from another seed", all("other fresh cases" in c["skipped"]["knows-the-frozen-answers"] for c in g["corpora"]))
        g = replay("notime", lambda x: x.update(fresh_no_time=[c0], steps={k: v for k, v in x["steps"].items() if not (k.startswith("fresh|") and k.endswith("|" + c0))}))
        check("a record that says no time was left for a corpus is skipped there, with that reason",
              all((c["skipped"].get("knows-the-frozen-answers") == RB.NO_TIME) == (c["corpus"] == c0) for c in g["corpora"]))
        for name, change in (("none", lambda x: x.pop("fresh_batches")), ("list", lambda x: x.update(fresh_batches=[1]))):
            g = replay(name, change)
            check("a record that names no cases is skipped: " + name, all("handed no fresh cases" in c["skipped"]["knows-the-frozen-answers"] for c in g["corpora"]))
        g = replay("cut", lambda x: [x["steps"].pop(k) for k in list(x["steps"]) if k.startswith("fresh|")])
        check("a record without the call is skipped", all(not c["rows"] and c["skipped"] for c in g["corpora"]))
        b = json.load(open(os.path.join(td, "same-o", "board.json")))
        bare = copy.deepcopy(b)
        bare["differential"] = None
        check("the fresh cases are outside the board core: a re-derivation that makes none gives the same core", RB.BOARD_CORE.core_sha256(b) == RB.BOARD_CORE.core_sha256(bare))
        p = os.path.join(td, "b.json")
        json.dump(b, open(p, "w"))
        for c in ("check-payment-v1", "nenrin-trace-intake-v0"):
            paths = [os.path.join(td, n) for n in ("in.json", "answers.json", "notes.json")]
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "fresh_cases.py"), "--board", p, "--corpus", c, "--batch", paths[0], "--answers", paths[1],
                            "--notes", paths[2]], check=True, capture_output=True)
            got = [json.load(open(x, encoding="utf-8")) for x in paths]
            check("anyone makes a night's cases again from its board.json: " + c,
                  got[0] == json.loads(made[c, A][1] if isinstance(made[c, A][1], str) else json.dumps(made[c, A][1]))
                  and got[1] == json.loads(json.dumps(made[c, A][0])) and got[2] == made[c, A][2])
        r = subprocess.run(tool + ["--out", td, "--fresh-seed", "zz"], capture_output=True, text=True)
        check("the board tool refuses a seed that is not one", r.returncode == 2 and "64 lowercase hex digits" in r.stderr)
    RB.FRESH_SEED = None

    def jobs_of(name):
        wf = open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8").read()
        wf = "\n".join(x.split(" # ")[0] for x in wf.split("\n") if not x.lstrip().startswith("#"))
        job = dict(re.findall(r"^  ([a-z]+):\n((?:(?!  [a-z]).*\n)+)", wf[wf.index("\njobs:\n") + 7:] + "\n", re.M))
        return job, {n: set(re.findall(r"[a-z]+", re.search(r"^    needs: (.+)$", b, re.M)[1])) if re.search(r"^    needs: ", b, re.M) else set() for n, b in job.items()}

    def attempts(body):      # what the seed is when the cases were drawn in attempt x and attempt y is scored
        gate = re.search(r'(          if \[ "\$FRESH_ATTEMPT".*?\n          fi\n)', body, re.S)[1]
        return [subprocess.run(["bash", "-ec", gate + 'echo "seed=[$FRESH_SEED]"'], env=dict(os.environ, FRESH_SEED=s, FRESH_ATTEMPT=x, GITHUB_RUN_ATTEMPT=y, GITHUB_STEP_SUMMARY=os.devnull),
                               capture_output=True, text=True).stdout for s, x, y in ((A, "1", "1"), (A, "1", "2"), (A, "", "2"), (A, "2", "2"), ("", "1", "2"))]
    # who holds the seed, in the nightly workflow: the job that draws it and the job that scores
    job, needs = jobs_of("tsunagi-board.yml")
    check("the jobs of the workflow are read", {"decide", "fresh", "plan", "impl", "ledger", "octa", "score", "seal", "keep"} <= set(job))
    check("only the job that draws the seed and the job that scores name it", {n for n, b in job.items() if re.search(r"fresh_seed|outputs\.seed|FRESH_SEED|fresh-seed", b)} == {"fresh", "score"})
    check("the plan hands on the cases and nothing else of that job", set(re.findall(r"needs\.fresh\.[a-z_.0-9]+", job["plan"])) == {"needs.fresh.outputs.cases_%s" % x for x in ("1", "2", "3", "4", "5", "sha256")})
    check("no job that runs someone else's program needs the job that draws it", "fresh" in needs["plan"] and needs["impl"] == {"plan"} and {n for n in job if "fresh" in needs[n]} == {"plan", "score"})
    check("the seed is first written in a log when every such job has ended", "impl" in needs["score"])
    check("cases that do not arrive whole cost a row its fresh cases, not its record", '--parts 5 \\\n            || echo "no fresh cases in this job"' in job["impl"])
    # the steps that run here are bash scripts for the Linux runner; there is no bash of its own on Windows (bash.exe is WSL's)
    not_run = 0
    if os.name == "nt":   # said, counted, and never counted as passed (exit 77)
        not_run += 1
        print("NOT RUN (Windows) fresh cases count only in the attempt that drew them: a bash script for the Linux runner", flush=True)
    else:
        said = attempts(job["score"])
        check("fresh cases count only in the attempt that drew them", ["seed=[%s]" % A in x for x in said] == [True, False, False, True, False] and "seed=[]" in said[1] and "attempt: ${{ github.run_attempt }}" in job["fresh"])
    check("a night without fresh cases still has its board", "!cancelled() && needs.decide.outputs.run == 'true'" in job["plan"] and "!cancelled() && needs.plan.result == 'success'" in job["impl"])

    # the same in the workflow that makes a night's board again and draws cases of its own
    job, needs = jobs_of("tsunagi-rederive.yml")
    check("re-derivation: the jobs are read", set(job) == {"resolve", "own", "cases", "impl", "score", "rederived"})
    check("re-derivation: only the job that draws the seed and the job that scores name it",
          {n for n, b in job.items() if re.search(r"fresh_seed|outputs\.seed|FRESH_SEED|fresh-seed|needs\.own\.outputs *}}|toJSON", b)} == {"own", "score"})
    check("re-derivation: the cases are handed on without it, and no row's job needs the job that draws it",
          set(re.findall(r"needs\.own\.[a-z_.0-9]+", job["cases"])) == {"needs.own.outputs.cases_%s" % x for x in ("1", "2", "3", "4", "5", "sha256")}
          and {n for n in job if "own" in needs[n]} == {"cases", "score"} and needs["impl"] == {"resolve", "cases"} and "impl" in needs["score"])
    check("re-derivation: without its own cases the board is still made again", all("!cancelled() && needs.resolve.result == 'success'" in job[n] for n in ("cases", "impl", "score"))
          and 'if [ -n "$FRESH_CASES_SHA256" ]; then' in job["impl"] and '|| echo "no cases of its own in this job"' in job["impl"])
    if os.name == "nt":
        not_run += 1
        print("NOT RUN (Windows) the re-derivation's steps that draw and carry its own cases: bash scripts for the Linux runner", flush=True)
    else:
        said = attempts(job["score"])
        check("re-derivation: a run's own cases count only in the attempt that drew them", ["seed=[%s]" % A in x for x in said] == [True, False, False, True, False]
              and "no cases of its own" in said[1] and "no cases" not in said[4] and "attempt: ${{ github.run_attempt }}" in job["own"])
        # the three steps that carry them, run here as the workflow writes them, for a night with fresh cases and for one from before
        step = lambda b, name: "\n".join(x[10:] for x in re.search(r"      - name: %s.*?\n(?:        (?!run:).*\n)*        run: \|\n((?:          .*\n)+)" % re.escape(name), b)[1].split("\n"))  # noqa: E731
        with tempfile.TemporaryDirectory() as td:
            out, env = os.path.join(td, "out"), dict(os.environ, RUNNER_TEMP=td, GITHUB_OUTPUT=os.path.join(td, "out"), GITHUB_STEP_SUMMARY=os.devnull)
            env.pop("RUNNER_DEBUG", None)
            open(out, "w").close()
            # step debug logging writes a step's outputs into the log: no seed is drawn then, here and on the nightly board
            for what, body in (("the board", step(jobs_of("tsunagi-board.yml")[0]["fresh"], "The night's seed")), ("re-derivation", step(job["own"], "This run's own seed"))):
                r = subprocess.run(["bash", "-e", "-c", body], cwd=ROOT, env=dict(env, RUNNER_DEBUG="1"), capture_output=True, text=True)
                check("%s: with step debug logging no seed is drawn, and the run says so" % what, r.returncode == 0 and "debug logging is on" in r.stdout
                      and open(out).read() == "" and not os.path.exists(os.path.join(td, "fresh-cases.xz")))
                r = subprocess.run(["bash", "-e", "-c", body], cwd=ROOT, env=env, capture_output=True, text=True)
                check("%s: and without it one is" % what, r.returncode == 0 and re.search("(?m)^fresh_seed=[0-9a-f]{64}$", open(out).read()) is not None)
                os.remove(os.path.join(td, "fresh-cases.xz"))
                open(out, "w").close()
            r = subprocess.run(["bash", "-e", "-c", step(job["own"], "This run's own seed")], cwd=ROOT, env=env, capture_output=True, text=True)
            got = dict(x.split("=", 1) for x in open(out).read().split("\n") if x)
            check("re-derivation: the seed is drawn and not printed", r.returncode == 0 and F.SEED.fullmatch(got.get("fresh_seed", "")) is not None and got["fresh_seed"] not in r.stdout + r.stderr)
            give = {"FRESH_" + k[6:].upper(): v for k, v in got.items() if k.startswith("fresh_cases_")}
            r = subprocess.run(["bash", "-e", "-c", step(job["impl"], "This run's own cases")], cwd=ROOT, env=dict(env, **give), capture_output=True, text=True)
            p = os.path.join(td, "plan", "fresh-cases.xz")
            check("re-derivation: a row's job gets the cases of that seed", r.returncode == 0 and os.path.isfile(p)
                  and {c: F.batch_sha256(b) for c, b in F.read_batches(open(p, "rb").read()).items()} == {c: F.batch_sha256(F.make(c, got["fresh_seed"])[1]) for c in F.CORPORA})
            os.remove(p)
            r = [subprocess.run(["bash", "-e", "-c", step(job["impl"], "This run's own cases")], cwd=ROOT, env=dict(env, **e), capture_output=True, text=True).returncode for e in
                 (dict.fromkeys(give, ""), dict(give, FRESH_CASES_2=""))]
            check("re-derivation: with no cases, or cases that did not arrive whole, the job goes on without them", r == [0, 0] and not os.path.isfile(p))
            # a result that needs more than one environment variable goes from the job that scores to the job that attests it, whole
            big = os.path.join(td, "big.json")
            open(big, "wb").write("".join(hashlib.sha256(b"%d" % n).hexdigest() for n in range(5000)).encode())
            line = re.search(r"(?m)^          (python3 -I tools/)tools/(tsunagi/plan_board\.py --pack result )\S+( --parts 4) >> \"\$GITHUB_OUTPUT\"$", job["score"])
            r = subprocess.run(["bash", "-e", "-c", line[1] + line[2] + '"$BIG"' + line[3]], cwd=ROOT, env=dict(env, BIG=big), capture_output=True, text=True)
            got = dict(x.split("=", 1) for x in r.stdout.split("\n") if x)
            check("re-derivation: a large result leaves the scoring job in parts that one environment variable can hold",
                  sorted(got) == ["result_1", "result_2", "result_3", "result_4", "result_sha256"] and all(len(v) < 131000 for v in got.values()) and got["result_3"] != ""
                  and all("%s: ${{ steps.v.outputs.%s }}" % (k, k) in job["score"] and ("%s: ${{ needs.score.outputs.%s }}" % (k.upper(), k)) in job["rederived"] for k in got))
            r = subprocess.run(["bash", "-e", "-c", step(job["rederived"], "The result, as the score job reported it")], cwd=td,
                               env=dict(env, **{k.upper(): v for k, v in got.items()}), capture_output=True, text=True)
            check("re-derivation: and the attesting job has the same bytes", r.returncode == 0 and open(os.path.join(td, "result", "tsunagi-rederivation.json"), "rb").read() == open(big, "rb").read())
            os.makedirs(os.path.join(td, "old", "tools", "tsunagi"))
            open(os.path.join(td, "old", "tools", "tsunagi", "plan_board.py"), "w").write("import sys; sys.exit(1)\n")
            open(out, "w").close()
            r = subprocess.run(["bash", "-e", "-c", step(job["own"], "This run's own seed")], cwd=os.path.join(td, "old"), env=env, capture_output=True, text=True)
            check("re-derivation: a night from before the board had fresh cases draws none, and is not red", r.returncode == 0 and "did not have fresh cases yet" in r.stdout and open(out).read() == "")

    print("%d checks, %d failed%s" % (COUNT[0], len(FAILS), ", %d not run on Windows" % not_run if not_run else ""))
    return 1 if FAILS else 77 if not_run else 0


def answer_of(corpus, want):
    """The answer file's entry for a frozen expectation."""
    p = F.CORPORA[corpus][0]
    if p == "batch_trace_referee":
        return {"value": want}
    if p == "batch_referee":
        return want["expect"]
    if p == "batch_payment_referee":
        return {"settled": want[0], "reviewed": want[1]}
    if p == "batch_receipt_referee":
        return {"accepted": want}
    return want


# A program written to the published answers: it knows each frozen case by its name. Of a fresh case it knows nothing, and
# gives the answer it has given most often on that corpus.
FROZEN = """import json, sys
table, corpus = json.load(open(sys.argv[1])), sys.argv[2]
mine = {k.split("|", 1)[1]: v for k, v in table.items() if k.startswith(corpus + "|")}
b = json.load(open(sys.argv[3], encoding="utf-8"))
b = b if isinstance(b, list) else b.get("vectors", b.get("cases"))
all_ = [json.dumps(v, sort_keys=True) for v in mine.values()]
usual = json.loads(max(all_, key=all_.count))
json.dump({(c.get("id") or c.get("name")): mine.get(c.get("id") or c.get("name"), usual) for c in b}, open(sys.argv[4], "w"))
"""
# The right answers of the fresh cases, wrong on every third case from the n-th ("all": on none; "more": on none, with
# two answers nobody asked for); ends with the given exit code.
THIRD = """import json, sys
corpus, n, rc, src, dst = sys.argv[1:]
right = json.load(open("right.json"))[corpus]
for i, k in enumerate(sorted(right)):
    if n in "012" and i % 3 == int(n):
        right[k] = {"value": "pass" if right[k]["value"] == "fail" else "fail"}
if n == "more":
    right.update({"fresh-900": {"value": "pass"}, "nobody-asked": {"value": "fail"}})
json.dump(right, open(dst, "w"))
sys.exit(int(rc))
"""
FIXED = "220f729b98a3ce5b7e8ec1623c224d6a7468fda1a974e99037694954d74f2605"

if __name__ == "__main__":
    sys.exit(main())
