"""What an answer to a repeated order means, and what the agent does next (SPEC.md beside this file). Python 3.9+, nothing
to install.

    python3 reader.py WHERE ANSWER.json [--known remembered,still_valid]
                                                 one answer; ANSWER.json holds {"status", "headers", "body"}, or null.
                                                 --known names what the agent knows to hold ("needs" in rules.json)
    python3 reader.py --where                    the places the rules know
    python3 reader.py --batch IN.json OUT.json   IN is [{"name", "case": {"where", "answer"}}], a case may hold "known"; OUT is {name: answer}
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "rules.json"), encoding="utf-8") as _f:
    RULES = json.load(_f)


def same(a, b):
    """JSON equality for text, true and false. A number is neither, so 1 is not true."""
    return type(a) is type(b) and a == b


def code_of(where, body):
    """The error code: in the body over HTTP, in error.data of the JSON-RPC answer over MCP."""
    if where.endswith("/mcp"):
        error = body.get("error")
        body = error.get("data") if isinstance(error, dict) else None
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, str) else None


def state_of(where, body):
    """The status of the checkout: in the body over HTTP; over MCP in structuredContent, or in the result where there is none."""
    if where.endswith("/mcp"):
        body = body.get("result")
        if isinstance(body, dict) and "structuredContent" in body:
            body = body["structuredContent"]
    state = body.get("status") if isinstance(body, dict) else None
    return state if isinstance(state, str) else None


def fits(when, where, answer):
    if "no_answer" in when:
        return answer is None
    if not isinstance(answer, dict):
        return False
    status, headers = answer.get("status"), answer.get("headers")
    if isinstance(status, float) and status.is_integer():
        status = int(status)   # JSON does not tell 409 from 409.0
    body = answer["body"] if isinstance(answer.get("body"), dict) else {}
    if "status" in when:
        if isinstance(status, bool) or not isinstance(status, int):
            return False
        if not any(status // 100 == int(s[0]) if isinstance(s, str) else status == s for s in when["status"]):
            return False
    if "header" in when:
        name, value = when["header"]
        got = [v for k, v in headers.items() if k.lower() == name] if isinstance(headers, dict) else []
        if len(got) != 1 or not isinstance(got[0], str) or got[0].strip(" \t").lower() != value:
            return False
    if "without" in when and isinstance(headers, dict) and any(k.lower() == when["without"] for k in headers):
        return False
    if "code" in when and code_of(where, body) not in when["code"]:
        return False
    if "state" in when and state_of(where, body) not in when["state"]:
        return False
    if "problem" in when:
        kind = body.get("type")
        if not isinstance(kind, str) or kind.rsplit("/", 1)[-1] not in when["problem"]:
            return False
    if "has" in when and not all(isinstance(body.get(k), dict) for k in when["has"]):
        return False
    if "filled" in when and not all(isinstance(body.get(k), str) and body[k] for k in when["filled"]):
        return False
    if "body" in when and not all(same(body.get(k), v) for k, v in when["body"].items()):
        return False
    if "body_any" in when and sum(all(same(body.get(k), v) for k, v in one.items()) for one in when["body_any"]) == 0:
        return False
    return True


def read(where, answer, rules=RULES, known=None):
    """{"means", "next", "may_send", "rule", "missing"}: the first rule that fits. rule is None when none does. missing names what
    the agent would have to know before the rule's other step (its "if_known") may be taken."""
    known = known if isinstance(known, (list, tuple)) else ()
    if not isinstance(where, str) or where not in rules["where"]:
        raise ValueError("no such place: %r" % (where,))
    for r in rules["rules"]:
        if where in r["where"] and fits(r["when"], where, answer):
            more = r.get("if_known")
            missing = [n for n in more["needs"] if n not in known] if more else []
            step = more["next"] if more and not missing else r["next"]
            return {"means": r["means"], "next": step, "may_send": rules["may_send"][step], "rule": r["id"], "missing": missing}
    a = rules["otherwise_at"].get(where, rules["otherwise"])
    return {"means": a["means"], "next": a["next"], "may_send": rules["may_send"][a["next"]], "rule": None, "missing": []}


def explain(where, answer, known=None):
    a = read(where, answer, known=known)
    r = next((r for r in RULES["rules"] if r["id"] == a["rule"]), None)
    lines = [RULES["where"][where], "means:  %s. %s" % (a["means"], RULES["means"][a["means"]]),
             "next:   %s. %s" % (a["next"], RULES["next"][a["next"]])]
    if r is None:
        return "\n".join(lines + ["No rule fits this answer."])
    if a["missing"]:
        lines.append("later:  %s. %s Not before you know this:" % (r["if_known"]["next"], RULES["next"][r["if_known"]["next"]]))
        lines += ["        %s. %s" % (n, RULES["needs"][n]) for n in a["missing"]]
    keeps = RULES["keeps"].get(where)
    needs = (r.get("if_known") or {}).get("needs", [])
    if keeps and ("remembered" in needs or keeps.get("while") in needs or r.get("wait_within") == "keeps"):
        n, tied = keeps["at_least_hours"], keeps.get("while")
        lines.append("kept:   " + ("The store has to keep the key for at least %d hours, by the text. After that the same request is a new one." % n if n
                                   else "The store has to keep it as long as this holds: %s. %s" % (tied, RULES["needs"][tied]) if tied
                                   else "The text does not say how long the store keeps the key."))
    if "note" in r:
        lines.append("note:   " + r["note"])
    said = r["next_from"] if a["next"] == r["next"] else r["if_known"]["next_from"]
    lines.append("The next step is %s." % ("in the text" if said == "text" else "this project's reading; the text does not give one"))
    for s in r["sources"]:
        s = RULES["sources"][s]
        lines.append("source: https://github.com/%s/blob/%s/%s?plain=1#L%d-L%d" % (s["repo"], s["commit"], s["path"], *s["lines"]))
    return "\n".join(lines)


def main(argv):
    if argv == ["--where"]:
        print("\n".join("%-34s %s" % kv for kv in RULES["where"].items()))
        return 0
    if argv[:1] == ["--batch"] and len(argv) == 3:
        with open(argv[1], encoding="utf-8") as f:
            batch = json.load(f)
        out = {}
        for b in batch:
            try:
                a = read(b["case"]["where"], b["case"]["answer"], known=b["case"].get("known"))
                out[b["name"]] = {"means": a["means"], "may_send": a["may_send"]}
            except Exception as e:   # one malformed case does not take the others with it
                out[b["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
        with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1, sort_keys=True)
        return 0
    known = None
    if len(argv) == 4 and argv[2] == "--known":
        known, argv = argv[3].split(","), argv[:2]
        if not set(known) <= set(RULES["needs"]):
            print("--known takes: " + ", ".join(RULES["needs"]), file=sys.stderr)
            return 2
    if len(argv) == 2 and not argv[0].startswith("--"):
        if argv[0] not in RULES["where"]:
            print("no such place: %s. python3 reader.py --where lists them." % argv[0], file=sys.stderr)
            return 2
        with open(argv[1], encoding="utf-8") as f:
            print(explain(argv[0], json.load(f), known))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
