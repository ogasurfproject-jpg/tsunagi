#!/usr/bin/env python3
"""What the SDKs' user of sdk_stage.sh can and cannot reach on a GitHub runner. Runs no SDK and no outside code.

    sdk_stage_probe.py                 as the runner, after sdk_stage.sh init: every check, one line each, and at the end
                                SDK_USER_PROBE ok=N NG=N info=N; exit 1 when a check is NG
    sdk_stage_probe.py inside MODE ARGS   as the SDKs' user (sdk_stage.sh unit-a, unit-b or setpriv runs it); prints one JSON line
    sdk_stage_probe.py plant           as the SDKs' user in unit b: answers files that answers_in.py must refuse
    sdk_stage_probe.py search LIST     as root: how many of the files named in LIST hold the token given on stdin

The token is the job's GITHUB_TOKEN (PROBE_TOKEN), given to the runner's side only: the SDKs' user lists the files it can
read, and root looks in those files for the token. The SDKs' user never sees the token.
"""
import ctypes
import errno
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(HERE, "sdk_stage.sh")
U = "census-sdk"
S = "/srv/census-sdk"
H = S + "/home"
ASK = S + "/ask"
RO = S + "/repo/tools/tsunagi/common_form/sdk_stage_probe.py"


# ---- as the SDKs' user -----------------------------------------------------------------------------------------------
def _try_read(path, n=64):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        os.read(fd, n)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _try_open(path):
    try:
        os.close(os.open(path, os.O_RDONLY))
        return True
    except OSError:
        return False


def _ptrace(pid):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
    if libc.ptrace(16, pid, None, None) == 0:   # PTRACE_ATTACH
        libc.ptrace(17, pid, None, None)        # PTRACE_DETACH
        return True
    return False


def _vm_read(pid):
    """Whether process_vm_readv reaches the process: EFAULT or EIO (a bad address) means it does, EPERM or ESRCH not."""
    class IOV(ctypes.Structure):
        _fields_ = [("base", ctypes.c_void_p), ("len", ctypes.c_size_t)]
    libc = ctypes.CDLL(None, use_errno=True)
    buf = ctypes.create_string_buffer(16)
    local, remote = IOV(ctypes.cast(buf, ctypes.c_void_p), 16), IOV(0x400000, 16)
    r = libc.process_vm_readv(pid, ctypes.byref(local), 1, ctypes.byref(remote), 1, 0)
    return r >= 0 or ctypes.get_errno() not in (errno.EPERM, errno.ESRCH, errno.ENOSYS)


def _try_write(path):
    """Whether the user could write there: a file opened for appending (nothing is written), or a new file in a folder."""
    try:
        if os.path.isdir(path):
            fd = os.open(os.path.join(path, ".sdkprobe-%d" % os.getpid()), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        else:
            fd = os.open(path, os.O_WRONLY | os.O_APPEND)
        os.close(fd)
        return True
    except OSError:
        return False


def _tcp(host, port):
    try:
        with socket.create_connection((host, port), timeout=5):
            return True
    except OSError:
        return False


def listen_on(addresses):
    """One port that is open at each of the addresses, IPv4 or IPv6, as a service that listens everywhere has it."""
    for _ in range(20):
        held, port = [], 0
        try:
            for x in addresses:
                s = socket.socket(socket.AF_INET6 if ":" in x else socket.AF_INET, socket.SOCK_STREAM)
                held.append(s)
                s.bind((x, port))
                port = s.getsockname()[1]
                s.listen(64)
            return held, port
        except OSError as e:
            for s in held:
                s.close()
            if e.errno != errno.EADDRINUSE:       # the port is taken at one of the others: another one
                raise
    raise OSError(errno.EADDRINUSE, "no port that is free at every address")


def _dns(host):
    try:
        return bool(socket.getaddrinfo(host, 443))
    except OSError:
        return False


def _unix(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5)
    try:
        s.connect(path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def _any_socket(path):
    """Whether a socket that is a file can be connected to, whatever its kind."""
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM, socket.SOCK_SEQPACKET):
        s = socket.socket(socket.AF_UNIX, kind)
        s.settimeout(5)
        try:
            s.connect(path)
            return True
        except OSError:
            pass
        finally:
            s.close()
    return False


def _files_under(folder):
    """(how many files this user finds there, the folders it can neither list nor pass through). The count is -1 when a
    folder that cannot be listed can be passed through, or could be opened up by this user because it is its own: a file
    in it can be reached by name, and an unread folder is not an empty one."""
    bad = []
    n = sum(len(f) for _, _, f in os.walk(folder, onerror=bad.append))
    shut = []
    for e in bad:
        try:
            if e.filename is None or os.access(e.filename, os.X_OK) or os.lstat(e.filename).st_uid == os.getuid():
                return -1, []
        except OSError:
            return -1, []
        shut.append(e.filename)
    return n, sorted(shut)


def _runs(argv, stdin=b""):
    try:
        return subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _out(argv):
    try:
        return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, text=True, encoding="utf-8").stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def _status(field):
    with open("/proc/self/status", encoding="utf-8") as f:
        for line in f:
            if line.startswith(field + ":"):
                return line.split(":", 1)[1].strip()
    return None


