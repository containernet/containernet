#!/bin/bash
# examples/limit.py without the kernel configuration file: no rt scheduler test, the cfs bandwidth and CPU tests run, exit 0
. "$CHECKS/lib.sh"
[ "$(stat -fc %T /sys/fs/cgroup)" = cgroup2fs ] || skip "CPULimitedHost needs cgroup v2"
cfg=/boot/config-$(uname -r)
moved=
restore() {
    [ -n "$moved" ] && sudo mv "$cfg.check-moved" "$cfg" && echo "restored $cfg"
    clean_mn
}
trap restore EXIT
# The rt scheduler test of limit.py read this file
if [ -e "$cfg" ]; then
    sudo mv "$cfg" "$cfg.check-moved" || fail "cannot move $cfg away"
    moved=1
    echo "moved $cfg away for the run"
else
    echo "NOTE: $cfg does not exist on this system: the run is the case of this check as it is"
fi

echo "== sudo env PATH=\$PATH python3 examples/limit.py"
start=$(date +%s)
root timeout 500 python3 examples/limit.py < /dev/null > "$CHECK_DIR/out.txt" 2>&1
rc=$?
echo "exit code $rc after $(( $(date +%s) - start )) s"
grep -E 'Testing|Skipping|RT Scheduler|Results|Traceback|Exception' "$CHECK_DIR/out.txt"
[ $rc = 0 ] || { tail -n 15 "$CHECK_DIR/out.txt"; fail "limit.py exit code $rc"; }
grep -q 'RT Scheduler\|with rt\|scheduler rt' "$CHECK_DIR/out.txt" && fail "limit.py still tests the rt scheduler"
grep -q 'Testing with cfs bandwidth limiting' "$CHECK_DIR/out.txt" || fail "the cfs test did not start"
grep -qE "Results: \['[0-9.]+ .bits/sec', '[0-9.]+ .bits/sec'\]" "$CHECK_DIR/out.txt" || fail "no iperf result of the cfs network"
cpu=$(grep -oE 'Results: \[[0-9., ]+\]' "$CHECK_DIR/out.txt" | tail -n 1 | tr -d 'Results: []')
echo "CPU results (% of all CPUs, limit 10): $cpu"
[ -n "$cpu" ] || fail "no CPU limit result of the cfs network"
python3 -c "
import sys; v = [float(x) for x in sys.argv[1].split(',')]
sys.exit(not (max(v) < 12 and sum(v) / len(v) > 5))" "$cpu" || fail "CPU results not near the 10% limit"
pass "limit.py without $cfg: no rt test, cfs iperf and CPU results near the limits, exit 0"
