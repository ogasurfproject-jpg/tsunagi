#!/usr/bin/env bash
# The four SDKs' code, run as a user of its own that has no sudo, cannot see the runner's processes, home or files, and
# cannot outlive its step. Used by .github/workflows/tsunagi-card-census.yml and measured by sdk_stage_probe.py
# (.github/workflows/tsunagi-sdk-user.yml).
#
#   sdk_stage.sh init                       the user, its folders, and its own copy of this checkout (no .git)
#   sdk_stage.sh prepare VERSION CENSUS     the SDK fetched and set up as that user, with the network, before any card is
#                                           where that user can read it (CENSUS: the census folder, for not_counted.json)
#   sdk_stage.sh cards CENSUS               foreseen.json and cards/ copied where that user can read them
#   sdk_stage.sh ask VERSION CENSUS         census.py ask as that user, with no network; then answers_in.py takes the
#                                           answers into CENSUS/answers_VERSION.json, or refuses them
#   sdk_stage.sh end                        every process of that user ended; exit 1 when one was still there, or when a
#                                           file of that user is anywhere but its own folders
#   sdk_stage.sh unit-a|unit-b -- CMD...    CMD as that user in the unit of prepare (a) or of ask (b); for the probe
#   sdk_stage.sh setpriv -- CMD...          CMD as that user with setpriv only, no unit; for the probe, to compare
#
# Each run is a transient systemd service (systemd-run): its own cgroup, so every process it started ends with it; /home,
# /root and /run/user out of sight; the file system read-only but for its own folders; its own /tmp and /dev; only its
# own processes in /proc; no new privileges, no capability, no set-uid; an environment of named variables only. In ask
# (unit b) it has no network at all, and nothing of /run, where the sockets of the host's services are files: some of
# them fetch what a client asks for. In prepare (unit a) it has the network but no address that is not a public one, so
# not the host's own services, except at the DNS stub's address, and no card is there yet. What the SDKs print in ask is
# not shown, not even how much it was: a card holds names, and the log of a public repository is public. The counts in
# the log are those of the answers that answers_in.py took, and the next line comes at a full step of GRID seconds, so
# that the time an SDK takes is not a number of its choosing in the log either. What it leaves behind is counted, not named.
set -euo pipefail

U=census-sdk
S=/srv/census-sdk
REPO=$S/repo
H=$S/home
IMPL=$S/impl
ASK=$S/ask
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SDKS="python js go dotnet"
GRID=${SDK_ASK_GRID:-120}

die() { echo "::error::$*" >&2; exit 1; }

is_sdk() { case " $SDKS " in *" $1 "*) return 0;; esac; return 1; }

not_counted() { [ -e "$1/not_counted.json" ]; }

