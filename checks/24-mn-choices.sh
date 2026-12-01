#!/bin/bash
# Each kept choice of mn for --switch, --controller, --link and --host passes "mn --test pingpair"
. "$CHECKS/lib.sh"
trap clean_mn EXIT
# --controller none needs a switch without a controller. --controller remote
# gets the OVS test controller on port 6653 before mn starts.
RUNS=('--switch default' '--switch ovs' '--switch ovsk' '--switch ovsbr' '--switch lxbr'
      '--controller default' '--controller ovsc'
      '--controller remote' '--controller none --switch ovsbr'
      '--link default' '--link tc' '--link ovs'
      '--host proc' '--host cfs')
bad=()
for r in "${RUNS[@]}"; do
    echo "== mn $r"
    clean_mn
    if [ "$r" = '--controller remote' ]; then
        root ovs-testcontroller ptcp:6653 > "$CHECK_DIR/controller.log" 2>&1 &
        for _ in $(seq 50); do ss -ltn | grep -q ':6653 ' && break; sleep 0.2; done
    fi
    root timeout 120 mn $r --test pingpair > "$CHECK_DIR/mn.log" 2>&1; rc=$?
    [ "$r" != '--controller remote' ] || root pkill -x -f 'ovs-testcontroller ptcp:6653'
    # The last Results line is the one of pingpair
    res=$(grep 'Results:' "$CHECK_DIR/mn.log" | tail -n 1)
    if [ "$rc" = 0 ] && [[ $res == *'Results: 0% dropped'* ]]; then
        echo "PASS mn $r: $res"
        continue
    fi
    echo "FAIL mn $r: exit code $rc${res:+, $res}, the end of the output:"
    tail -n 5 "$CHECK_DIR/mn.log" | sed 's/^/    /'
    bad+=("$r")
done
echo "choices: ${#RUNS[@]}, failed: ${#bad[@]}"
[ ${#bad[@]} = 0 ] || fail "these choices fail: $(printf '[%s] ' "${bad[@]}")"
pass "each choice passes mn --test pingpair"
