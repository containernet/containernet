#!/bin/bash
# The help text of the mn CLI shows its examples with the containernet> prompt
. "$CHECKS/lib.sh"
trap clean_mn EXIT
out=$(printf 'help\nexit\n' | root timeout 120 mn --topo minimal 2>&1)
echo "$out" | grep -E 'ip address|ping h3|vi foo|xterm h2'
for l in 'containernet> h1 ip address' 'containernet> h2 ping h3' \
         'containernet> noecho h2 vi foo.py' 'containernet> xterm h2'; do
    echo "$out" | grep -qxF "  $l" || fail "help text has no line '  $l'"
done
echo "$out" | grep -q '^  mininet> ' && fail "help text still shows the mininet> prompt"
pass "the 4 examples of the help text show containernet>, none mininet>"
