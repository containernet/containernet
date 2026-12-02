#!/bin/bash
# mn --switch lxbr,stp=1: the bridges get the priorities 100, 101, 102 and all agree on s1 (priority 100) as STP root
. "$CHECKS/lib.sh"
trap clean_mn EXIT
# Without the bridge name, every bridge keeps priority 32768 (root id 8000.<mac>).
# --wait: STP needs about 30 s before the ports forward (LinuxBridge.connected()).
out=$(root timeout 180 mn --wait --topo linear,3 --switch lxbr,stp=1 <<'EOF' 2>&1
sh for b in s1 s2 s3; do echo CHK $b $(cat /sys/class/net/$b/bridge/priority) $(cat /sys/class/net/$b/bridge/root_id); done
pingall
exit
EOF
)
echo "$out" | grep -E 'CHK|dropped|rror|Cannot find'
for b in s1:100 s2:101 s3:102; do
    line=$(echo "$out" | sed -n "s/^.*CHK ${b%:*} //p" | head -n 1)
    prio=${line%% *} root=${line#* }
    [ "$prio" = "${b#*:}" ] || fail "${b%:*} has bridge priority '$prio', want ${b#*:}"
    case $root in 0064.*) ;; *) fail "${b%:*} sees the root bridge '$root', want 0064.<mac of s1>" ;; esac
done
echo "$out" | grep -q 'Results: 0% dropped' || fail "pingall over the STP bridges"
pass "priorities 100/101/102, root bridge s1 on all three, pingall 0% dropped"
