#!/bin/bash
# A check that hits its time limit shows the end of each file in its work directory and loses each process that lives on: run() of test_checks.py returns exit code 124 and the known line of build.txt, and kills and names a root process in another session
. "$CHECKS/lib.sh"

# The mark of the root process: "sleep 328.328". The pattern [.] does not
# match the command line of sudo pkill itself.
trap "sudo pkill -KILL -f 'sleep 328[.]328'" EXIT
cat > "$CHECK_DIR/slow.sh" <<'EOS'
echo "known line 28 of the build" > "$CHECK_DIR/build.txt"
sudo setsid -w bash -c 'trap "" TERM HUP; exec sleep 328.328' > /dev/null 2>&1 &
sleep 60
EOS
start=$SECONDS
out=$(python3 -c 'import os, sys
sys.path.insert( 0, os.environ[ "CHECKS" ] )
import test_checks
out, rc = test_checks.run( sys.argv[ 1 ], 2, os.environ )
print( out )
print( "exit code %d" % rc )' "$CHECK_DIR/slow.sh")
left=$(pgrep -a -f 'sleep 328[.]328')
echo "the output of run() after $((SECONDS - start)) seconds:"; echo "$out"
echo "the processes with the mark after run(): ${left:-none}"
[ "$(tail -n 1 <<< "$out")" = "exit code 124" ] || fail "run() did not end the script with exit code 124"
grep -q '^==> .*/build.txt <==$' <<< "$out" || fail "the output has no header for build.txt"
grep -q '^known line 28 of the build$' <<< "$out" || fail "the output has not the known line of build.txt"
[ -z "$left" ] || fail "a root process of the script lives on after run()"
grep -q -E '^[0-9]+ sleep 328\.328$' <<< "$out" || fail "the output does not name the killed root process"
pass "a check at its time limit shows the end of its work files and kills the processes that live on"