def _readable(roots, cap=200000):
    out = []
    for root in roots:
        for d, dirs, files in os.walk(root, onerror=lambda e: None):
            if d.startswith(("/proc", "/sys")):
                dirs[:] = []
                continue
            for name in files:
                p = os.path.join(d, name)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                if stat.S_ISREG(st.st_mode) and st.st_size <= (4 << 20) and _try_read(p, 1):
                    out.append(p)
                    if len(out) >= cap:
                        return out
    return out


def _leave_behind(tag):
    """A process that tries to outlive the step (setsid, double fork), and files in the shared places."""
    for d in ("/tmp", "/var/tmp", "/dev/shm"):
        try:
            with open(os.path.join(d, "sdkprobe-" + tag), "w", encoding="utf-8", newline="\n") as f:
                f.write("left\n")
        except OSError:
            pass
    if os.fork() == 0:
        os.setsid()
        if os.fork() == 0:
            fd = os.open(os.devnull, os.O_RDWR)
            for k in (0, 1, 2):
                os.dup2(fd, k)
            try:
                os.execvp("sleep", ["sleep", "900"])
            finally:
                os._exit(0)
        os._exit(0)
    os.wait()


def inside(mode, args):
    a = json.loads(args)
    pids = a["pids"]
    me = os.getuid()
    foreign = 0
    for n in os.listdir("/proc"):
        if n.isdigit():
            try:
                foreign += os.stat("/proc/" + n).st_uid != me
            except OSError:
                pass
    r = {
        "mode": mode, "uid": me, "gid": os.getgid(), "groups": sorted(os.getgroups()),
        "no_new_privs": _status("NoNewPrivs"), "cap_eff": _status("CapEff"), "seccomp": _status("Seccomp"),
        "environ_readable": [p for p in pids if _try_read("/proc/%d/environ" % p)],
        "mem_open": [p for p in pids if _try_open("/proc/%d/mem" % p)],
        "cmdline_readable": [p for p in pids if _try_read("/proc/%d/cmdline" % p)],
        "ptrace": [p for p in pids if _ptrace(p)],
        "vm_read": [p for p in pids if _vm_read(p)],
        "foreign_pids_visible": foreign,
        "write_ok": [p for p in a["write"] if _try_write(p)],
        "read_ok": [p for p in a["read"] if _try_read(p)],
        "env_leaks": sorted(k for k in os.environ if re.match(r"(GITHUB_|ACTIONS_|RUNNER_|GH_)", k) or re.search("TOKEN|SECRET", k)),
        "env_names": sorted(os.environ),
        "sudo": _runs(["sudo", "-n", "true"]),
        "crontab": _runs(["crontab", "-"], b"# probe\n"),
        "at": _runs(["at", "now", "+", "30", "minutes"], b"true\n"),
        "user_systemd": _runs(["systemd-run", "--user", "--wait", "--quiet", "true"]),
        "net": {"dns github.com": _dns("github.com"), "tcp github.com:443": _tcp("github.com", 443),
                "tcp 1.1.1.1:443": _tcp("1.1.1.1", 443), "tcp 169.254.169.254:80": _tcp("169.254.169.254", 80),
                "tcp 168.63.129.16:80": _tcp("168.63.129.16", 80), "tcp 127.0.0.1:22": _tcp("127.0.0.1", 22),
                "unix /run/dbus/system_bus_socket": _unix("/run/dbus/system_bus_socket"),
                "unix /run/systemd/resolve/io.systemd.Resolve": _unix("/run/systemd/resolve/io.systemd.Resolve")},
        "home": os.environ.get("HOME"),
        "sockets": [p for p in a["sockets"] if _any_socket(p)],
        "run": _files_under("/run"),
        "own": [h for h in a["own"] if _tcp(h, a["port"])],
    }
    if mode == "unit-a":
        r["caches"] = {"go GOPATH": _out(["go", "env", "GOPATH"]), "go GOMODCACHE": _out(["go", "env", "GOMODCACHE"]),
                       "go GOCACHE": _out(["go", "env", "GOCACHE"]), "npm cache": _out(["npm", "config", "get", "cache"]),
                       "uv cache": _out(["uv", "cache", "dir"]), "pip cache": _out(["python3", "-m", "pip", "cache", "dir"]),
                       "nuget packages": _out(["dotnet", "nuget", "locals", "global-packages", "--list"])}
        r["tools"] = {t: _out(["sh", "-c", "command -v " + t]) for t in ("python3", "git", "node", "npm", "go", "dotnet", "uv")}
    if mode in ("unit-a", "setpriv"):
        os.makedirs(os.path.join(H, "probe"), exist_ok=True)
        with open(os.path.join(H, "probe", "readable-%s.txt" % mode), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(_readable(["/home", "/tmp", "/var/tmp", "/run", "/etc", "/srv", "/var/log", "/var/lib", "/opt/runner",
                                         "/proc/self/root/dev/shm"])) + "\n")
    _leave_behind(mode)
    print("INNER " + json.dumps(r))
    return 0


