#!/bin/bash
# The man page step of the README install section, as written and with a space in PATH, installs mn.1 and mnexec.1 from the venv with the mode 644; the mnexec rule takes its version from mininet/net.py and stops without one; mn.1 is never a traceback and names mn, not mn.py
. "$CHECKS/lib.sh"

copy() { mkdir -p "$1" && tar -C "$D" --exclude=./venv --exclude=./build --exclude='./*.egg-info' --exclude=./mnexec \
    --exclude=./mn.1 --exclude=./mnexec.1 -cf - . | tar -C "$1" -xf -; }
M=/usr/share/man/man1
[ -e $M/mn.1 ] && had=1 || had=0
trap '[ $had = 1 ] || sudo rm -f $M/mn.1' EXIT
v=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$D/mininet/net.py"); echo "VERSION of mininet/net.py: $v"

echo "== README step, in a copy of the tree with the venv of the install as venv/"
cmd=$(grep -Fx 'sudo make install-manpages PYTHON=venv/bin/python3' "$D/README-beta.md"); echo "README: $cmd"
[ -n "$cmd" ] || fail "the README has no man page step"
copy "$CHECK_DIR/cn"; cd "$CHECK_DIR/cn" || fail "no copy"
ln -s "$VIRTUAL_ENV" venv || fail "no venv/ in the copy"
# The README line as written, with a directory with a space in PATH
PATH="$CHECK_DIR/a dir:$PATH" bash -c "$cmd" > "$CHECK_DIR/man.log" 2>&1; rc=$?; tail -n 4 "$CHECK_DIR/man.log"; echo "exit code $rc"
[ "$rc" = 0 ] || fail "make install-manpages exit code $rc"
for p in mn mnexec; do
    ls -l $M/$p.1 || fail "$M/$p.1 is missing"; grep -m 1 '^\.TH' $M/$p.1
    ! grep -q Traceback $M/$p.1 || fail "$p.1 holds a Python traceback"
    m=$(stat -c %a $M/$p.1); [ "$m" = 644 ] || fail "$M/$p.1 has the mode $m, not 644"
done
grep -q 'switch' $M/mn.1 && grep -q 'controller' $M/mn.1 || fail "mn.1 does not list the options of mn"
grep -q '^\.TH MN "1"' $M/mn.1 && ! grep -qi 'mn\.py' $M/mn.1 || fail "mn.1 names mn.py, not mn: $(grep -i -m 2 'mn\.py' $M/mn.1)"
grep -q "$v" $M/mnexec.1 || fail "mnexec.1 does not name version $v"
if command -v man > /dev/null; then w=$(man -w mn 2>&1); echo "man -w mn: $w"; [ "$w" = $M/mn.1 ] || fail "man does not find mn.1"; fi

echo "== Makefile rule of mnexec (as the user, in a second copy)"
copy "$CHECK_DIR/c2"; cd "$CHECK_DIR/c2" || fail "no copy"
make mnexec > "$CHECK_DIR/m1.log" 2>&1 || { cat "$CHECK_DIR/m1.log"; fail "make mnexec failed"; }
echo "./mnexec -v: $(./mnexec -v)"; [ "$(./mnexec -v)" = "$v" ] || fail "mnexec -v is not $v"
touch mininet/mn.py; o=$(make mnexec 2>&1); echo "after touch mininet/mn.py: $o"
grep -q 'up to date' <<< "$o" || fail "a change of mn.py rebuilds mnexec"
sed -i "s/^VERSION = \"\(.*\)\"$/VERSION = '\1'/" mininet/net.py; rm -f mnexec
o=$(make mnexec 2>&1); rc=$?; echo "net.py without a VERSION line in double quotes: exit code $rc: $o"
[ "$rc" != 0 ] && grep -q 'No VERSION line' <<< "$o" && [ ! -e mnexec ] || fail "make mnexec did not stop without a version"
cp "$D/mininet/net.py" mininet/net.py

echo "== mn.1 with the Python of the system (as the playbook runs make, without the venv)"
sp=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
echo "system python3 imports docker: $(env PATH=$sp python3 -c 'import docker; print("yes")' 2>/dev/null || echo no)"
env PATH=$sp make mn.1 PYTHON=python3 > "$CHECK_DIR/sys.log" 2>&1; rc=$?; tail -n 2 "$CHECK_DIR/sys.log"; echo "exit code $rc"
if [ "$rc" = 0 ]; then ! grep -q Traceback mn.1 || fail "mn.1 of the system Python holds a traceback"
else [ ! -e mn.1 ] || fail "a failed make left mn.1: $(grep -m 2 Traceback mn.1)"; fi
pass "README man page step installs mn.1 and mnexec.1 ($v); mnexec rule and mn.1 guard work"
