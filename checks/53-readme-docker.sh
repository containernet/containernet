#!/bin/bash
# The README nested Docker deployment: "sudo docker build" runs the playbook (no systemd), pip install with the extra test and make install-manpages of the final tree, the image has mnexec, both man pages, the Mininet tools and the extra test (pytest, pexpect), and the default "sudo docker run" example pings. Takes about 7.5 minutes.
. "$CHECKS/lib.sh"
img=containernet/containernet
images_note
trap 'clean_mn; sudo docker rm -f containernet > /dev/null 2>&1; images_restore' EXIT
v=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' mininet/net.py)

b='sudo docker build -t containernet/containernet .'
r="sudo docker run --name containernet -it --rm --privileged --pid='host' --net='host' -v /var/run/docker.sock:/var/run/docker.sock containernet/containernet"
for c in "$b" "$r"; do grep -Fxq "$c" README-beta.md || fail "the README has no line: $c"; done
echo "== \$ $b"
t=$SECONDS; sudo docker build -t $img . > "$CHECK_DIR/build.log" 2>&1; rc=$?
grep -A1 'PLAY RECAP' "$CHECK_DIR/build.log"; tail -n 3 "$CHECK_DIR/build.log"; echo "exit code $rc in $((SECONDS - t)) s"
[ "$rc" = 0 ] || fail "the README docker build failed"
grep -q 'failed=0' "$CHECK_DIR/build.log" || fail "the playbook in the image build failed"

echo "== content of the image"
sudo docker run --rm --entrypoint /bin/bash $img -c '. /opt/venv/bin/activate
    echo "mnexec -v: $(mnexec -v)"; mn --version
    for p in mn mnexec; do f=/usr/share/man/man1/$p.1; [ -e $f ] && echo "$f: $(grep -m 1 "^\.TH" $f), tracebacks: $(grep -c Traceback $f)"; done
    for x in ip bridge xhost pycodestyle ovs-testcontroller ovs-vsctl pytest; do echo "$x: $(command -v $x)"; done
    echo "import pexpect: $(python3 -c "import pexpect" 2>&1 && echo ok)"' > "$CHECK_DIR/img.log" 2>&1
cat "$CHECK_DIR/img.log"
grep -qx "mnexec -v: $v" "$CHECK_DIR/img.log" || fail "mnexec -v in the image is not $v"
[ "$(grep -c 'tracebacks: 0$' "$CHECK_DIR/img.log")" = 2 ] || fail "a man page is missing or holds a traceback"
! grep -qE '^[a-z-]+: $' "$CHECK_DIR/img.log" || fail "a tool is missing in the image"
grep -qx "import pexpect: ok" "$CHECK_DIR/img.log" || fail "the image lacks the Python packages of the extra test"

echo "== \$ ${r/ -it / -i } (input pingall, exit; -i: the check has no terminal)"
printf 'pingall\nexit\n' | eval "${r/ -it / -i }" > "$CHECK_DIR/run.log" 2>&1; rc=$?
grep -E 'Results|rror' "$CHECK_DIR/run.log"; echo "exit code $rc"
[ "$rc" = 0 ] || { tail -n 5 "$CHECK_DIR/run.log"; fail "docker run of the default example failed"; }
[ "$(grep -c 'Results: 0% dropped' "$CHECK_DIR/run.log")" = 2 ] || fail "the default example or its pingall lost packets"
pass "README docker build ($((SECONDS / 60)) min), image content, default example 0% dropped"