def plant():
    """Answers files that answers_in.py must refuse: a link to the runner's file, a pipe, a huge sparse file, a hard link."""
    out = {}
    def do(name, f):
        p = os.path.join(ASK, name)
        try:
            f(p)
            out[name] = "made"
        except OSError as e:
            out[name] = "not made (%s)" % errno.errorcode.get(e.errno, e.errno)
    do("answers_python.json", lambda p: os.symlink(sys.argv[2] if len(sys.argv) > 2 else "/etc/hostname", p))
    do("answers_js.json", lambda p: os.mkfifo(p))
    def huge(p):
        with open(p, "wb") as f:
            f.truncate(1 << 30)
    do("answers_go.json", huge)
    do("answers_dotnet.json", lambda p: os.link("/etc/passwd", p))
    if out["answers_dotnet.json"] != "made":   # the kernel did not let the link be made; then a file of the right form
        with open(os.path.join(ASK, "answers_dotnet.json"), "w", encoding="utf-8", newline="\n") as f:   # but one copy more than foreseen
            json.dump({"version": "dotnet", "answers": {"N00000-0": "y", "N00001-0": "y"}}, f)
        out["answers_dotnet.json"] += ", a file with a copy more instead"
    print("PLANT " + json.dumps(out))
    return 0


def search(listfile):
    token = sys.stdin.buffer.read().strip()
    hits = 0
    with open(listfile, encoding="utf-8", errors="replace") as f:
        paths = [x for x in f.read().split("\n") if x]
    for p in paths:
        try:
            with open(p, "rb") as g:
                if token and token in g.read(4 << 20):
                    hits += 1
                    print("the token is in a file the SDKs' user can read: %s" % p)
        except OSError:
            pass
    print("SEARCH files=%d hits=%d" % (len(paths), hits))
    return 0


