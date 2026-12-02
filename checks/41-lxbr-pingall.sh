#!/bin/bash
# mn --switch lxbr builds Linux bridges with ip and bridge of iproute2, and the hosts ping each other
. "$CHECKS/lib.sh"
trap clean_mn EXIT

echo "ip: $(command -v ip), bridge: $(command -v bridge)"
root mn --switch lxbr --test pingall > "$CHECK_DIR/mn.log" 2>&1; rc=$?
cat "$CHECK_DIR/mn.log"; echo "mn exit code $rc"
! grep -q 'Cannot find required executable' "$CHECK_DIR/mn.log" || fail "mn does not find a program"
[ "$rc" = 0 ] || fail "mn --switch lxbr exit code $rc"
grep -q 'Results: 0% dropped' "$CHECK_DIR/mn.log" || fail "pingall over the Linux bridge lost packets"
pass "Linux bridge switch: pingall 0% dropped"
