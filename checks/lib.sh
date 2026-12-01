# Sourced by each check: . "$CHECKS/lib.sh". test_checks.py sets D (the
# project directory), OWNER (user or root: the owner of $D),
# CHECK_DIR (an empty work directory, removed after the check) and CHECKS
# (this directory). The check runs as the normal user in $D with the venv
# active. README.md in this directory has the rules.
set -u

# CHECK_TS (optional, a test runner can set it): a directory. Each output
# line of the check also goes to <dir>/<name>.ts with its time, after
# "=== start" and before "=== end" (the end of the output). A line
# "== <text>" starts a phase.
# The time stamp loop reads a FIFO and is no job of the check: a "wait" of
# the check does not wait for it (bash 5.2 waits for a process substitution).
if [ -n "${CHECK_TS:-}" ] && _ts=$(mktemp -u /tmp/check-ts.XXXXXX) && mkfifo "$_ts"; then
    (trap '' INT TERM HUP
        f=$CHECK_TS/$(basename "$0" .sh).ts
        printf '%s\t=== start\n' "$EPOCHREALTIME" > "$f"
        while IFS= read -r l || [ -n "$l" ]; do
            printf '%s\n' "$l"
            printf '%s\t%s\n' "$EPOCHREALTIME" "$l" >> "$f"
        done
        printf '%s\t=== end\n' "$EPOCHREALTIME" >> "$f") < "$_ts" &
    disown $!
    exec > "$_ts" 2>&1
    rm -f "$_ts"
fi

# root <command>: run a command as root with the venv first on PATH. A
# root-owned install runs as root in a login shell, which also puts
# /usr/local/bin on PATH where the secure_path of sudo lacks it.
if [ "$OWNER" = root ]; then
    root() { sudo bash -lc '. "$0/bin/activate" && cd "$1" && shift && "$@"' "$VIRTUAL_ENV" "$PWD" "$@"; }
else
    root() { sudo env PATH="$PATH" "$@"; }
fi
# ENGINE: the container engine behind the docker command, docker or podman
case $(sudo docker --version 2> /dev/null) in podman*) ENGINE=podman ;; *) ENGINE=docker ;; esac
# PLAY: the playbook command of README-beta.md. A Podman install needs the engine again.
PLAY=(sudo ansible-playbook -i "localhost," -c local)
[ "$ENGINE" = docker ] || PLAY+=(-e containernet_engine=$ENGINE)
pass() { echo "PASS: $*"; exit 0; }
fail() { echo "FAIL: $*"; exit 1; }
skip() { echo "SKIP: $*"; exit 77; }
# need <condition text> <command...>: fail with the text if the command fails.
need() { local t=$1; shift; "$@" || fail "$t"; }
# clean_mn: remove each network that the check started. Use it in a trap.
clean_mn() { root mn -c > /dev/null 2>&1 || true; }
# apt_helper <package...>: install helper packages that the check needs and
# that the install of Containernet does not give. Say so in the output.
apt_helper() {
    local p missing=()
    for p in "$@"; do dpkg-query -W -f '${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || missing+=("$p"); done
    [ ${#missing[@]} = 0 ] && return
    echo "NOTE: the check installs the helper packages ${missing[*]}"
    sudo DEBIAN_FRONTEND=noninteractive apt-get -q -y -o DPkg::Lock::Timeout=300 install "${missing[@]}" > "$CHECK_DIR/apt.log" 2>&1 ||
        { tail -n 5 "$CHECK_DIR/apt.log"; skip "the helper packages ${missing[*]} do not install"; }
}
# infra <text>: the check cannot run, the cause is outside the product (a
# download failed). test_checks.py shows exit code 75 as INFRA, not as a
# fault of the product.
infra() { echo "INFRA: $*"; exit 75; }
# dl_error <file>: print the first line with a download error. The patterns are
# in download-errors.txt.
dl_error() { grep -m 1 -E -f "$CHECKS/download-errors.txt" "$1"; }
# download <log> <command...>: run a command that downloads, its output in <log>.
# After a failure with a download error, wait and try again, 3 tries in all.
# Print each try. After 3 tries with a download error: infra. Else return the
# exit code of the command. A host name that does not exist (NXDOMAIN) is a
# fault of the product, not of the network: no retry.
download() {
    local log=$1 try rc line h
    shift
    for try in 1 2 3; do
        rc=0
        "$@" > "$log" 2>&1 || rc=$?
        line=''
        [ $rc = 0 ] || line=$(dl_error "$log")
        echo "download try $try of 3: exit code $rc${line:+: $line} ($*)"
        [ -n "$line" ] || return $rc
        h=$(sed -n 's/.*Could not resolve host:* *\([A-Za-z0-9.-]*[A-Za-z0-9]\).*/\1/p' <<<"$line")
        if [ -n "$h" ] && python3 -c 'import socket, sys
try: socket.getaddrinfo(sys.argv[1], 80)
except socket.gaierror as e: sys.exit(e.errno != socket.EAI_NONAME)
sys.exit(1)' "$h"; then
            echo "the host name $h does not exist (NXDOMAIN): no retry"
            return $rc
        fi
        cp "$log" "$log.try$try"
        [ $try = 3 ] || sleep $((try * 30))
    done
    infra "download failed after 3 tries: $line"
}
# images_note: note the Docker images and their names before a check that
# builds or pulls images. images_restore in the trap of the check removes
# each name that the check added, each unnamed image that was not unnamed
# before and the build cache. A name from before the check stays, also when
# the check built it again. So the disk has its free space again.
images_list() { sudo docker images --no-trunc --format '{{.ID}} {{.Repository}}:{{.Tag}}' < /dev/null; }
images_note() { IMAGES_HAD=$(images_list) && IMAGES_NOTED=1; }
images_restore() {
    local id ref
    [ "${IMAGES_NOTED:-}" = 1 ] || { echo "NOTE: no list of the images before the check, the images stay"; return; }
    images_list | while read -r id ref; do
        if [ "$ref" = '<none>:<none>' ]; then
            awk -v i="$id" '$1 == i && $2 == "<none>:<none>" { f = 1 } END { exit !f }' <<< "$IMAGES_HAD" || sudo docker rmi -f "$id" < /dev/null > /dev/null
        else
            awk -v r="$ref" '$2 == r { f = 1 } END { exit !f }' <<< "$IMAGES_HAD" || sudo docker rmi -f "$ref" < /dev/null > /dev/null
        fi
    done
    # The builder prune of Podman removes each unused image, not only the
    # build cache. Its build cache is the unnamed images.
    if [ "$ENGINE" = podman ]; then sudo docker image prune -f; else sudo docker builder prune -af; fi > /dev/null
}
# A virtual display for a check that needs X: xvfb_start, then DISPLAY is set.
xvfb_start() {
    apt_helper xvfb xauth
    Xvfb :99 -screen 0 1280x1024x24 -nolisten tcp -noreset > "$CHECK_DIR/xvfb.log" 2>&1 &
    XVFB_PID=$!
    export DISPLAY=:99
    for _ in $(seq 50); do [ -e /tmp/.X11-unix/X99 ] && return; sleep 0.2; done
    fail "Xvfb did not start: $(tail -n 3 "$CHECK_DIR/xvfb.log")"
}
