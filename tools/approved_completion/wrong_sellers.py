"""Fifty-one sellers, each with one rule of the text left out. Which of them does a file of cases let through?

    python3 wrong_sellers.py FILE [FILE ...]
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# (what the seller does wrong, with the RFC section; the text of seller.py that is replaced; what replaces it)
WRONG = [
('6.2 compares only the revision, not approved_purchase, on the same key','fingerprint = canonical_body(body)','fingerprint = canonical_body({k: v for k, v in body.items() if k != "approved_purchase"})'),
('6.2 compares only approved_purchase, not the revision','fingerprint = canonical_body(body)','fingerprint = canonical_body({k: v for k, v in body.items() if k != "expected_revision"})'),
('6.9 a recorded 409 is not kept: the same key runs again','        if answer["http"] >= 500:','        if answer["http"] >= 500 or answer["http"] == 409:'),
('6.5 a 5xx is kept','        if answer["http"] >= 500:','        if False:'),
('4.4.1 the update carried by complete is dropped','        if body.get("update"):\n            self.update(body["update"])\n',''),
('4.4.1 checks run before the update carried by complete','''        if body.get("update"):
            self.update(body["update"])

        expected = body.get("expected_revision")
        approved = body.get("approved_purchase")
        now = self.digest()
''','''        expected = body.get("expected_revision")
        approved = body.get("approved_purchase")
        now = self.digest()
        REV = self.revision
        if body.get("update") and (expected is None or expected == REV):
            self.update(body["update"]); expected = self.revision if expected else None
'''),
('4.4.1 purchase is checked before revision','''        if expected is not None and expected != self.revision:
            return self._refuse("session_changed", "$.expected_revision", expected, approved, now, before)
        if approved is not None and approved != now:
            return self._refuse("purchase_changed", "$.approved_purchase", expected, approved, now, before)
''','''        if approved is not None and approved != now:
            return self._refuse("purchase_changed", "$.approved_purchase", expected, approved, now, before)
        if expected is not None and expected != self.revision:
            return self._refuse("session_changed", "$.expected_revision", expected, approved, now, before)
'''),
('4.4.1 the hash is not compared, only amount and currency','if approved is not None and approved != now:','if approved is not None and (approved["amount"], approved["currency"]) != (now["amount"], now["currency"]):'),
('4.4.1 the currency is not compared','if approved is not None and approved != now:','if approved is not None and (approved["amount"], approved["line_items_hash"]) != (now["amount"], now["line_items_hash"]):'),
('4.4.1 only the amount going up is refused','if approved is not None and approved != now:','if approved is not None and (approved["amount"] < now["amount"] or approved["line_items_hash"] != now["line_items_hash"]):'),
('4.4.1 the hash is over sorted line items','for i in line_items]','for i in sorted(line_items, key=lambda x: x["id"])]'),
('4.4.1 the hash leaves the quantity out','[i["id"], i["quantity"], i["total"]]','[i["id"], 1, i["total"]]'),
('4.4.1 a 409 uses up the token','        self.refusals.append({','        self.processor.tokens.get(self._c, {})["used"] = True\n        self.refusals.append({'),
('4.4.1 a 409 extends the token','        self.refusals.append({','        self.processor.tokens.get(self._c, {})["expires_at"] += 100\n        self.refusals.append({'),
('4.4.1 an unchanged write makes a new revision','        if after == self.terms:\n            return self.session()\n',''),
('4.4.1 the move to authentication_required makes a new revision','            self.status = "authentication_required"\n','            self.status = "authentication_required"\n            self.rev += 1\n'),
('4.4.1 a change that moves no amount keeps the revision','        if after == self.terms:','        if total_of(after) == total_of(self.terms):'),
('4.4.1 an update that changes nothing ends the hold','        if after == self.terms:\n            return self.session()\n','        if after == self.terms:\n            self.hold = None; self.status = "ready_for_payment"\n            return self.session()\n'),
('4.4.1 an update during the hold keeps the hold','        if self.hold:\n            self.hold = None\n            self.status = "ready_for_payment"\n        return self.session()','        return self.session()'),
('4.4.1 the hold ignores the expiry of a mandate','min(ends, mandate) if mandate is not None else ends','ends'),
('4.4.1 the hold never ends by time','self.processor.now >= self.hold["ends_at"]','False'),
('4.4.1 the end of the hold makes a new revision','''self.hold["ends_at"]:
            self.hold = None''','''self.hold["ends_at"]:
            self.rev += 1
            self.hold = None'''),
('4.4.1 the checks are skipped on the complete with authentication_result','        if expected is not None and expected != self.revision:','        if self.hold:\n            expected = approved = None\n        if expected is not None and expected != self.revision:'),
('4.4.1 another credential is accepted while held','if credential != self.hold["credential"]:','if False:'),
('4.4 while held, a complete without a result is treated as new','            if result is None:','            if result is None and credential is None:'),
('4.4.1 a second challenge is a second hold','said == "authentication_required" and not second','said == "authentication_required"'),
('4.4.1 a challenge without metadata is a hold','said == "authentication_required" and not second','said.startswith("authentication_") and not second'),
('6.9 the seller refuses on its own clock','        second = self.hold is not None\n','        second = self.hold is not None\n        if self.processor.now + self.clock_offset >= self.processor.tokens[credential]["expires_at"]:\n            return self._error(400, "token_expired", None)\n'),
('6.9 the approved snapshot is not kept','            self.snapshots.append({','            [].append({'),
('6.9 refusals are not kept','        self.refusals.append({','        [].append({'),
('6.9 the refusal record leaves both revisions out','"code": code, "expected_revision": expected, "revision": self.revision,','"code": code,'),
('4.4.1 the 409 comes without the current session','        answer["session"] = self.session()\n','        answer["session"] = {"messages": []}\n'),
('4.4.1 session_changed says param $.approved_purchase','"session_changed", "$.expected_revision"','"session_changed", "$.approved_purchase"'),
('4.4.1 the second challenge or decline keeps the hold','        if second:                         # the issuer has answered, so there is nothing left to hold for (7i)\n            self.hold = None\n            self.status = "ready_for_payment"\n',''),
]

# The second round, written after 48ad608 took in the cases for the first.
SECOND = [
('6.3 while held, the first complete sent again is treated as new','        if kept:\n','        if kept and not (self.hold and kept["answer"]["status"] == "authentication_required"):\n'),
('6.3 while held, the first complete sent again gets its answer without the metadata','            return dict(copy.deepcopy(kept["answer"]), replayed=True)','            return {k: v for k, v in kept["answer"].items() if k != "authentication_metadata"}'),
('6.2 the order of the members makes another body','    return json.dumps(norm(body), sort_keys=True, ensure_ascii=False)','    return json.dumps(norm(body), ensure_ascii=False)'),
('6.2 authentication_result on a used key is answered with the first answer','fingerprint = canonical_body(body)','fingerprint = canonical_body({k: v for k, v in body.items() if k != "authentication_result"})'),
('4.4.1 after a 409 the same key is good for a new approval','            if kept["body"] != fingerprint:\n                return','            if kept["body"] != fingerprint and kept["answer"]["http"] == 409:\n                self.outcomes.pop(key)\n                return self.complete(key, body)\n            if kept["body"] != fingerprint:\n                return'),
('4.4.1 purchase_changed uses up the token, session_changed does not','        self.refusals.append({','        self.processor.tokens.get(self._c, {})["used"] = code == "purchase_changed"\n        self.refusals.append({'),
('4.4.1 expected_revision is checked only when approved_purchase is there too','if expected is not None and expected != self.revision:','if expected is not None and approved is not None and expected != self.revision:'),
('4.4.1 the update carried by the complete with authentication_result is dropped','        if body.get("update"):\n','        if body.get("update") and result is None:\n'),
("6.9 the hold ends on the seller's own clock",'self.processor.now >= self.hold["ends_at"]','self.processor.now + self.clock_offset >= self.hold["ends_at"]'),
('6.9 the end of a mandate is reported as the token having expired','"token_expired" if self.processor.expired(credential) else "mandate_expired"','"token_expired"'),
('4.4.1 when the hold has ended, the session still says authentication_required','self.hold["ends_at"]:\n            self.hold = None\n            self.status = "ready_for_payment"','self.hold["ends_at"]:\n            self.hold = None'),
('4.4.1 a refused credential ends the hold','            if credential != self.hold["credential"]:\n','            if credential != self.hold["credential"]:\n                self.hold, self.status = None, "ready_for_payment"\n'),
('4.4 a complete without a result ends the hold','            if result is None:\n','            if result is None:\n                self.hold, self.status = None, "ready_for_payment"\n'),
]

# The third round, after 317c9fc: a refused complete leaves the session as it was.
KEEP = '        self.terms, self.rev, self.seen, self.hold, self.status = before\n'
THIRD = [
('4.4.1 a refused complete keeps the update it carried', KEEP, '        pass\n'),
('4.4.1 a purchase_changed refusal keeps the update it carried', '        self._as_it_was(before)\n        self.refusals', '        if code == "session_changed":\n            self._as_it_was(before)\n        self.refusals'),
('4.4.1 a complete refused by the issuer keeps the update it carried', '        self._as_it_was(before)\n        if second:', '        if second:'),
('4.4.1 a decline after the authentication keeps the hold', '        if second:                         # the', '        if second and said != "declined":  # the'),
]


def main():
    files = [os.path.abspath(f) for f in sys.argv[1:]]
    if not files:
        sys.exit(__doc__)
    with open(os.path.join(HERE, "seller.py"), encoding="utf-8") as f:
        source = f.read()
    through = 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(HERE, "run_cases.py"), encoding="utf-8") as f, open(os.path.join(d, "run_cases.py"), "w", encoding="utf-8", newline="\n") as g:
            g.write(f.read())
        with open(os.path.join(d, "seller.py"), "w", encoding="utf-8", newline="\n") as g:
            g.write(source)
        for path in files:                 # a case that the seller itself fails would "catch" everybody
            r = subprocess.run([sys.executable, "-B", "run_cases.py", path], cwd=d, capture_output=True, text=True, encoding="utf-8")
            if r.returncode:
                sys.exit("seller.py itself does not follow %s:\n%s" % (os.path.basename(path), "\n".join(
                    x for x in r.stdout.splitlines() if x.startswith("NO")) or r.stderr))
        for name, old, new in WRONG + SECOND + THIRD:
            if source.count(old) != 1:
                sys.exit("seller.py has changed, no single place for: " + name)
            text = source.replace(old, new)
            if "self._c" in new:
                line = '        result = body.get("authentication_result")\n'
                text = text.replace(line, line + "        self._c = credential\n")
            with open(os.path.join(d, "seller.py"), "w", encoding="utf-8", newline="\n") as g:
                g.write(text)
            caught = []
            for path in files:
                r = subprocess.run([sys.executable, "-B", "run_cases.py", path], cwd=d, capture_output=True, text=True, encoding="utf-8")
                caught += re.findall(r"^NO +(\S+)", r.stdout, re.M)
                if not re.search(r"^\d+ of \d+$", r.stdout, re.M):
                    sys.exit(name + "\n" + r.stderr)
            through += not caught
            print("%-9s %s%s" % ("caught" if caught else "PASSES", name, "  (%s)" % ", ".join(caught[:3]) if caught else ""))
    print("%d wrong sellers, %d pass every case" % (len(WRONG + SECOND + THIRD), through))
    return 1 if through else 0


if __name__ == "__main__":
    sys.exit(main())
