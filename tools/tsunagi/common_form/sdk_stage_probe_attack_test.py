#!/usr/bin/env python3
"""Two ways in which sdk_stage_probe.py said ok without having looked, found by our reviewers on 30 December 2026, and one
attempt that found none. Reads made-up answers of the kernel; no other user, no unit.

    python3 sdk_stage_probe_attack_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import inspect
import io
import json
import os
import re
import socket
import stat
import sys
import tempfile
import time
import traceback

RUN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(RUN, "tools", "tsunagi", "common_form"))
import sdk_stage_probe as probe   # noqa: E402
RESULTS = []

HEAD = "Num       RefCount Protocol Flags    Type St Inode Path\n"


def row(n, flags, kind, state, path):
    return "ffff9b2a%08x: 00000002 00000000 %08x %04x %02x %d %s\n" % (n, flags, kind, state, 30000 + n, path)


class Setup(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Setup(what)


def test(fn):
    t0 = time.time()
    try:
        closed, note = fn()
        mark = "ok   " if closed else "NG   "
    except Setup as e:
        mark, note = "SETUP", str(e)
    except Exception:
        mark, note = "NG   ", "exception: " + traceback.format_exc().strip().splitlines()[-1]
    RESULTS.append(mark.strip())
    print("%s %s  [%s] (%.1fs)" % (mark, fn.__name__, note, time.time() - t0))
    sys.stdout.flush()


def sockets_of(text):
    real = getattr(probe, "open", None)
    probe.open = lambda p, *a, **k: io.StringIO(text) if p == "/proc/net/unix" else open(p, *a, **k)
    try:
        return probe.file_sockets()
    finally:
        if real is None:
            del probe.open
        else:
            probe.open = real


def outer_line(start):
    src = inspect.getsource(probe.outer)
    for x in src.split("\n"):
        if x.strip().startswith(start):
            return x.strip()
    raise Setup("no line %r in outer()" % start)


# ---- 5: the probe's measuring ---------------------------------------------------------------------------------------------
def test_file_sockets_reads_the_usual_forms():
    """(expected closed) A /proc/net/unix made for the purpose: a listening stream socket, a listening seqpacket socket, a
    datagram socket, a stream socket that only connected out (no 0x10000), and an abstract one (@). file_sockets() must
    list the first three and not the last two. This shows that the input form is the kernel's, for the test after it."""
    text = HEAD + row(1, 0x10000, 1, 1, "/run/snapd.socket") + row(2, 0x10000, 5, 1, "/var/lib/svc/seq.sock") + \
        row(3, 0, 2, 7, "/run/systemd/journal/dev-log") + row(4, 0, 1, 3, "/run/client.sock") + row(5, 0x10000, 1, 1, "@/tmp/.X11-unix/X0")
    got = sockets_of(text)
    want = ["/run/snapd.socket", "/run/systemd/journal/dev-log", "/var/lib/svc/seq.sock"]
    return got == want, "listed %s" % got


def test_file_sockets_lists_every_socket_a_client_can_reach():
    """file_sockets() keeps only the paths that start with "/". A daemon that binds its socket by a name relative to its
    working folder (bind("lxd.sock") after chdir) is shown in /proc/net/unix by that name alone, with no folder: the probe
    drops it without a word, so "net unit-b: none of the host's sockets that are files" is ok whether unit b reaches it or
    not. A name with a line break is cut in two by the split. And /proc/net/unix holds the sockets of the probe's own
    network namespace only, and the name as it was at bind (a socket file moved or bind-mounted since is tried at the old
    name); those two cannot be made here. The probe should at least count the listening sockets it could not place and
    not call the check ok while there are any."""
    rel, nl = "lxd-relative.sock", "/var/lib/svc/a\nb.sock"
    text = HEAD + row(1, 0x10000, 1, 1, "/run/snapd.socket") + row(2, 0x10000, 1, 1, rel) + row(3, 0x10000, 1, 1, nl)
    got = sockets_of(text)
    missing = [p for p in (rel, nl) if p not in got]
    # the same kind of false ok in the count of /run: a folder that cannot be listed is not an empty one
    d = tempfile.mkdtemp(prefix="n4-run-")
    os.makedirs(os.path.join(d, "run"))
    open(os.path.join(d, "run", "a.socket-stand-in"), "w", encoding="utf-8", newline="\n").close()
    os.chmod(os.path.join(d, "run"), stat.S_IXUSR | stat.S_IWUSR)        # 0300: can be passed through, not listed
    count = probe._files_under(os.path.join(d, "run"))[0]
    there = os.path.exists(os.path.join(d, "run", "a.socket-stand-in"))
    os.chmod(os.path.join(d, "run"), stat.S_IRWXU)
    return not missing and (count == -1 or os.getuid() == 0), "listed %d of 3 listening sockets; dropped without a word: %s; (beside: the /run count says %d for a folder that holds a file reachable by name: %s)" % (
        len(got), [m.replace("\n", "\\n") for m in missing], count, there)


