#!/bin/bash
# The commands of the docstrings of mininet/mn.py and examples/vlanhost.py run as written with sudo env PATH="$PATH" from the directories they name, also with a space in PATH, no file shows the unquoted form, and the example names of examples/README.md exist
. "$CHECKS/lib.sh"
trap clean_mn EXIT

run() {   # <directory> <documented command> <stdin text>: run the command as root there, print the result
    local dir=$1 cmd=$2 in=$3
    echo "== in $dir: $cmd"
    grep -Fq "$cmd" "$doc" || fail "the documentation has no line: $cmd"
    ( cd "$D/$dir" && printf "$in" | root ${cmd#sudo env PATH=\"\$PATH\" } ) > "$CHECK_DIR/out.log" 2>&1; rc=$?
    grep -E 'Usage|Results|Error|rror:' "$CHECK_DIR/out.log" | head -n 5; echo "exit code $rc"
    [ "$rc" = 0 ] || { tail -n 5 "$CHECK_DIR/out.log"; fail "exit code $rc: $cmd"; }
}
doc=$D/mininet/mn.py
run . 'sudo env PATH="$PATH" mn -h' ''
grep -q '^Usage: mn' "$CHECK_DIR/out.log" || fail "mn -h printed no usage"
# The CLI of mn starts before the switch connects to its controller (no --wait).
# The CLI command wait waits for that, as vlanhost.py 1000 does with waitConnected.
run . 'sudo env PATH="$PATH" mn --custom examples/vlanhost.py --host vlan,vlan=1000' 'h1 ip -o link\nwait\npingall\nexit\n'
grep -q 'h1-eth0.1000' "$CHECK_DIR/out.log" && grep -q 'Results: 0% dropped' "$CHECK_DIR/out.log" || fail "no VLAN interface or pingall lost packets"
doc=$D/examples/vlanhost.py
run examples 'sudo env PATH="$PATH" mn --custom vlanhost.py --host vlan,vlan=1000' 'h1 ip -o link\nwait\npingall\nexit\n'
grep -q 'h1-eth0.1000' "$CHECK_DIR/out.log" && grep -q 'Results: 0% dropped' "$CHECK_DIR/out.log" || fail "no VLAN interface or pingall lost packets"
run examples 'sudo env PATH="$PATH" python vlanhost.py 1000' 'h1 ip -o link\npingall\nexit\n'
grep -q 'h1-eth0.1000' "$CHECK_DIR/out.log" && grep -q 'Results: 0% dropped' "$CHECK_DIR/out.log" || fail "no VLAN interface or pingall lost packets"

echo "== the quoted form keeps a PATH with a space, the unquoted form does not"
c='sudo env PATH="$PATH" mn -h'
( PATH="/nonexistent/a b:$PATH"; eval "$c" ) > "$CHECK_DIR/space.log" 2>&1; rc=$?
echo "$c: exit code $rc"; [ "$rc" = 0 ] && grep -q '^Usage: mn' "$CHECK_DIR/space.log" || fail "the quoted form failed with a space in PATH: $(tail -n 2 "$CHECK_DIR/space.log")"
( PATH="/nonexistent/a b:$PATH"; eval "${c//\"/}" ) > "$CHECK_DIR/space.log" 2>&1; rc=$?
echo "${c//\"/}: exit code $rc, $(tail -n 1 "$CHECK_DIR/space.log")"; [ "$rc" != 0 ] || fail "control: the unquoted form worked with a space in PATH"
# No file of the tree may show the unquoted form. README.md is the text
# of the master branch below its note.
l=$(grep -rIlE --exclude-dir=venv --exclude-dir=build --exclude-dir=dist --exclude-dir='*.egg-info' --exclude-dir=.git \
    'PATH=[$]PATH|SSH_AUTH_SOCK=[$]SSH_AUTH_SOCK' "$D" | grep -vxF "$D/README.md")
[ -z "$l" ] || fail "files with an unquoted PATH or SSH_AUTH_SOCK: $(echo $l)"

echo "== example names in examples/README.md"
# each "#### " header must have the form "#### name[, name]:", so that none escapes the check
h=$(grep -c '^#### ' examples/README.md) m=$(grep -c '^#### .*:$' examples/README.md) n=0
[ "$h" -gt 0 ] || fail "examples/README.md has no \"#### \" header with an example name"
[ "$m" = "$h" ] || fail "examples/README.md: $((h - m)) of $h headers do not end with a colon: $(grep '^#### ' examples/README.md | grep -v ':$')"
for f in $(sed -n 's/^#### \(.*\):$/\1/p' examples/README.md | tr -d ','); do
    [ -e "examples/$f" ] || fail "examples/README.md names examples/$f, which does not exist"
    n=$((n + 1))
done
[ "$n" -ge "$h" ] || fail "only $n names checked in $h headers"
echo "all $h headers name existing files ($n names), among them $(ls examples/multilink.py)"
pass "mn -h, both vlanhost forms of mn --custom, python vlanhost.py 1000: VLAN 1000, 0% dropped; quoted PATH with a space works, no unquoted form in the tree"
