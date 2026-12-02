#!/bin/bash
# "make codecheck" runs pyflakes3 and pycodestyle and "make errcheck" runs pyflakes3, with the tools that the install gives: both targets pass, the tree has no finding, and each tool reports a known fault
. "$CHECKS/lib.sh"

# make stops at the first tool with a finding. So run each command line
# of the targets alone too, and show each finding before the verdict.
err=
for t in codecheck errcheck; do
    o=$(make $t 2>&1); rc=$?
    echo "make $t: exit code $rc, the end of the output:"; tail -n 3 <<< "$o"
    ! grep -q -E 'not found|No such file' <<< "$o" || fail "make $t did not run its tools"
    [ "$rc" = 0 ] || err="$err make $t exit code $rc;"
done
cmds=$(make -n codecheck errcheck 2>/dev/null | grep -v -E '^-?echo ')
echo "the command lines of the targets:"; sed 's/^/    /' <<< "$cmds"
[ "$(grep -c '^pyflakes3 ' <<< "$cmds")" = 2 ] && [ "$(grep -c '^pycodestyle ' <<< "$cmds")" = 1 ] &&
    [ "$(wc -l <<< "$cmds")" = 3 ] || fail "the targets do not run exactly pyflakes3 twice and pycodestyle once"
echo "pyflakes3 $(pyflakes3 --version 2>&1) at $(command -v pyflakes3)"
echo "pycodestyle $(pycodestyle --version 2>&1) at $(command -v pycodestyle)"
while read -r line; do
    bash -c "$line" > "$CHECK_DIR/out.txt" 2> "$CHECK_DIR/err.txt"; rc=$?
    echo "${line%% *}: exit code $rc, $(wc -l < "$CHECK_DIR/out.txt") findings:"; cat "$CHECK_DIR/out.txt" "$CHECK_DIR/err.txt"
    [ "$rc" = 0 ] || [ "$rc" = 1 ] || fail "${line%% *} did not run (exit code $rc)"
    [ ! -s "$CHECK_DIR/err.txt" ] || fail "${line%% *} wrote errors"
    bad=$(grep -v -c -E '^[^:]+\.py:[0-9]+(:[0-9]+)?:? ' "$CHECK_DIR/out.txt")
    [ "$bad" = 0 ] || fail "$bad output lines of ${line%% *} are not findings"
    [ "$rc" = 0 ] && [ ! -s "$CHECK_DIR/out.txt" ] || err="$err ${line%% *} has findings;"
done <<< "$(sort -u <<< "$cmds")"
[ -z "$err" ] || fail "the tree has findings:$err"
# Each tool must find a fault: one file with an unused import and a known E225 finding
printf 'import os\nx=1\nif x==1 :\n    pass\n' > "$CHECK_DIR/bad.py"
o=$(pyflakes3 "$CHECK_DIR/bad.py"); echo "pyflakes3 of a known faulty file: $o"
grep -q "'os' imported but unused" <<< "$o" || fail "pyflakes3 does not report a known fault"
o=$(pycodestyle --repeat --ignore="$(sed -n 's/^P8IGN = //p' Makefile)" "$CHECK_DIR/bad.py"); echo "pycodestyle of a known faulty file: $o"
grep -q ' E225 ' <<< "$o" || fail "pycodestyle with the Makefile options does not report a known fault"
pass "make codecheck and make errcheck pass with pyflakes3 and pycodestyle, and both tools report a known fault"
