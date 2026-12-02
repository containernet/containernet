#!/bin/bash
# CLI "switch s1 stop", "switch s1 start", "wait" bring the default OVS switch back (pingall 0%)
. "$CHECKS/lib.sh"
trap clean_mn EXIT
out=$(printf 'pingall\nwait\nswitch s1 stop\nswitch s1 start\nwait\npingall\nexit\n' |
      root timeout 180 mn --topo single,2 2>&1); rc=$?
echo "--- exit code $rc"
echo "$out" | grep -E 'dropped|exited - ignoring|Traceback|AttributeError|TypeError|Done'
[ $rc = 0 ] || fail "mn did not end (exit code $rc; 124 = a wait never returned)"
[ "$(echo "$out" | grep -c 'Results: 0% dropped')" = 2 ] || fail "pingall before and after the restart"
echo "$out" | grep -q 'exited - ignoring' && fail "start() ran without the switch shell"
echo "$out" | grep -qE 'Traceback|AttributeError|TypeError' && fail "an exception (above)"
pass "stop/start/wait/pingall work for the default switch"
