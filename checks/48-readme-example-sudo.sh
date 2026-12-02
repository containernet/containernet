#!/bin/bash
# The two README commands that start examples/containernet_example.py with sudo env PATH="$PATH" work, and the second one gives DOCKER_HOST to the Docker client of Containernet
. "$CHECKS/lib.sh"
sock=$CHECK_DIR/docker.sock
trap 'clean_mn; sudo pkill -f "[U]NIX-LISTEN:$sock" 2>/dev/null' EXIT

c1='sudo env PATH="$PATH" python3 examples/containernet_example.py'
c2='sudo env PATH="$PATH" DOCKER_HOST="$DOCKER_HOST" python3 examples/containernet_example.py'
for c in "$c1" "$c2"; do grep -Fxq "$c" README-beta.md || fail "the README has no line: $c"; echo "README: $c"; done
sudo docker image inspect containernet_example:debian13 > /dev/null 2>&1 || fail "the image containernet_example:debian13 is missing, the playbook builds it"

echo "== first form"
printf 'exit\n' | root python3 examples/containernet_example.py > "$CHECK_DIR/1.log" 2>&1; rc=$?
grep 'Results\|Error' "$CHECK_DIR/1.log"; echo "exit code $rc"
[ "$rc" = 0 ] && grep -q 'Results: 0% dropped' "$CHECK_DIR/1.log" || { tail -n 5 "$CHECK_DIR/1.log"; fail "the first README form failed"; }

echo "== DOCKER_HOST form, DOCKER_HOST = a proxy socket in front of the Docker socket"
sudo socat -d -d "UNIX-LISTEN:$sock,fork" UNIX-CONNECT:/var/run/docker.sock 2> "$CHECK_DIR/socat.log" &
for _ in $(seq 50); do sudo test -S "$sock" && break; sleep 0.2; done
export DOCKER_HOST=unix://$sock
printf 'exit\n' | root env DOCKER_HOST="$DOCKER_HOST" python3 examples/containernet_example.py > "$CHECK_DIR/2.log" 2>&1; rc=$?
grep 'Results\|Error' "$CHECK_DIR/2.log"; echo "exit code $rc"
n=$(grep -c 'accepting connection' "$CHECK_DIR/socat.log"); echo "connections through $DOCKER_HOST: $n"
[ "$rc" = 0 ] && grep -q 'Results: 0% dropped' "$CHECK_DIR/2.log" || { tail -n 5 "$CHECK_DIR/2.log"; fail "the DOCKER_HOST form failed"; }
[ "$n" -gt 0 ] || fail "Containernet did not use DOCKER_HOST"
pass "both README forms: 0% dropped; $n Docker API connections through DOCKER_HOST"
