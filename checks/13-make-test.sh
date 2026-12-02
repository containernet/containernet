#!/bin/bash
# 'sudo env PATH="$PATH" make test' runs pytest on mininet/test/ and on the example tests without the mark slow, and passes
. "$CHECKS/lib.sh"
# Expected run time: about 7 min.
had_cache=no; [ -e .pytest_cache ] && had_cache=yes
images_note
trap '[ $had_cache = no ] && sudo rm -rf .pytest_cache; clean_mn; images_restore' EXIT
command -v make > /dev/null || apt_helper make
root timeout 800 make test > "$CHECK_DIR/make.log" 2>&1; rc=$?
grep -E '^(pytest|mininet/test/|examples/test/)|passed|failed|^FAILED' "$CHECK_DIR/make.log"
[ $rc = 0 ] || { tail -n 30 "$CHECK_DIR/make.log"; fail "make test exit code $rc"; }
grep -qE '^=+ .*[0-9]+ passed' "$CHECK_DIR/make.log" || fail "no pytest summary with passed tests"
grep -qE '^=+ .*[0-9]+ failed' "$CHECK_DIR/make.log" && fail "pytest reports failed tests"
grep -qE '^examples/test/test_[a-z0-9_]+\.py \.' "$CHECK_DIR/make.log" || fail "make test ran no example test"
grep -qE '^=+ .*[0-9]+ deselected' "$CHECK_DIR/make.log" || fail "make test did not leave out the slow example tests"
pass "make test: exit code 0, pytest passed with the example tests, the slow tests left out"