# PATH for the user: the folders the runner's own tools are in, none under /home or /root, then the system's.
sdk_path() {
  local out="" t p d
  for t in python3 git node npm npx go dotnet uv; do
    p=$(command -v "$t" 2>/dev/null) || continue
    d=$(dirname "$p")
    case "$d" in
      /home/*|/root/*|/run/user/*) echo "::warning::$t is in $d, which the SDKs' user cannot see; it is left out" >&2; continue;;
    esac
    case ":$out:" in *":$d:"*) ;; *) out="$out:$d";; esac
  done
  printf '%s' "${out#:}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
}

# The environment: named variables only, never GITHUB_*, ACTIONS_*, RUNNER_* or a token.
sdk_env() {
  local n v
  ENVS=(-E "PATH=$(sdk_path)" -E "HOME=$H" -E "TMPDIR=/tmp" -E "LANG=C.UTF-8" -E "LC_ALL=C.UTF-8")
  for n in DOTNET_ROOT GOROOT GOTOOLCHAIN GOPROXY GOSUMDB GOFLAGS DOTNET_NOLOGO DOTNET_CLI_TELEMETRY_OPTOUT \
           DOTNET_SKIP_FIRST_TIME_EXPERIENCE NUGET_XMLDOC_MODE pythonLocation; do
    v=${!n-}
    [ -n "$v" ] || continue
    case "$v" in /home/*|/root/*) echo "::warning::$n is under /home or /root; it is left out" >&2; continue;; esac
    ENVS+=(-E "$n=$v")
  done
}

# The properties both units share.
COMMON=(
  --quiet --wait --pipe --collect --service-type=exec
  --uid="$U" --gid="$U" --working-directory="$H"
  -p NoNewPrivileges=yes -p RestrictSUIDSGID=yes -p "CapabilityBoundingSet=" -p "AmbientCapabilities="
  -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes -p PrivateDevices=yes -p PrivateIPC=yes
  -p ProtectProc=invisible -p ProtectKernelTunables=yes -p ProtectKernelModules=yes -p ProtectKernelLogs=yes
  -p ProtectControlGroups=yes -p ProtectClock=yes -p ProtectHostname=yes -p RestrictNamespaces=yes
  -p LockPersonality=yes -p RestrictRealtime=yes -p UMask=0027
  -p "SystemCallFilter=~@mount @module @reboot @swap @raw-io @clock @cpu-emulation @obsolete @debug"
  -p SystemCallErrorNumber=EPERM
  -p "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK"
  -p "InaccessiblePaths=-/run/dbus -/var/run/dbus -/run/systemd/resolve/io.systemd.Resolve -/run/systemd/resolve/io.systemd.Resolve.Monitor -/run/docker.sock -/var/run/docker.sock -/run/containerd -/var/lib/docker"
  -p "TemporaryFileSystem=/dev/shm:size=512M,mode=1777"   # PrivateDevices leaves the shared /dev/shm in place
  -p KillMode=control-group -p TimeoutStopSec=10
)

nameservers() { awk '$1 == "nameserver" { printf "%s ", $2 }' /etc/resolv.conf; }

# The command's program as an absolute path, found on the runner's PATH: systemd would otherwise look in its own fixed
# path and take the system's python3, not the one setup-python put in the tool cache.
exe() {
  local p
  p=$(command -v "$1") || die "not found: $1"
  case "$p" in /*) printf '%s' "$p";; *) die "not a program: $1";; esac
}

unit() {   # unit a|b TIMEOUT -- CMD...
  local kind=$1 secs=$2; shift 3
  local props=("${COMMON[@]}" -p "RuntimeMaxSec=$secs") prog
  prog=$(exe "$1"); shift
  sdk_env
  if [ "$kind" = a ]; then
    props+=(-p "ReadWritePaths=$H $IMPL $REPO" -p "InaccessiblePaths=-$ASK"
            -p "IPAddressDeny=127.0.0.0/8 ::1/128 169.254.0.0/16 fe80::/10 224.0.0.0/4 ff00::/8 168.63.129.16/32 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 fc00::/7 $(hostname -I 2>/dev/null || true)")   # the last are the machine's own; systemd-run takes the names localhost and link-local only one at a time
    local ns; ns=$(nameservers)
    [ -z "$ns" ] || props+=(-p "IPAddressAllow=$ns")
  else
    props+=(-p "ReadWritePaths=$H $IMPL $REPO -$ASK" -p PrivateNetwork=yes -p IPAddressDeny=any
            -p "TemporaryFileSystem=/run:ro,mode=0755" -E UV_OFFLINE=1)
  fi
  sudo systemd-run "${props[@]}" "${ENVS[@]}" -- "$prog" "$@"
}

# What the SDKs print, shown only without the runner's commands in it: no line may start a workflow command, and the
# runner stops reading commands until a token only this script knows.
shown() {
  local stop
  stop=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  echo "::stop-commands::$stop"
  LC_ALL=C tr -cd '\11\12\40-\176' | sed -e 's/##\[/# #[/g' -e 's/^/  sdk| /' | { head -c 200000; cat > /dev/null; } || true      # the rest is read and dropped: a full pipe would end the setup
  echo
  echo "::$stop::"
}

files_left() {   # the files of the user outside its folders
  local m
  for m in / /tmp /var/tmp /dev/shm /dev/mqueue /run /run/lock /mnt; do
    [ -d "$m" ] || continue
    sudo find "$m" -xdev \( -path /proc -o -path "$S" -o -path /sys \) -prune -o -user "$U" -print 2>/dev/null
  done | sort -u
}

leftovers() {   # processes of the user, and files of the user outside its folders
  echo "processes=$(pgrep -u "$U" 2>/dev/null | wc -l | tr -d ' ') files=$(files_left | wc -l | tr -d ' ')"
}

cmd=${1:-}
shift || true
case "$cmd" in
  init)
    getent passwd "$U" > /dev/null && die "the user $U is already there; it must be made new for this job"
    sudo useradd --system --user-group --no-create-home --home-dir "$H" --shell /usr/sbin/nologin "$U"
    sudo passwd -l "$U" > /dev/null
    printf '%s\n' "$U" | sudo tee -a /etc/cron.deny /etc/at.deny > /dev/null
    sudo install -d -o root -g root -m 0755 "$S"
    sudo install -d -o "$U" -g "$U" -m 0700 "$H" "$IMPL" "$REPO"
    # The user's own copy, which it may write: dotnet build writes obj/ beside the adapter's .csproj. Nothing the runner
    # runs is read from it; the runner trusts nothing of the user's but the answers file, after answers_in.py.
    tar -C "${GITHUB_WORKSPACE:?}" --exclude=./.git -cf - . | sudo tar -C "$REPO" --no-same-owner --no-same-permissions -xf -
    sudo chown -R "$U:$U" "$REPO"
    sudo chmod -R u=rwX,go= "$REPO"
    id "$U"
    l=$(sudo -l -U "$U" 2>&1 || true)
    if grep -q "is not allowed to run sudo" <<< "$l"; then echo "sudo for $U: none"; else die "$U may run sudo"; fi
    for g in sudo adm docker systemd-journal lxd; do
      if id -nG "$U" | tr ' ' '\n' | grep -qx "$g"; then die "$U is in the group $g"; fi
    done
    ;;
  prepare)
    v=$1; c=$2; is_sdk "$v" || die "not an SDK: $v"
    if not_counted "$c"; then echo "$v: not counted this week, not set up"; exit 0; fi
    [ ! -e "$ASK" ] || die "the cards are already where the SDKs' user can read them; prepare must come first"
    sudo install -d -o "$U" -g "$U" -m 0700 "$IMPL/$v"
    set +e
    unit a 2400 -- python3 -I -B "$REPO/tools/tsunagi/common_form/census.py" prepare "$v" "$IMPL/$v" 2>&1 | shown
    code=${PIPESTATUS[0]}
    set -e
    exit "$code"
    ;;
  cards)
    c=$1
    if not_counted "$c"; then echo "not counted this week: no card is copied"; exit 0; fi
    [ "$(leftovers)" = "processes=0 files=0" ] || die "the SDKs' user has something left before the cards: $(leftovers)"
    sudo install -d -o "$U" -g "$(id -gn)" -m 0750 "$ASK"
    sudo chmod 2750 "$ASK"   # what the user writes there gets the runner's group, so the runner can read it, and no one else
    sudo cp "$c/foreseen.json" "$ASK/foreseen.json"
    sudo cp -R "$c/cards" "$ASK/cards"
    sudo chown -R "$U:$U" "$ASK/foreseen.json" "$ASK/cards"
    sudo chmod -R u=rwX,go= "$ASK/foreseen.json" "$ASK/cards"
    echo "$(find "$c/cards" -type f | wc -l | tr -d ' ') copies where the SDKs' user can read them"
    ;;
  ask)
    v=$1; c=$2; is_sdk "$v" || die "not an SDK: $v"
    if not_counted "$c"; then echo "$v: not counted this week, not asked"; exit 0; fi
    t0=$(python3 -I -c 'import time; print(time.monotonic())')
    set +e
    unit b 2400 -- python3 -I -B "$REPO/tools/tsunagi/common_form/census.py" ask "$ASK" "$v" --impl "$IMPL/$v/sdk" > /dev/null 2>&1
    code=$?
    set -e
    python3 -I -c 'import sys, time; t0, grid = map(float, sys.argv[1:]); time.sleep(grid - (time.monotonic() - t0) % grid)' "$t0" "$GRID"
    sudo pkill -KILL -u "$U" 2>/dev/null || true
    [ "$(pgrep -u "$U" | wc -l | tr -d ' ')" = 0 ] || die "a process of the SDKs' user is still there"
    python3 -I -B "$HERE/answers_in.py" "$ASK" "$v" "$c/foreseen.json" "$c/answers_$v.json" --uid "$(id -u "$U")" || exit 1
    [ "$code" = 0 ] || die "$v: the unit did not end well; what it printed is not shown, it may hold what a card says"
    ;;
  end)
    sudo pkill -KILL -u "$U" 2>/dev/null || true
    sudo loginctl terminate-user "$U" 2>/dev/null || true
    l=$(leftovers)
    echo "left of the SDKs' user: $l"
    [ "$l" = "processes=0 files=0" ] || exit 1
    ;;
  unit-a|unit-b)
    [ "${1:-}" = "--" ] || die "usage: $cmd -- CMD..."
    unit "${cmd#unit-}" 600 "$@"
    ;;
  setpriv)
    [ "${1:-}" = "--" ] || die "usage: setpriv -- CMD..."
    shift
    sdk_env
    envs=()
    for ((i = 1; i < ${#ENVS[@]}; i += 2)); do envs+=("${ENVS[$i]}"); done
    prog=$(exe "$1"); shift
    sudo setpriv --reuid="$U" --regid="$U" --clear-groups --no-new-privs --inh-caps=-all --bounding-set=-all \
      env -i "${envs[@]}" "$prog" "$@"
    ;;
  *)
    die "usage: sdk_stage.sh init | prepare VERSION CENSUS | cards CENSUS | ask VERSION CENSUS | end | unit-a|unit-b|setpriv -- CMD..."
    ;;
esac
