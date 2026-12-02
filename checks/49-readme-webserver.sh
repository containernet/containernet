#!/bin/bash
# The README client-server example as written: the directory it names exists from the containernet directory, the two "sudo docker build" commands build, and 'sudo env PATH="$PATH" python3 demo.py' prints "Hello world."
. "$CHECKS/lib.sh"

images_note
trap 'clean_mn; images_restore' EXIT

p=$(grep -o 'change into the `[^`]*` directory' README-beta.md | cut -d'`' -f2); echo "README names the directory: $p"
cd "$D/$p" || fail "cd $p from the containernet directory fails"
grep '^sudo docker build -f Dockerfile' "$D/README-beta.md" > "$CHECK_DIR/builds"
[ "$(wc -l < "$CHECK_DIR/builds")" = 2 ] || fail "the README does not have the two docker build commands"
while read -r b; do
    echo "== \$ $b"; download "$CHECK_DIR/build.log" eval "$b"; rc=$?; tail -n 2 "$CHECK_DIR/build.log"
    [ "$rc" = 0 ] || fail "exit code $rc: $b"
done < "$CHECK_DIR/builds"
d=$(grep -m 1 'python3 demo.py$' "$D/README-beta.md"); echo "== README: $d"
[ "$d" = 'sudo env PATH="$PATH" python3 demo.py' ] || fail "the README demo command is not the venv form"
printf 'exit\n' | root python3 demo.py > "$CHECK_DIR/demo.log" 2>&1; rc=$?
grep -A1 'Execute' "$CHECK_DIR/demo.log"; echo "exit code $rc"
[ "$rc" = 0 ] || { tail -n 5 "$CHECK_DIR/demo.log"; fail "demo.py exit code $rc"; }
grep -q 'Hello world\.' "$CHECK_DIR/demo.log" || fail "the client did not get 'Hello world.'"
pass "README client-server example: cd $p, two image builds, demo.py prints Hello world."
