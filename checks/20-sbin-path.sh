#!/bin/bash
# sudo env PATH="$PATH" mn works with a user PATH without sbin directories (as on Debian), and mn finds ovs-testcontroller without any PATH
. "$CHECKS/lib.sh"
trap clean_mn EXIT
P=$(printf '%s' "$PATH" | tr ':' '\n' | grep -vE '(^|/)sbin/?$' | paste -sd: -)
echo "PATH without sbin: $P"
# The import appends the missing sbin directories and keeps the rest in order
got=$(cd / && sudo env PATH="$P" python3 -c 'import mininet, os; print( os.environ[ "PATH" ] )')
echo "PATH after import mininet: $got"
[ "$got" = "$P:/usr/local/sbin:/usr/sbin:/sbin" ] || fail "PATH after the import is not '$P:/usr/local/sbin:/usr/sbin:/sbin'"
# ip, tc, iptables and sysctl are in sbin directories
out=$(sudo env PATH="$P" timeout 180 mn --nat --link tc,bw=10 --test pingall 2>&1); rc=$?
echo "$out" | grep -E 'Cannot find|not found|dropped|rror' | head
[ $rc = 0 ] && echo "$out" | grep -q 'Results: 0% dropped' || fail "mn --nat --link tc with a PATH without sbin (exit code $rc)"
echo "$out" | grep -qE 'Cannot find|not found' && fail "a program was not found (above)"
clean_mn
# No PATH at all: the import uses the default PATH of the shells
echo "ovs-testcontroller: $(command -v ovs-testcontroller || echo 'not on the PATH of the user')"
out=$(sudo env -u PATH /usr/bin/timeout 180 "$VIRTUAL_ENV/bin/mn" --test pingall 2>&1); rc=$?
echo "$out" | grep -E 'Cannot find|dropped|rror' | head
[ $rc = 0 ] && echo "$out" | grep -q 'Results: 0% dropped' || fail "mn without PATH (exit code $rc)"
pass "PATH extended in order, mn --nat --link tc works without sbin in PATH, the default controller found without PATH"
