import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tally_rederivations import tally  # noqa: E402

A = "a" * 64
NIGHTS = {"2026-12-%02d" % d: {"board_core_sha256": A} for d in range(1, 31)}


def row(n, hand, night, core=A, mism=(), named=True, self=False, tlog=True):
    return {"run": "https://github.com/%s/x/actions/runs/%d/attempts/1" % (hand, n), "hand": hand, "night": night,
            "core": core, "mismatches": [{"cell": c, "board": "pass", "got": g} for c, g in mism],
            "named": named, "self": self, "public_tlog": tlog}


def T(rows, today="2026-12-20"):
    return tally({"nights": NIGHTS, "today": today, "rows": rows})


BAD = "b" * 64


def mrow(n, hand, night, lines):
    r = row(n, hand, night, core=BAD)
    r["verdict"] = "differs"
    r["mismatches"] = [{"cell": c, "path": p, "board": True, "rederived": v} for c, p, v in lines]
    return r


class Rules(unittest.TestCase):
    def test_field_names_rederived_and_paths(self):
        a = mrow(1, "alice", "2026-12-15", [("impl|corp", "per_vector.x.ok", False), ("impl|corp", "#2 per_vector.x.ok", False)])
        b = mrow(2, "bob", "2026-12-16", [("impl|corp", "#2 per_vector.x.ok", False), ("impl|corp", "per_vector.x.ok", False)])
        t = T([a, b])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "disputed")

    def test_two_paths_of_one_cell_count_once_for_cap(self):
        lines = [("impl%d|corp" % i, p, False) for i in range(5) for p in ("a", "#2 a")]
        t = T([mrow(1, "alice", "2026-12-15", lines), mrow(2, "bob", "2026-12-16", lines)])
        self.assertEqual([t["cells"]["impl%d|corp" % i]["state"] for i in range(5)], ["disputed"] * 5)

    def test_different_paths_are_different_discrepancies(self):
        t = T([mrow(1, "alice", "2026-12-15", [("impl|corp", "per_vector.x.ok", False)]),
               mrow(2, "bob", "2026-12-16", [("impl|corp", "per_vector.y.ok", False)])])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")

    def test_not_re_derivable_is_shown_not_counted(self):
        r = row(1, "alice", "2026-12-15", core="")
        r["verdict"] = "not_re_derivable"
        r["not_re_derivable"] = [{"implementation": "x", "why": "commit gone"}]
        t = T([r])
        self.assertEqual(t["rows"][0]["verdict"], "not re-derivable")
        self.assertEqual(t["cells"], {})
        self.assertEqual(t["hands"], {})


    def test_unnamed_row_is_not_shown(self):
        t = T([row(1, "alice", "2026-12-10", named=False)])
        self.assertEqual(t["rows"], [])
        self.assertEqual(len(t["dropped"]), 1)

    def test_self_row_shown_but_never_counted(self):
        rows = [row(i, "ogasurfproject-jpg", "2026-12-%02d" % (i + 1)) for i in range(4)]
        rows.append(row(9, "ogasurfproject-jpg", "2026-12-10", core=BAD, mism=[("x|c", "fail")]))
        rows.append(row(10, "ogasurfproject-jpg", "2026-12-11", core=BAD, mism=[("x|c", "fail")]))
        t = T(rows)
        self.assertEqual({r["hand_status"] for r in t["rows"]}, {"self"})
        self.assertEqual(t["hands"], {})
        self.assertEqual(t["cells"], {})
        self.assertEqual(t["counted_outside_rows"], 0)

    def test_new_hand_single_discrepancy_stays_unconfirmed(self):
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")])])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")
        self.assertEqual(t["rows"][0]["hand_status"], "new")

    def test_two_independent_hands_dispute(self):
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")]),
               row(2, "bob", "2026-12-16", core=BAD, mism=[("impl|corp", "fail")])])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "disputed")
        self.assertEqual(t["cells"]["impl|corp"]["reason"], "a second independent hand")

    def test_two_hands_different_results_do_not_corroborate(self):
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")]),
               row(2, "bob", "2026-12-16", core=BAD, mism=[("impl|corp", "error")])])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")

    def test_same_hand_another_night_disputes(self):
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")]),
               row(2, "alice", "2026-12-17", core=BAD, mism=[("impl|corp", "fail")])])
        self.assertEqual(t["cells"]["impl|corp"]["reason"], "the same hand on another night")

    def test_same_hand_same_night_twice_does_not_dispute(self):
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")]),
               row(2, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")])])
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")

    def test_cap_per_hand_per_night(self):
        cells = [("impl%d|corp" % i, "fail") for i in range(8)]
        t = T([row(1, "alice", "2026-12-15", core=BAD, mism=cells),
               row(2, "bob", "2026-12-16", core=BAD, mism=cells)])
        st = [t["cells"]["impl%d|corp" % i]["state"] for i in range(8)]
        self.assertEqual(st.count("disputed"), 5)
        self.assertEqual(st.count("unconfirmed"), 3)
        self.assertTrue(all("cap" in t["cells"]["impl%d|corp" % i]["reason"] for i in range(5, 8)))

    def test_established_after_three_agreeing_nights(self):
        rows = [row(i, "carol", "2026-12-0%d" % (i + 1)) for i in range(3)]
        rows.append(row(5, "carol", "2026-12-05", core=BAD, mism=[("impl|corp", "fail")]))
        t = T(rows)
        self.assertEqual(t["hands"]["carol"]["status"], "established")
        self.assertEqual(t["rows"][-1]["hand_status"], "established")
        self.assertEqual(t["cells"]["impl|corp"]["state"], "disputed")

    def test_three_agreements_same_night_do_not_establish(self):
        rows = [row(i, "carol", "2026-12-01") for i in range(3)]
        rows.append(row(5, "carol", "2026-12-05", core=BAD, mism=[("impl|corp", "fail")]))
        t = T(rows, today="2026-12-06")
        self.assertEqual(t["rows"][-1]["hand_status"], "new")
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")

    def test_resolved_kept_seven_nights_then_history_only(self):
        rows = [row(1, "alice", "2026-12-05", core=BAD, mism=[("impl|corp", "fail")]),
                row(2, "bob", "2026-12-06", core=BAD, mism=[("impl|corp", "fail")]),
                row(3, "dave", "2026-12-08")]
        t = T(rows, today="2026-12-15")
        self.assertEqual(t["cells"]["impl|corp"]["state"], "resolved")
        self.assertEqual(t["cells"]["impl|corp"]["resolved"], "2026-12-08")
        t2 = T(rows, today="2026-12-16")
        self.assertNotIn("impl|corp", t2["cells"])
        self.assertEqual([h["event"] for h in t2["history"]], ["disputed", "resolved"])

    def test_self_row_cannot_resolve(self):
        rows = [row(1, "alice", "2026-12-05", core=BAD, mism=[("impl|corp", "fail")]),
                row(2, "bob", "2026-12-06", core=BAD, mism=[("impl|corp", "fail")]),
                row(3, "ogasurfproject-jpg", "2026-12-08", self=True)]
        t = T(rows, today="2026-12-09")
        self.assertEqual(t["cells"]["impl|corp"]["state"], "disputed")

    def test_two_boards_one_day_both_counted_not_mixed(self):
        X, Y = "1" * 64, "2" * 64
        a = row(1, "alice", "2026-12-15", core=X); a["night_core"] = X
        b = row(2, "bob", "2026-12-15", core=Y); b["night_core"] = Y
        t = tally({"today": "2026-12-16", "rows": [a, b]})
        self.assertEqual([r["verdict"] for r in t["rows"]], ["agrees", "agrees"])
        self.assertEqual([r["night_core"] for r in t["rows"]], [X, Y])
        self.assertEqual(t["cells"], {})
        self.assertEqual(set(t["hands"]), {"alice", "bob"})

    def test_row_judged_by_its_own_board_not_the_day(self):
        Y = "2" * 64
        b = row(2, "bob", "2026-12-15", core=Y); b["night_core"] = Y
        t = T([b])                       # nights says the day's board is A; the row re-derived board Y
        self.assertEqual(t["rows"][0]["verdict"], "agrees")

    def test_same_day_other_board_does_not_resolve_or_confirm(self):
        X, Y = "1" * 64, "2" * 64
        a = mrow(1, "alice", "2026-12-15", [("impl|corp", "p", False)]); a["night_core"] = X
        b = row(2, "bob", "2026-12-15", core=Y); b["night_core"] = Y
        t = tally({"today": "2026-12-16", "rows": [a, b]})
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")
        self.assertEqual(t["history"], [])

    def test_two_nights_two_boards_same_hand_still_confirms(self):
        X, Y = "1" * 64, "2" * 64
        a = mrow(1, "alice", "2026-12-15", [("impl|corp", "p", False)]); a["night_core"] = X
        b = mrow(2, "alice", "2026-12-16", [("impl|corp", "p", False)]); b["night_core"] = Y
        t = tally({"today": "2026-12-16", "rows": [a, b]})
        self.assertEqual(t["cells"]["impl|corp"]["reason"], "the same hand on another night")

    def test_board_unknown_is_dropped(self):
        t = tally({"today": "2026-12-16", "rows": [row(1, "alice", "2026-12-15")]})
        self.assertEqual(t["rows"], [])
        self.assertEqual(t["dropped"][0]["why"], "the board it re-derived is not known")

    def test_self_owner_any_case(self):
        t = T([row(1, "OgaSurfProject-JPG", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")])])
        self.assertEqual(t["rows"][0]["hand_status"], "self")
        self.assertEqual(t["cells"], {})

    def test_private_row_is_labelled(self):
        t = T([row(1, "alice", "2026-12-15", tlog=False)])
        self.assertEqual(t["rows"][0]["clock"], "named, no public clock")

    def test_corroboration_window(self):
        t = T([row(1, "alice", "2026-12-01", core=BAD, mism=[("impl|corp", "fail")]),
               row(2, "bob", "2026-12-12", core=BAD, mism=[("impl|corp", "fail")])], today="2026-12-12")
        self.assertEqual(t["cells"]["impl|corp"]["state"], "unconfirmed")

    def test_deterministic(self):
        rows = [row(2, "bob", "2026-12-16", core=BAD, mism=[("impl|corp", "fail")]),
                row(1, "alice", "2026-12-15", core=BAD, mism=[("impl|corp", "fail")])]
        self.assertEqual(T(rows), T(list(reversed(rows))))


if __name__ == "__main__":
    unittest.main()
