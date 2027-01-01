#!/usr/bin/env python3
"""answers_in.py on files made for the purpose: the one form it keeps, and the files it must refuse without hanging,
following a link, or writing anything. Offline. Prints ok or NG per test and a last line with the counts."""
import json
import os
import signal
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import answers_in as ai   # noqa: E402
import measure            # noqa: E402

if os.name == "nt":   # said, counted as not run (exit 77), never as ok
    print("NOT RUN (Windows)  answers_in_test.py: answers_in.py takes a file only as the SDKs' own Linux user wrote it "
          "(st_uid, O_NOFOLLOW, dir_fd); Windows has none of these")
    sys.exit(77)
NAMES = ["N00000-0", "N00000-1", "N00003-0"]
UID = os.getuid()


def good(version="python"):
    return {"version": version, "repo": "https://github.com/a2aproject/a2a-%s.git" % version,
            "commit": measure.VERSIONS[version][1], "measured_at": "2026-12-28T22:59:01Z",
            "answers": {"N00000-0": "y", "N00000-1": "n", "N00003-0": "-"}}


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="answers-in-")
        self.src = os.path.join(self.t, "ask")
        os.mkdir(self.src)
        self.foreseen = os.path.join(self.t, "foreseen.json")
        with open(self.foreseen, "w", encoding="utf-8", newline="\n") as f:
            json.dump({n: {"python": True} for n in NAMES}, f)
        self.out = os.path.join(self.t, "census", "answers_python.json")
        os.mkdir(os.path.dirname(self.out))
        signal.alarm(10)   # a refusal must come at once; a hang is a failure

    def tearDown(self):
        signal.alarm(0)

    def put(self, data, name="answers_python.json"):
        p = os.path.join(self.src, name)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else json.dumps(data, indent=1).encode())
        return p

    def take(self, version="python", uid=UID, src=None):
        return ai.take(src or self.src, version, self.foreseen, self.out, uid)

    def refused(self, why_part, **k):
        with self.assertRaises(ai.Refused) as c:
            self.take(**k)
        self.assertIn(why_part, str(c.exception))
        self.assertFalse(os.path.lexists(self.out), "nothing may be written when the answers are refused")

    # the one form kept
    def test_the_form_census_writes_is_kept_and_written_again(self):
        self.put(good())
        doc = self.take()
        self.assertEqual(doc, good())
        with open(self.out, encoding="utf-8") as f:
            self.assertEqual(json.load(f), good())

    def test_a_week_the_sdk_could_not_be_set_up_is_kept(self):
        self.put({"version": "python", "answers": {n: "-" for n in NAMES}})
        self.assertEqual(self.take()["answers"], {n: "-" for n in NAMES})

    def test_a_file_census_py_save_writes_is_kept(self):
        sys.path.insert(0, HERE)
        p = os.path.join(self.src, "answers_python.json")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(good(), f, ensure_ascii=True, indent=1)
            f.write("\n")
        self.assertEqual(self.take(), good())

    # what the file is
    def test_a_link_to_another_file_is_not_followed(self):
        target = os.path.join(self.t, "github_output")
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            json.dump(good(), f)
        os.symlink(target, os.path.join(self.src, "answers_python.json"))
        self.refused("without following a link")

    def test_a_link_in_place_of_the_folder_is_not_followed(self):
        real = os.path.join(self.t, "real")
        os.mkdir(real)
        with open(os.path.join(real, "answers_python.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(good(), f)
        link = os.path.join(self.t, "linked")
        os.symlink(real, link)
        self.refused("as a folder", src=link)

    def test_a_pipe_is_refused_without_waiting(self):
        os.mkfifo(os.path.join(self.src, "answers_python.json"))
        self.refused("not a regular file")

    def test_a_folder_is_refused(self):
        os.mkdir(os.path.join(self.src, "answers_python.json"))
        self.refused("not a regular file")

    def test_a_file_far_too_big_is_refused_before_it_is_read(self):
        p = os.path.join(self.src, "answers_python.json")
        with open(p, "wb") as f:
            f.truncate(8 << 30)   # sparse: 8 GiB that take no room
        self.refused("larger than")

    def test_a_file_just_past_the_cap_is_refused(self):
        self.put(b" " * (ai.cap(NAMES) + 1))
        self.refused("larger than")

    def test_a_file_with_two_links_is_refused(self):
        p = self.put(good())
        os.link(p, os.path.join(self.t, "second_name"))
        self.refused("2 links")

    def test_a_file_of_another_user_is_refused(self):
        self.put(good())
        self.refused("not a file of the SDKs' user", uid=UID + 1)

    def test_no_file_is_refused(self):
        self.refused("could not be opened")

    # what the file says
    def test_bytes_that_are_not_utf8(self):
        self.put(b'{"version":"python","answers":{"\xff":"y"}}')
        self.refused("not UTF-8")

    def test_a_byte_order_mark(self):
        self.put(b"\xef\xbb\xbf" + json.dumps(good()).encode())
        self.refused("not ASCII")

    def test_a_name_twice(self):
        self.put(b'{"version":"python","answers":{"N00000-0":"y","N00000-1":"n","N00003-0":"y"},'
                 b'"answers":{"N00000-0":"y","N00000-1":"y","N00003-0":"y"}}')
        self.refused("twice")

    def test_nan(self):
        self.put(b'{"version":"python","answers":{"N00000-0":NaN,"N00000-1":"n","N00003-0":"y"}}')
        self.refused("NaN")

    def test_deep_nesting(self):
        self.put(b"[" * 200000 + b"]" * 200000)
        self.refused("larger than")   # the cap stops it before the parser sees it
        self.put(b"[" * 2000 + b"]" * 2000)
        with self.assertRaises(ai.Refused) as c:   # 3.9 stops at the depth, later versions read it as a list
            self.take()
        self.assertIn(str(c.exception), ("not one JSON value", "not a JSON object"))
        self.assertFalse(os.path.lexists(self.out))

    def test_an_array(self):
        self.put([good()])
        self.refused("not a JSON object")

    def test_a_member_more(self):
        self.put(dict(good(), note="hello"))
        self.refused("not the members")

    def test_another_sdk(self):
        self.put(good("go"))
        self.refused("another SDK")

    def test_another_commit(self):
        self.put(dict(good(), commit="0" * 40))
        self.refused("not the one in measure.py")

    def test_a_repository_that_is_not_github(self):
        self.put(dict(good(), repo="file:///home/runner/work"))
        self.refused("not the one of the board")

    def test_a_time_not_of_the_form(self):
        self.put(dict(good(), measured_at="2026-12-28 22:59"))
        self.refused("not of the form")

    def test_a_copy_left_out(self):
        d = good()
        del d["answers"]["N00003-0"]
        self.put(d)
        self.refused("not for exactly the copies")

    def test_a_copy_more(self):
        d = good()
        d["answers"]["N00009-0"] = "y"
        self.put(d)
        self.refused("not for exactly the copies")

    def test_an_answer_not_of_the_four(self):
        d = good()
        d["answers"]["N00000-0"] = "yes"
        self.put(d)
        self.refused("not y, n, ? or -")

    def test_an_answer_that_is_not_text(self):
        d = good()
        d["answers"]["N00000-0"] = True
        self.put(d)
        self.refused("not y, n, ? or -")

    def test_an_sdk_not_of_the_four(self):
        self.put(good(), name="answers_rust.json")
        self.refused("not one of the four", version="rust")

    def test_out_already_there_is_not_overwritten(self):
        self.put(good())
        with open(self.out, "w", encoding="utf-8", newline="\n") as f:
            f.write("before")
        with self.assertRaises(FileExistsError):
            self.take()
        with open(self.out, encoding="utf-8") as f:
            self.assertEqual(f.read(), "before")

    def test_main_prints_no_byte_of_a_refused_file(self):
        import contextlib
        import io
        self.put(b'{"version":"python","answers":{"SECRET-NAME-IN-A-CARD":"y"}}')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ai.main([self.src, "python", self.foreseen, self.out, "--uid", str(UID)])
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET", buf.getvalue())


class Result(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        print("ok  %s" % test._testMethodName)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        print("NG  %s" % test._testMethodName)

    def addError(self, test, err):
        super().addError(test, err)
        print("NG  %s (error)" % test._testMethodName)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(T)
    r = unittest.TextTestRunner(resultclass=Result, verbosity=0, stream=open(os.devnull, "w", encoding="utf-8", newline="\n")).run(suite)
    bad = len(r.failures) + len(r.errors)
    for t, tb in r.failures + r.errors:
        print("---", t._testMethodName, "\n" + tb)
    print("ANSWERS_IN_TEST tests=%d ok=%d NG=%d" % (r.testsRun, r.testsRun - bad, bad))
    sys.exit(1 if bad else 0)