def _as_nobody(fn):
    """fn's answer from a child that is not root (root lists and passes through every folder)."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            if os.getuid() == 0:
                try:
                    os.setgroups([])
                    os.setgid(65534)
                    os.setuid(65534)
                except OSError:          # in a user namespace with one user: still root there, but without its powers
                    import ctypes
                    head, none = (ctypes.c_uint32 * 2)(0x20080522, 0), (ctypes.c_uint32 * 6)()
                    if ctypes.CDLL(None, use_errno=True).capset(head, none):
                        raise
            os.write(w, json.dumps(fn()).encode())
        finally:
            os._exit(0)
    os.close(w)
    with os.fdopen(r, "rb") as f:
        out = f.read()
    os.waitpid(pid, 0)
    return json.loads(out)


def test_a_folder_that_is_shut_to_the_user_holds_nothing_for_it():
    """systemd makes folders of its own under the empty /run of unit b (/run/systemd/incoming, mode 0600, of root): the
    SDKs' user can neither list them nor pass through. The count said -1 for that and the trial of 2026-12-31 stopped,
    with nothing in reach. A shut folder of somebody else counts for nothing and is named; one that can be passed
    through, or that is the user's own and so can be opened up by it, is still -1."""
    def look():
        d = tempfile.mkdtemp(prefix="n4-shut-")
        got = {"root's own folder": probe._files_under("/root")} if os.getuid() else {}
        for mode in (0o000, 0o300, 0o700):
            f = os.path.join(d, "m%o" % mode)
            os.makedirs(f)
            open(os.path.join(f, "x"), "w", encoding="utf-8", newline="\n").close()
            os.chmod(f, mode)
            got["%04o" % mode] = probe._files_under(f)[0]
            real, os.getuid = os.getuid, lambda: -5              # the same folder, as if it were somebody else's
            got["%04o of another" % mode] = probe._files_under(f)[0]
            os.getuid = real
            os.chmod(f, 0o700)
            os.remove(os.path.join(f, "x"))
            os.rmdir(f)
        os.rmdir(d)
        return got
    got = _as_nobody(look)
    return dict(got, **{"root's own folder": got.get("root's own folder", [0, ["/root"]])}) == {
                   "root's own folder": [0, ["/root"]], "0000": -1, "0300": -1, "0700": 1,
                   "0000 of another": 0, "0300 of another": -1, "0700 of another": 1}, got


def test_the_probe_measures_every_address_of_the_machine():
    """The probe takes the machine's own addresses from `hostname -I`, keeps those matching [0-9.]+ (IPv4 only) and listens
    on 0.0.0.0 (IPv4 only). Unit a denies 10/8, 172.16/12, 192.168/16, 100.64/10, fc00::/7 and fe80::/10, but not a global
    IPv6 address of the machine: a service of the host listening on [::] is reached there from unit a, and the probe
    neither listens on IPv6 nor tries those addresses, so "net unit-a: ... at the machine's own: 0 reached" can be ok while
    it is reached. Whether GitHub's runner has a global IPv6 address has not been looked at from here."""
    line = outer_line("own = ")
    fake = "10.1.0.4 172.17.0.1 2603:1030:20c:3::4b fd00:1::4 "
    ns = {"re": re, "sh": lambda argv, *a, **k: (0, fake)}
    exec(line, ns)
    own = ns["own"]
    missing = [x for x in fake.split() if x not in own]
    six = []
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(("::1", 0))
        six = ["::1"]
    except OSError:
        pass                                     # this machine has no IPv6
    here = ["127.0.0.1", "127.0.0.53", "127.0.0.2"] + six
    held, port = probe.listen_on(here)
    answered = [x for x in here if probe._tcp(x, port)]
    for s in held:
        s.close()
    silent = [x for x in here if not probe._tcp(x, port)]
    uses = "listen_on(own + " in inspect.getsource(probe.outer)
    return not missing and uses and answered == here and silent == here, "of `hostname -I` %s the probe tries %s; one port open at %s, and closed at %s after it" % (fake.split(), own, answered, silent)


def main():
    linux_only = {   # Windows only: said, counted as NOT RUN, never as ok
        test_file_sockets_lists_every_socket_a_client_can_reach: "it makes listening Unix sockets as this user and as another (os.getuid)",
        test_a_folder_that_is_shut_to_the_user_holds_nothing_for_it: "it shuts folders with chmod in a forked child (os.fork, POSIX modes)"}
    for fn in (test_file_sockets_reads_the_usual_forms,
               test_file_sockets_lists_every_socket_a_client_can_reach,
               test_a_folder_that_is_shut_to_the_user_holds_nothing_for_it,
               test_the_probe_measures_every_address_of_the_machine):
        if os.name == "nt" and fn in linux_only:
            RESULTS.append("NOT RUN")
            print("NOT RUN (Windows) %s  [%s]" % (fn.__name__, linux_only[fn]), flush=True)
            continue
        test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP"))
          + (", %d NOT RUN (Windows)" % RESULTS.count("NOT RUN") if "NOT RUN" in RESULTS else ""))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 77 if "NOT RUN" in RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