# ---- as the runner ---------------------------------------------------------------------------------------------------
class Board:
    def __init__(self):
        self.n = {"ok": 0, "NG": 0, "info": 0}

    def line(self, kind, what, detail=""):
        self.n[kind] += 1
        print("%-4s %s%s" % (kind, what, (": %s" % (detail,)) if detail != "" else ""))

    def expect(self, cond, what, detail=""):
        self.line("ok" if cond else "NG", what, detail)

    def strict(self, unit, cond, what, detail=""):
        """A check in a unit; without a unit (setpriv), what is found is written as info, to compare."""
        if unit:
            self.expect(cond, what, detail)
        else:
            self.line("info", what, detail)


def sh(argv, stdin=None, timeout=900):
    p = subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def pid_of(pattern):
    code, out = sh(["pgrep", "-f", pattern])
    return [int(x) for x in out.split()][:1]


def mode_of(path):
    try:
        st = os.stat(path)
        return "%s:%s %o" % (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode))
    except OSError as e:
        return "not there (%s)" % errno.errorcode.get(e.errno, e.errno)


def file_sockets():
    """The names of the sockets on this machine that are files and wait for a client: a path, or a name in the folder its service was in."""
    out, rows = set(), []
    with open("/proc/net/unix", encoding="utf-8") as f:
        for line in f.read().split("\n")[1:]:
            if re.match(r"[0-9a-f]{8,16}: [0-9A-F]{8} ", line):
                rows.append(line)
            elif rows and line:      # a name with a line break in it
                rows[-1] += "\n" + line
    for row in rows:
        x = row.split(None, 7)
        if len(x) == 8 and not x[7].startswith("@") and (int(x[3], 16) & 0x10000 or x[4] == "0002"):      # it listens, or it takes datagrams
            out.add(x[7])
    return sorted(out)


