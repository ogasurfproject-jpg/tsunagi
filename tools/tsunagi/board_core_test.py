#!/usr/bin/env python3
"""Offline tests: the board core (board_core.py), the fields it leaves out, and how the board and the keep job carry it."""
import copy, hashlib, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def load(name):
    spec = importlib.util.spec_from_file_location("t_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BC = load("board_core")
FAILED = []


def t(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


# The fields the core leaves out. Changing this list is changing what a re-derivation promises: it must be done here,
# in board_core.py (with a new SCHEMA) and in REDERIVE.md together, in one reviewed pull request.
FROZEN_V1 = [("board", "board_sha256"), ("board", "board_core_sha256"), ("board", "measured_at"), ("board", "ledger_vlc"),
             ("board", "octa_vlc"), ("board", "differential"), ("runs[]", "seconds")]
FROZEN = FROZEN_V1 + [("runs[]", "stdout_sha256"), ("runs[]", "report_sha256")]
t("the schema of the core is v2, and v1 is kept as it was, for the boards that name it",
  BC.SCHEMA == "hs-tsunagi-board-core-v2" and sorted(BC.SCHEMAS) == ["hs-tsunagi-board-core-v1", "hs-tsunagi-board-core-v2"]
  and [tuple(x[:2]) for x in BC.SCHEMAS["hs-tsunagi-board-core-v1"]] == FROZEN_V1)
t("the fields the core leaves out are exactly the frozen list (a change here is red until this test changes too)",
  [tuple(x[:2]) for x in BC.EXCLUDED] == FROZEN)
doc = open(os.path.join(HERE, "REDERIVE.md"), encoding="utf-8").read()
listed = re.findall(r"^\| `([a-z\[\]]+)` \| `([a-z_0-9]+)` \|", doc, re.M)
t("REDERIVE.md lists the same fields, in the same order", [tuple(x) for x in listed] == FROZEN)

board = json.load(open(os.path.join(ROOT, "ops", "tsunagi", "board.json"), encoding="utf-8"))
c0 = BC.core_sha256(board)
t("the core is a sha256", re.fullmatch(r"[0-9a-f]{64}", c0) is not None)
t("the core of the same board twice is the same", BC.core_sha256(copy.deepcopy(board)) == c0)
t("the core does not change the board it reads", json.dumps(board, sort_keys=True) == json.dumps(json.load(open(os.path.join(ROOT, "ops", "tsunagi", "board.json"), encoding="utf-8")), sort_keys=True))

b = copy.deepcopy(board)
b["measured_at"] = "2030-01-01T00:00:00Z"; b["board_sha256"] = "0" * 64; b["board_core_sha256"] = "1" * 64
b["ledger_vlc"] = {"anything": "else"}; b["octa_vlc"] = {"status": "not_run", "reason": "x"}
b["differential"] = {"status": "not run", "reason": "x"}
for r in b["runs"]:
    r["seconds"] = 999.9
t("measured_at, board_sha256, board_core_sha256, ledger_vlc, octa_vlc, differential and every run's seconds leave the core as it was",
  BC.core_sha256(b) == c0 and BC.compare(board, b) == [])
printed = [r for r in b["runs"] if "stdout_sha256" in r]
wrote = [r for r in b["runs"] if "report_sha256" in r]
printed[0]["stdout_sha256"] = "a" * 64; wrote[0]["report_sha256"] = "b" * 64
od = BC.outputs_differ(board, b)
t("the sha256 of what a run printed or wrote leaves the core as it was, and is listed apart (outputs_differ)",
  BC.core_sha256(b) == c0 and BC.compare(board, b) == []
  and sorted(c["cell"] for c in od) == sorted(["runs[%s|%s].stdout_sha256" % (printed[0]["implementation"], printed[0]["corpus"]),
                                               "runs[%s|%s].report_sha256" % (wrote[0]["implementation"], wrote[0]["corpus"])]))
t("...and the core as v1 defined it did change with them", BC.core_sha256(b, "hs-tsunagi-board-core-v1") != BC.core_sha256(board, "hs-tsunagi-board-core-v1"))
b2 = copy.deepcopy(board); b2.pop("ledger_vlc", None); b2.pop("octa_vlc", None); b2.pop("differential", None)
t("a board made without the ledger row, OCTA's row and the differential has the same core", BC.core_sha256(b2) == c0)

ran = [r for r in board["runs"] if isinstance(r.get("per_vector"), dict) and r["per_vector"]]
r0 = ran[0]
case = sorted(r0["per_vector"])[0]
b3 = copy.deepcopy(board)
x = [r for r in b3["runs"] if r["implementation"] == r0["implementation"] and r.get("corpus") == r0.get("corpus")][0]
x["per_vector"][case]["ok"] = not x["per_vector"][case].get("ok")
cells = BC.compare(board, b3)
t("one case answered otherwise changes the core and is the one cell listed",
  BC.core_sha256(b3) != c0 and len(cells) == 1 and cells[0]["cell"] == "runs[%s|%s].per_vector.%s.ok" % (r0["implementation"], r0.get("corpus"), case))
b4 = copy.deepcopy(board); b4["runs"][0]["exit"] = 77
t("any other field of a run is in the core (exit)", BC.core_sha256(b4) != c0)
b5 = copy.deepcopy(board); k = sorted(b5["implementations"])[0]; b5["implementations"][k]["commit"] = "f" * 40
t("the commit each row ran is in the core", BC.core_sha256(b5) != c0 and any(c["cell"] == "implementations.%s.commit" % k for c in BC.compare(board, b5)))
b6 = copy.deepcopy(board); b6["repository_commit"] = "e" * 40
t("the repository_commit is in the core", BC.core_sha256(b6) != c0)
keys = [(r["implementation"], r.get("corpus")) for r in board["runs"]]
i, j = 0, next(n for n in range(1, len(keys)) if keys[n] != keys[0] and keys.count(keys[n]) == 1 and keys.count(keys[0]) == 1)
b7 = copy.deepcopy(board); b7["runs"][i], b7["runs"][j] = b7["runs"][j], b7["runs"][i]
t("two runs in another order are another core (the board writes them in one order); compare matches runs by name",
  BC.core_sha256(b7) != c0 and BC.compare(board, b7) == [])
dup = [k for k in keys if keys.count(k) > 1]
if dup:
    b8 = copy.deepcopy(board)
    second = [n for n, k in enumerate(keys) if k == dup[0]][1]
    b8["runs"][second]["exit"] = 91
    c8 = BC.compare(board, b8)
    t("a second run of the same implementation and corpus is its own cell (#2), never folded into the first",
      len(c8) == 1 and c8[0]["cell"] == "runs[%s|%s#2].exit" % dup[0])

# A board from before v2 names the core v1 defined; --named finds it. A board of tonight names v2.
for schema in sorted(BC.SCHEMAS):
    bn = copy.deepcopy(board); bn["board_core_sha256"] = BC.core_sha256(bn, schema)
    t("named_schema: a board that names its %s core is found under it" % schema.rsplit("-", 1)[1], BC.named_schema(bn) == schema)
bn = copy.deepcopy(board); bn["board_core_sha256"] = "4" * 64
none = copy.deepcopy(board); none.pop("board_core_sha256", None)
t("named_schema: a core that recomputes under no schema, or no core at all, is None", BC.named_schema(bn) is None and BC.named_schema(none) is None)
if "board_core_sha256" in board:
    t("the board on main names a core that recomputes under a schema this file knows", BC.named_schema(board) in BC.SCHEMAS)

# The keep job: a board that carries board_core_sha256 must recompute it; a board from before it is still kept.
KB = load("keep_board")
spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))


