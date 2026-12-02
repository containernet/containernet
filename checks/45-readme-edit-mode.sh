#!/bin/bash
# The README edit mode install, also with the extra test, works from a copy of the tree in a new venv without --no-binary; the user and root then import mininet from the tree, a change of the tree shows at once, and the README command sudo venv/bin/mn runs pingall
. "$CHECKS/lib.sh"

trap clean_mn EXIT
cn=$CHECK_DIR/cn; mkdir -p "$cn"
tar -C "$D" --exclude=./venv --exclude=./build --exclude='./*.egg-info' --exclude=./mnexec --exclude=./mn.1 \
    --exclude=./mnexec.1 -cf - . | tar -C "$cn" -xf -
cd "$cn" || fail "no copy"

echo "== README edit mode in a copy of the tree and a new venv"
grep -Fx 'pip install -e .' "$D/README-beta.md" || fail "the README has no 'pip install -e .' line"
! grep -q -- '--no-binary' "$D/README-beta.md" "$D/Makefile" || fail "README or Makefile still use --no-binary"
/usr/bin/python3 -m venv venv && . venv/bin/activate || fail "no venv"
t=$SECONDS; pip install -e . > "$CHECK_DIR/pip.log" 2>&1; rc=$?; tail -n 2 "$CHECK_DIR/pip.log"
echo "pip install -e . exit code $rc in $((SECONDS - t)) s"; [ "$rc" = 0 ] || fail "pip install -e . failed"
f=$(cd / && python3 -c 'import mininet; print(mininet.__file__)'); echo "mininet from $f"
[ "$f" = "$cn/mininet/__init__.py" ] || fail "the edit mode install does not use the tree"
x='pip install -e ".[test]"'
grep -Fx "$x" "$D/README-beta.md" || fail "the README has no line: $x"
pip install -e ".[test]" > "$CHECK_DIR/pip2.log" 2>&1 || { tail -n 2 "$CHECK_DIR/pip2.log"; fail "$x failed"; }
f=$(cd / && python3 -c 'import mininet; print(mininet.__file__)'); echo "after the extra: mininet from $f"
[ "$f" = "$cn/mininet/__init__.py" ] || fail "the extra step of the README replaced the edit mode install"
f=$(cd / && sudo "$cn/venv/bin/python3" -c 'import mininet; print(mininet.__file__)'); echo "root: mininet from $f"
[ "$f" = "$cn/mininet/__init__.py" ] || fail "root does not use the tree"

echo "== edit mode: a change of the tree shows at once"
sed -i 's/^VERSION = ".*"$/VERSION = "9.9.9-check"/' mininet/net.py; o=$(mn --version 2>&1); cp "$D/mininet/net.py" mininet/net.py
echo "mn --version after the change: $o"; grep -qx '9.9.9-check' <<< "$o" || fail "mn does not run the tree"
x='sudo venv/bin/mn --test pingall'
grep -Fx "$x" "$D/README-beta.md" || fail "the README has no line: $x"
bash -c "$x" > "$CHECK_DIR/mn.log" 2>&1; grep 'Results' "$CHECK_DIR/mn.log"
grep -q 'Results: 0% dropped' "$CHECK_DIR/mn.log" || { tail -n 5 "$CHECK_DIR/mn.log"; fail "pingall from the edit mode install"; }
pass "README edit mode without --no-binary; the tree runs for the user and root, pingall"
