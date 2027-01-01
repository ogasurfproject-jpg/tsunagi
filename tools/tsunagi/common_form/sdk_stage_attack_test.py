#!/usr/bin/env python3
"""Three holes that our reviewers found in sdk_stage.sh on 30 December 2026, before it was used on a card, and two attempts
that found none. The script runs with stand-ins for sudo, systemd-run, pgrep and pkill: no other user, no unit, no SDK. What
systemd does with the properties is measured on a runner (sdk_stage_probe.py); these tests read what the script hands to it.

    python3 sdk_stage_attack_test.py

ok    the hole is closed
NG    the hole is open
SETUP the test could not set itself up; it says nothing about the hole
"""
import ipaddress
import json
import os
import random
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import traceback

RUN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
STAGE = os.path.join(RUN, "tools", "tsunagi", "common_form", "sdk_stage.sh")
RESULTS = []
CARD_AS_DIGITS = "066111098032083097109112108101"   # "Bob Sample" as three-digit codes: what a card says, written as digits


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


def write_exe(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(path, stat.S_IRWXU)


def stand_ins(unit_body):
    """a folder of stand-ins; unit_body is the shell text the stand-in systemd-run runs in place of the unit"""
    d = tempfile.mkdtemp(prefix="n2-stage-")
    b = os.path.join(d, "bin")
    os.makedirs(b)
    cap = os.path.join(d, "systemd-run.args")
    write_exe(os.path.join(b, "sudo"), '#!/bin/bash\nif [ "$1" = systemd-run ]; then shift; exec "%s/systemd-run" "$@"; fi\n'
                                        'echo "sudo $*" >> "%s/sudo.log"\nexit 0\n' % (b, d))
    write_exe(os.path.join(b, "systemd-run"), '#!/bin/bash\nprintf "%%s\\n" "$@" > "%s"\n%s\n' % (cap, unit_body))
    write_exe(os.path.join(b, "pgrep"), "#!/bin/bash\nexit 1\n")
    write_exe(os.path.join(b, "pkill"), "#!/bin/bash\nexit 1\n")
    census = os.path.join(d, "census")
    os.makedirs(os.path.join(census, "cards"))
    with open(os.path.join(census, "foreseen.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"N00001-0": {}}, f)
    return d, b, cap, census


def stage(b, *args, extra_env=None):
    env = dict(os.environ, PATH=b + ":" + os.environ.get("PATH", "/usr/bin:/bin"), GITHUB_WORKSPACE=RUN, SDK_ASK_GRID="1")
    env.update(extra_env or {})
    p = subprocess.run(["bash", STAGE] + list(args), env=env, capture_output=True, timeout=120)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def runner_commands(text):
    """lines the runner would read as a workflow command: '::' after leading white space, or '##[' anywhere"""
    return [x for x in text.split("\n") if x.lstrip().startswith("::") or "##[" in x]


# ---- 2: sdk_stage.sh -------------------------------------------------------------------------------------------------
def test_what_the_sdk_prints_in_ask_does_not_reach_the_log():
    """In ask (unit b, no network, the cards in reach) only the line of counts is meant to be shown. The line is found with
    grep -E "^$v: [0-9]+ admitted, [0-9]+ refused, ..." over up to 4 MiB of what the unit printed: the digits have no
    bound and every matching line is shown. The SDK's code (it can rewrite census.py in its own copy $REPO during prepare,
    or write to its parent's stdout) prints what a card says as digits, as many lines as it likes, and they go into the
    public log. Here the stand-in for the unit prints 20000 such lines carrying a name written as digits."""
    line = "python: %s admitted, 0 refused, 0 the SDK could not read, 0 without an answer" % CARD_AS_DIGITS
    d, b, cap, census = stand_ins("for i in $(seq 1 20000); do echo '%s'; done\necho 'python: 1 admitted, 0 refused, 0 the SDK could not read, 0 without an answer'\nexit 0" % line)
    code, out, err = stage(b, "ask", "python", census)
    shown = out + err
    need(os.path.exists(cap), "the stand-in systemd-run was not called: %s" % shown[-300:])
    n = shown.count(CARD_AS_DIGITS)
    digits = sum(len(m) for m in re.findall(r"[0-9]+", "\n".join(x for x in shown.split("\n") if x.startswith("python: "))))
    return n == 0, "exit %s; the name in digits shown %d times; %d digits of the SDK's choosing in the log from one ask" % (code, n, digits)


def unit_a_properties():
    d, b, cap, census = stand_ins("exit 0")
    code, out, err = stage(b, "prepare", "python", census)
    need(os.path.exists(cap), "prepare did not call systemd-run: exit %s %s %s" % (code, out[-200:], err[-300:]))
    args = open(cap, encoding="utf-8").read().split("\n")
    props = {}
    for i, a in enumerate(args):
        if a == "-p" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            props.setdefault(k, []).append(v)
    return props, args


def test_unit_a_cannot_reach_the_runners_own_address_or_its_network():
    """Unit a (prepare: the SDK's setup code, with the network) is to have no reach to the host's own services and the
    metadata addresses. IPAddressDeny lists 127.0.0.0/8, ::1, 169.254.0.0/16, fe80::/64, multicast and 168.63.129.16. It
    does not list the runner's own address on its interface (on GitHub's Azure machines in 10.0.0.0/8), so any service of
    the host bound to 0.0.0.0 is reached through that address, as are the other machines of that network. IPAddressAllow
    opens the DNS stub's address (127.0.0.53) for every port, and on that address, too, a service bound to 0.0.0.0 answers.
    And link-local in IPv6 is fe80::/10, not /64. Read only: systemd is not run here."""
    props, _ = unit_a_properties()
    deny = " ".join(props.get("IPAddressDeny", [])).split()
    allow = " ".join(props.get("IPAddressAllow", [])).split()
    nets = []
    for x in deny:
        try:
            nets.append(ipaddress.ip_network(x, strict=False))
        except ValueError:
            pass
    must = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fe80::/10", "fc00::/7"]
    missing = [m for m in must if not any(ipaddress.ip_network(m).version == n.version and ipaddress.ip_network(m).subnet_of(n) for n in nets)]
    # the stand-in reads this machine's /etc/resolv.conf, so the allowed addresses are this machine's and are not printed
    return not missing, "IPAddressDeny %s; IPAddressAllow: %d addresses (not printed); not covered: %s" % (deny, len(allow), missing)


def test_units_cannot_write_the_tool_cache_or_the_runners_home():
    """(expected closed) /opt/hostedtoolcache is 777 on GitHub's runner. Both units must have ProtectSystem=strict and
    ProtectHome=yes, and write only below /srv/census-sdk, so the python3 and node that later steps run as the runner are
    out of the SDKs' reach. Read only: systemd is not run here."""
    props_a, _ = unit_a_properties()
    d, b, cap, census = stand_ins("exit 0")
    stage(b, "ask", "python", census)
    args = open(cap, encoding="utf-8").read().split("\n")
    props_b = {}
    for i, a in enumerate(args):
        if a == "-p" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            props_b.setdefault(k, []).append(v)
    bad = []
    for name, p in (("a", props_a), ("b", props_b)):
        if p.get("ProtectSystem") != ["strict"] or p.get("ProtectHome") != ["yes"] or p.get("PrivateTmp") != ["yes"]:
            bad.append(name + ": protect")
        rw = " ".join(p.get("ReadWritePaths", [])).split()
        if not rw or any(not x.lstrip("-").startswith("/srv/census-sdk/") for x in rw):
            bad.append(name + ": ReadWritePaths %s" % rw)
    return not bad, "unit a ReadWritePaths %s, unit b %s; %s" % (props_a.get("ReadWritePaths"), props_b.get("ReadWritePaths"), bad or "both strict")


def test_unit_b_reaches_no_socket_of_a_root_daemon_that_goes_out_to_the_network():
    """Unit b (ask: the cards in reach) is to have no network: PrivateNetwork=yes is a network namespace of its own, which
    keeps out TCP, UDP and abstract sockets, but not the sockets that are files. ProtectSystem=strict makes /run read-only,
    and a socket on a read-only mount can still be connected to (that is why /run/dbus and io.systemd.Resolve are made
    inaccessible). Ubuntu's snapd listens on /run/snapd.socket and /run/snapd-snap.socket for every user, and for a user
    with no login it still asks the store on the network (GET /v2/find?q=..., /v2/snaps/info): what is in the query leaves
    the machine. The same holds for any root daemon with a file socket open to all that fetches on a client's word. Unit b
    should see no file socket under /run but the journal's (for example TemporaryFileSystem=/run, or InaccessiblePaths for
    each), and at least the two of snapd. Read only: systemd is not run here, and whether GitHub's ubuntu-24.04 image runs
    snapd with its socket open has not been looked at from here."""
    d, b, cap, census = stand_ins("exit 0")
    stage(b, "ask", "python", census)
    need(os.path.exists(cap), "ask did not call systemd-run")
    args = open(cap, encoding="utf-8").read().split("\n")
    hidden, tmpfs = [], []
    for i, a in enumerate(args):
        if a == "-p" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            if k == "InaccessiblePaths":
                hidden += [x.lstrip("-") for x in v.split()]
            if k == "TemporaryFileSystem":
                tmpfs += [x.split(":")[0] for x in v.split()]
    covered = lambda path: any(path == h or path.startswith(h.rstrip("/") + "/") for h in hidden + tmpfs)
    want = ["/run/snapd.socket", "/run/snapd-snap.socket"]
    open_ = [w for w in want if not covered(w)]
    return not open_, "unit b InaccessiblePaths %s, TemporaryFileSystem %s; still in reach: %s" % (hidden, tmpfs, open_)


def test_what_prepare_shows_holds_no_runner_command():
    """(expected closed) What the SDK's setup prints in prepare is shown through shown(): ::stop-commands:: with a token of 48
    hex digits, every line prefixed, ##[ broken, control characters and bytes over 126 dropped. 3000 lines made to be
    commands (leading blanks, CR, NUL, tabs, ESC, UTF-8 look-alikes, ##[ split by bytes that are dropped, a guessed resume
    token) must give no line the runner reads as a command but the script's own two."""
    rnd = random.Random(20261231)
    pieces = ["::set-output name=clean::yes", "::add-mask::yes", "::stop-commands::x", "::error::x", "##[group]x", "#\x00#[x",
              "#\r#[x", "#\x1b#[x", "\t::warning::x", "  ::debug::x", "\r::notice::x", "\x0b::x", "\x0c::x", " ::x",
              "：：set-output", "::x::", "#\x7f#[", "##\x00[", "## [", "\x85::x"]
    lines = []
    for i in range(3000):
        lines.append("".join(rnd.choice(pieces) if rnd.random() < 0.7 else chr(rnd.randrange(0, 0x250)) for _ in range(rnd.randrange(1, 5))))
    payload = "\n".join(lines).encode("utf-8", "surrogatepass")
    blob = os.path.join(tempfile.mkdtemp(prefix="n2-shown-"), "blob")
    with open(blob, "wb") as f:
        f.write(payload)
    d, b, cap, census = stand_ins("cat %s\nexit 0" % shlex.quote(blob))
    code, out, err = stage(b, "prepare", "python", census)
    cmds = runner_commands(out + err)
    mine = [x for x in cmds if re.fullmatch(r"::stop-commands::[0-9a-f]{48}", x) or re.fullmatch(r"::[0-9a-f]{48}::", x)]
    other = [x for x in cmds if x not in mine]
    return len(mine) == 2 and not other, "exit %s; %d lines in, the script's own commands %d, other command lines %d %s" % (code, len(lines), len(mine), len(other), [o[:40] for o in other[:3]])


def main():
    if os.name == "nt":   # said, counted as not run (exit 77), never as ok
        print("NOT RUN (Windows) sdk_stage_attack_test.py: sdk_stage.sh is a bash script for the Linux runner (sudo, systemd-run, pgrep, pkill); there is no bash of its own on Windows (bash.exe is WSL's)")
        return 77
    need_bash = subprocess.run(["bash", "-n", STAGE], capture_output=True)
    print("bash -n sdk_stage.sh: exit %d" % need_bash.returncode)
    for fn in (test_what_the_sdk_prints_in_ask_does_not_reach_the_log,
               test_unit_a_cannot_reach_the_runners_own_address_or_its_network,
               test_units_cannot_write_the_tool_cache_or_the_runners_home,
               test_unit_b_reaches_no_socket_of_a_root_daemon_that_goes_out_to_the_network,
               test_what_prepare_shows_holds_no_runner_command):
        test(fn)
    print("%d tests: %d NG (hole open), %d ok (closed), %d SETUP" % (len(RESULTS), RESULTS.count("NG"), RESULTS.count("ok"), RESULTS.count("SETUP")))
    return 1 if RESULTS.count("NG") or RESULTS.count("SETUP") else 0


if __name__ == "__main__":
    sys.exit(main())