def seal(bd):
    bd["board_sha256"] = hashlib.sha256(KB.RB.canonical({k: v for k, v in bd.items() if k != "board_sha256"}).encode()).hexdigest()
    return bd


import calendar, time
now = calendar.timegm(time.strptime(board["measured_at"], "%Y-%m-%dT%H:%M:%SZ")) + 3600
old = seal(copy.deepcopy(board)); old.pop("board_core_sha256", None); seal(old)
why_old = KB.check(old, spec, old["repository_commit"], None, now)
good = copy.deepcopy(board); good.pop("board_core_sha256", None); good["board_core_sha256"] = BC.core_sha256(good); seal(good)
why_good = KB.check(good, spec, good["repository_commit"], None, now)
bad = copy.deepcopy(good); bad["board_core_sha256"] = "2" * 64; seal(bad)
why_bad = KB.check(bad, spec, bad["repository_commit"], None, now)
v1b = copy.deepcopy(good); v1b["board_core_sha256"] = BC.core_sha256(v1b, "hs-tsunagi-board-core-v1"); seal(v1b)
why_v1 = KB.check(v1b, spec, v1b["repository_commit"], None, now)
t("keep: a board with no board_core_sha256 (made before it) is not refused for it",
  not any("board_core_sha256" in w for w in why_old) and not any("unexpected keys" in w for w in why_old))
t("keep: a board whose board_core_sha256 recomputes is not refused for it",
  not any("board_core_sha256" in w for w in why_good) and not any("unexpected keys" in w for w in why_good))
t("keep: a board whose board_core_sha256 does not recompute is refused", "board_core_sha256 does not recompute" in why_bad)
t("keep: a new board that names its core as v1 defined it is refused too", "board_core_sha256 does not recompute" in why_v1)
t("keep: the core field is inside board_sha256 (changing it alone breaks board_sha256)",
  seal(copy.deepcopy(good))["board_sha256"] != seal(dict(copy.deepcopy(good), board_core_sha256="3" * 64))["board_sha256"])

rb_src = open(os.path.join(HERE, "run_board.py"), encoding="utf-8").read()
i_core, i_sha = rb_src.find('board["board_core_sha256"] = BOARD_CORE.core_sha256(board)'), rb_src.find('board["board_sha256"] = hashlib.sha256(')
t("run_board.py writes board_core_sha256 after the board is fitted and before board_sha256 is taken", 0 < i_core < i_sha)

if FAILED:
    print("\nFAILED: %d" % len(FAILED))
    sys.exit(1)
print("\nALL PASS (tsunagi: the board core)")