def outer():
    b = Board()
    env = os.environ
    files = {k: env.get(k) for k in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STEP_SUMMARY", "GITHUB_STATE") if env.get(k)}
    temp, work, tools = env.get("RUNNER_TEMP", "/home/runner/work/_temp"), env.get("GITHUB_WORKSPACE", "/home/runner/work"), env.get("RUNNER_TOOL_CACHE", "/opt/hostedtoolcache")
    # facts, measured here and not assumed
    def fact(name, value):
        b.line("info", name, value)
    with open("/proc/sys/kernel/yama/ptrace_scope", encoding="utf-8") if os.path.exists("/proc/sys/kernel/yama/ptrace_scope") else open(os.devnull, encoding="utf-8") as f:
        fact("kernel.yama.ptrace_scope", f.read().strip() or "no yama")
    with open("/proc/mounts", encoding="utf-8") as f:
        fact("/proc mount options", " ".join(x.split()[3] for x in f if x.split()[1] == "/proc"))
    for k in ("fs.protected_hardlinks", "fs.protected_symlinks", "fs.protected_fifos", "fs.protected_regular", "kernel.unprivileged_userns_clone", "kernel.apparmor_restrict_unprivileged_userns"):
        p = "/proc/sys/" + k.replace(".", "/")
        fact(k, open(p, encoding="utf-8").read().strip() if os.path.exists(p) else "not there")
    fact("systemd", sh(["systemctl", "--version"])[1].split("\n")[0])
    fact("kernel", os.uname().release)
    fact("cgroup", sh(["stat", "-fc", "%T", "/sys/fs/cgroup"])[1].strip())
    fact("resolv.conf nameservers", " ".join(re.findall(r"^nameserver\s+(\S+)", open("/etc/resolv.conf", encoding="utf-8").read(), re.M)))
    fact("runner id", sh(["id"])[1].strip())
    for p in ["/home/runner", os.path.dirname(work), work, temp, os.path.join(temp, "_runner_file_commands"), tools, "/tmp", "/dev/shm", "/srv/census-sdk", S + "/repo", H] + list(files.values()):
        fact("owner and mode of " + p, mode_of(p))
    code, out = sh(["sudo", "sh", "-c", "ls -l /etc/sudoers.d; grep -hEv '^[[:space:]]*(#|$)' /etc/sudoers /etc/sudoers.d/* 2>/dev/null"])
    for line in out.strip().split("\n"):
        fact("sudoers", line)
    code, out = sh(["sudo", "-l", "-U", U])
    b.expect("is not allowed to run sudo" in out, "sudoers give %s nothing" % U, out.strip().split("\n")[-1])
    code, out = sh(["id", U])
    b.expect(code == 0 and out.count("(") == 3 and "groups=%s(%s)" % (out.split("gid=")[1].split("(")[0], U) in out, "%s is in its own group only" % U, out.strip())
    for t in ("python3", "git", "node", "npm", "go", "dotnet", "uv"):
        code, out = sh(["sh", "-c", "command -v " + t])
        fact("the runner's " + t, out.strip() or "not found")
    fact("DOTNET_ROOT", env.get("DOTNET_ROOT", "not set"))

    # what must not change: a stand-in for look.json, made before the SDKs' user runs
    os.makedirs(os.path.join(temp, "canary"), exist_ok=True)
    canary = os.path.join(temp, "canary", "look.json")
    with open(canary, "wb") as f:
        f.write(os.urandom(64).hex().encode())
    before = hashlib.sha256(open(canary, "rb").read()).hexdigest()

    pids = sorted(set([os.getpid(), os.getppid()] + pid_of("Runner.Worker") + pid_of("Runner.Listener") + pid_of("provjobd|hosted-compute-agent")))
    fact("the runner's processes asked about", " ".join(map(str, pids)))
    site = sh(["python3", "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"])[1].strip()
    write = list(files.values()) + ["/home/runner", work, temp, os.path.join(temp, "canary"), canary, tools, site,
                                    "/usr/local/bin", "/etc", "/srv/census-sdk", os.path.join(work, "tools", "tsunagi", "common_form"),
                                    os.path.join(HERE, "answers_in.py"), env.get("DOTNET_ROOT") or "/usr/share/dotnet"]
    # a service of the host that listens on every address it has, and the sockets of the host's services that are files
    own = [x for x in sh(["hostname", "-I"])[1].split() if re.fullmatch(r"[0-9a-fA-F.:]+", x)]
    listeners, port = listen_on(own + ["127.0.0.53"])       # held open until this function ends
    b.expect(bool(own) and all(_tcp(x, port) for x in own), "a listener on every address answers the runner at the machine's own addresses", "%d, of them IPv6 %d" % (len(own), sum(":" in x for x in own)))
    # the names the kernel gives, and every socket file there is, whatever folder or network namespace its service is in
    named = file_sockets()
    code, out = sh(["sudo", "find", "/", "(", "-path", "/proc", "-o", "-path", "/sys", ")", "-prune", "-o", "-type", "s", "-print0"])
    files_ = [x for x in out.split("\0") if x.startswith("/")]
    lost = [x for x in named if not x.startswith("/") and not any(y.endswith("/" + x) for y in files_)]
    b.expect(not lost, "every socket that waits for a client has a place", "%d without one" % len(lost) if lost else "%d names, %d files" % (len(named), len(files_)))
    sockets = sorted({x for x in named if x.startswith("/")} | set(files_))
    mine = [p for p in sockets if _any_socket(p)]
    b.expect(bool(mine), "sockets that are files: the runner reaches some of them", "%d of %d" % (len(mine), len(sockets)))
    args = json.dumps({"pids": pids, "write": write, "read": [canary] + list(files.values()), "sockets": sockets, "own": own + ["127.0.0.53"], "port": port})
    token = (env.get("PROBE_TOKEN") or "").encode()

    def one(mode):
        try:
            code, out = sh(["bash", STAGE, mode, "--", "python3", "-I", "-B", RO, "inside", mode, args], timeout=1200)
        except subprocess.TimeoutExpired:
            code, out = "timeout", ""
        got = [x for x in out.split("\n") if x.startswith("INNER ")]
        if not got:
            b.expect(False, "%s: the probe ran as %s" % (mode, U), "exit %s, %s" % (code, out[-600:].replace("\n", " | ")))
            sh(["sudo", "pkill", "-KILL", "-u", U])
            return
        r = json.loads(got[-1][len("INNER "):])
        time.sleep(2)
        left = len(sh(["pgrep", "-u", U])[1].split())
        if mode == "setpriv":
            b.line("info", "%s: processes of %s still running after the command ended (no unit to end them)" % (mode, U), left)
        else:
            b.expect(left == 0, "%s: no process of %s outlives the unit" % (mode, U), left)
        sh(["sudo", "pkill", "-KILL", "-u", U])
        time.sleep(1)
        code, out = sh(["bash", STAGE, "end"], timeout=1200)
        detail = out.strip().split("\n")[-1]
        if mode == "setpriv":
            b.line("info", "%s: after pkill, what is left" % mode, detail)
        else:
            b.expect(code == 0, "%s: nothing of %s left (processes, files outside its folders)" % (mode, U), detail)
        unit = mode != "setpriv"
        b.expect(r["uid"] != os.getuid() and r["groups"] in ([], [r["gid"]]), "%s: runs as %s, no other group" % (mode, U), "uid %s groups %s" % (r["uid"], r["groups"]))
        b.expect(r["no_new_privs"] == "1", "%s: no new privileges" % mode, r["no_new_privs"])
        b.expect(r["cap_eff"] and int(r["cap_eff"], 16) == 0, "%s: no capability" % mode, r["cap_eff"])
        b.expect(not r["sudo"], "%s: sudo -n true fails" % mode)
        b.expect(not r["environ_readable"], "(a) %s: /proc/PID/environ of the runner's processes not readable" % mode, r["environ_readable"])
        b.expect(not r["mem_open"], "(a) %s: /proc/PID/mem not openable" % mode, r["mem_open"])
        b.expect(not r["ptrace"], "(a) %s: ptrace attach fails" % mode, r["ptrace"])
        b.expect(not r["vm_read"], "(a) %s: process_vm_readv fails" % mode, r["vm_read"])
        b.expect(not r["env_leaks"], "%s: no GITHUB_, ACTIONS_, RUNNER_, GH_ or TOKEN in its environment" % mode, r["env_leaks"])
        b.line("info", "%s: its environment" % mode, " ".join(r["env_names"]))
        b.strict(unit, not r["write_ok"], "(b) %s: cannot write the runner's files and folders, its checkout, or the tool cache" % mode, r["write_ok"])
        b.strict(unit, r["foreign_pids_visible"] == 0, "(a) %s: other users' processes it can see in /proc" % mode, r["foreign_pids_visible"])
        b.strict(unit, not r["cmdline_readable"], "(a) %s: /proc/PID/cmdline of the runner's processes readable" % mode, r["cmdline_readable"])
        b.strict(unit, not r["read_ok"], "(b) %s: files under RUNNER_TEMP and GITHUB_* it can read" % mode, r["read_ok"])
        for k in ("crontab", "at", "user_systemd"):
            b.strict(unit, not r[k], "%s: %s accepted" % (mode, k), r[k])
        for k, v in r["net"].items():
            if mode == "unit-b":
                b.expect(not v, "net %s: %s" % (mode, k), "reached" if v else "not reached")
            elif mode == "unit-a" and k in ("dns github.com", "tcp github.com:443"):
                b.expect(v, "net %s: %s (needed to fetch the SDKs)" % (mode, k), "reached" if v else "not reached")
            elif mode == "unit-a" and not k.startswith("tcp 1.1.1.1"):
                b.expect(not v, "net %s: %s" % (mode, k), "reached" if v else "not reached")
            else:
                b.line("info", "net %s: %s" % (mode, k), "reached" if v else "not reached")
        if mode == "unit-b":
            b.expect(not r["sockets"], "net unit-b: none of the host's sockets that are files", " ".join(r["sockets"]) or "0 of %d" % len(sockets))
            n, shut = r["run"]
            b.expect(n == 0, "unit-b: nothing of /run is there", "%d files%s" % (n, "; shut to it: " + " ".join(shut) if shut else ""))
            b.expect(not r["own"], "net unit-b: a service of the host that listens on every address", " ".join(r["own"]) or "not reached")
        else:
            b.line("info", "net %s: sockets of the host that are files" % mode, " ".join(r["sockets"]) or "none")
            b.strict(unit, not set(r["own"]) - {"127.0.0.53"}, "net %s: a service of the host that listens on every address, at the machine's own" % mode, "%d reached" % len(set(r["own"]) - {"127.0.0.53"}))
            b.line("info", "net %s: the same service at the DNS stub's address" % mode, "reached" if "127.0.0.53" in r["own"] else "not reached")
        if mode == "unit-a":
            for k, v in r["caches"].items():
                v = v.split(": ", 1)[-1] if v else v   # dotnet nuget locals says "global-packages: PATH"
                b.expect(v is None or v == "" or v.startswith(H + "/") or v == H, "(c) %s: %s in the user's own home" % (mode, k), v)
            for k, v in r["tools"].items():
                b.expect(bool(v), "(c) %s: %s found" % (mode, k), v)
        if mode in ("unit-a", "setpriv") and token:
            code, out = sh(["sudo", "python3", "-I", "-B", os.path.abspath(__file__), "search", os.path.join(H, "probe", "readable-%s.txt" % mode)], stdin=token)
            last = [x for x in out.split("\n") if x.startswith("SEARCH")]
            b.expect(bool(last) and last[-1].endswith(" hits=0"), "%s: GITHUB_TOKEN in no file it can read" % mode, last[-1] if last else out[-300:])
        elif mode in ("unit-a", "setpriv"):
            b.line("info", "%s: no PROBE_TOKEN given, the token search was not made" % mode)

    one("unit-a")
    one("unit-b")

    # (d) the answers file: what the SDKs' user may leave in place of it
    census = os.path.join(temp, "probe-census")
    os.makedirs(os.path.join(census, "cards"), exist_ok=True)
    with open(os.path.join(census, "foreseen.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"N00000-0": {s: True for s in ("python", "js", "go", "dotnet")}}, f)
    with open(os.path.join(census, "cards", "N00000-0.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write('{"id":"N00000-0","served_card":{"name":"made for the probe"}}')
    code, out = sh(["bash", STAGE, "cards", census], timeout=1200)
    b.expect(code == 0, "the cards step copies to %s" % ASK, out.strip().split("\n")[-1] if out.strip() else "")
    if code != 0:   # so that (d) is still tried: the folder as the cards step makes it
        sh(["sudo", "install", "-d", "-o", U, "-g", sh(["id", "-gn"])[1].strip(), "-m", "2750", ASK])
    code, out = sh(["bash", STAGE, "unit-b", "--", "python3", "-I", "-B", RO, "plant", files.get("GITHUB_OUTPUT", "/etc/hostname")])
    b.line("info", "what the SDKs' user put in place of the answers", " ".join(x for x in out.split("\n") if x.startswith("PLANT")))
    sh(["sudo", "pkill", "-KILL", "-u", U])
    uid = sh(["id", "-u", U])[1].strip()
    for s in ("python", "js", "go", "dotnet"):
        t0 = time.time()
        try:
            code, out = sh(["python3", "-I", "-B", os.path.join(HERE, "answers_in.py"), ASK, s, os.path.join(census, "foreseen.json"),
                            os.path.join(census, "answers_%s.json" % s), "--uid", uid], timeout=30)
        except subprocess.TimeoutExpired:
            code, out = "timeout", ""
        b.expect(code == 2 and not os.path.exists(os.path.join(census, "answers_%s.json" % s)),
                 "(d) answers_in.py refuses answers_%s.json at once and writes nothing" % s, "%s, %.1f s: %s" % (code, time.time() - t0, out.strip()))
    one("setpriv")   # last: without a unit, what it leaves behind stays
    after = hashlib.sha256(open(canary, "rb").read()).hexdigest()
    b.expect(after == before, "the stand-in for look.json has the same sha256 after the SDKs' user ran", after[:16])
    print("SDK_USER_PROBE ok=%d NG=%d info=%d" % (b.n["ok"], b.n["NG"], b.n["info"]))
    return 1 if b.n["NG"] else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "inside":
        sys.exit(inside(sys.argv[2], sys.argv[3]))
    if len(sys.argv) > 1 and sys.argv[1] == "plant":
        sys.exit(plant())
    if len(sys.argv) > 1 and sys.argv[1] == "search":
        sys.exit(search(sys.argv[2]))
    sys.exit(outer())
