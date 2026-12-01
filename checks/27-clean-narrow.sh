#!/bin/bash
# mn -c removes the bridges, node shells, lab programs, links and logs of a network whose script hangs, and keeps a foreign OVS bridge, a foreign file in /tmp and a foreign ping; mn -c in a node shell (h1 mn -c) finishes and ends the other node shells
. "$CHECKS/lib.sh"
FB=cnfor27
FF=/tmp/cnfor27.log
finish() {
    [ -z "${FP:-}" ] || kill "$FP" 2> /dev/null
    [ ! -s "$CHECK_DIR/pid" ] || sudo kill -9 "$(cat "$CHECK_DIR/pid")" 2> /dev/null
    sudo ovs-vsctl --if-exists del-br "$FB"
    rm -f "$FF"
    clean_mn
}
trap finish EXIT

# A network with the default controller, two OVS switches
# and a ping in h1. lab.py writes its PID when the network runs.
cat > "$CHECK_DIR/lab.py" <<'EOF'
import os, sys, time
from mininet.net import Containernet
from mininet.node import Controller, OVSSwitch
from mininet.log import setLogLevel

setLogLevel( 'warning' )
net = Containernet( controller=Controller )
net.addController( 'c0' )
h1, h2 = net.addHost( 'h1' ), net.addHost( 'h2' )
net.addLink( h1, net.addSwitch( 's1', cls=OVSSwitch ) )
net.addLink( h2, net.addSwitch( 's2', cls=OVSSwitch ) )
net.start()
h1.cmd( 'ping -q 10.0.0.1 > /dev/null 2>&1 &' )
with open( sys.argv[ 1 ], 'w' ) as f:
    f.write( str( os.getpid() ) )
time.sleep( 600 )
EOF
root python3 "$CHECK_DIR/lab.py" "$CHECK_DIR/pid" > "$CHECK_DIR/lab.log" 2>&1 &
for _ in $(seq 120); do [ -s "$CHECK_DIR/pid" ] && break; sleep 1; done
[ -s "$CHECK_DIR/pid" ] || { cat "$CHECK_DIR/lab.log"; fail "the network did not start"; }

# The foreign objects
sudo ovs-vsctl add-br "$FB" || fail "cannot add the bridge $FB"
echo foreign > "$FF"
ping -q 127.0.0.1 > /dev/null 2>&1 &
FP=$!
sleep 1
kill -0 "$FP" 2> /dev/null || fail "the foreign ping does not run"

# lab.py now sleeps, as a hung script does. Do not stop it with SIGSTOP:
# sudo then stops its own process group, with this check and its time
# limit. After a kill -9 of the script, the hangup of their terminals ends
# the node shells and their programs, so a hung script is the case that
# leaves processes.

# lab <pgrep arguments>: each lab process with its parent
lab() {
    local p pp
    for p in $(pgrep "$@"); do
        pp=$(ps -o ppid= -p "$p" | tr -d ' ')
        echo "$p (parent $pp: $(ps -o args= -p "$pp"))"
    done
}
# pgrep -x compares only the first 15 characters of a name: -f for the controller
PROGS=( "node shells:-f:bash --norc" "controller:-f:^ovs-testcontroller "
        "ping of h1:-f:^ping -q 10[.]0[.]0[.]1" )
bad=()
echo "with the script hung:"
for p in "${PROGS[@]}"; do
    IFS=: read -r name opt pat <<< "$p"
    l=$(lab "$opt" "$pat")
    echo "  $name: ${l:-none}" | sed '2,$s/^/    /'
    [ -n "$l" ] || bad+=( "no $name before mn -c" )
done
echo "  bridges: $(sudo ovs-vsctl list-br | tr '\n' ' ')"
echo "  logs: $(sudo ls /var/log/mininet 2> /dev/null | tr '\n' ' ')"
for b in s1 s2; do sudo ovs-vsctl br-exists $b || bad+=( "no bridge $b before mn -c" ); done
sudo test -e /var/log/mininet/c0.log || bad+=( "no /var/log/mininet/c0.log before mn -c" )

root mn -c > "$CHECK_DIR/clean.log" 2>&1 || bad+=( "mn -c failed" )
tail -n 3 "$CHECK_DIR/clean.log"

echo "after mn -c:"
sudo ovs-vsctl br-exists "$FB" && echo "  foreign bridge $FB: kept" || bad+=( "mn -c removed the foreign bridge $FB" )
[ -e "$FF" ] && echo "  foreign file $FF: kept" || bad+=( "mn -c removed the foreign file $FF" )
kill -0 "$FP" 2> /dev/null && echo "  foreign ping $FP: kept" || bad+=( "mn -c killed the foreign ping" )
for p in "${PROGS[@]}"; do
    IFS=: read -r name opt pat <<< "$p"
    l=$(lab "$opt" "$pat")
    echo "  $name: ${l:-none}"
    [ -z "$l" ] || bad+=( "$name left after mn -c" )
done
for b in s1 s2; do sudo ovs-vsctl br-exists $b && bad+=( "bridge $b left after mn -c" ); done
for i in s1-eth1 s2-eth1; do ip link show "$i" > /dev/null 2>&1 && bad+=( "link $i left after mn -c" ); done
sudo test -e /var/log/mininet && bad+=( "/var/log/mininet left after mn -c" )

# mn -c in a node shell, at the CLI: it ends the other node shells, keeps
# its own shell h1 and finishes its work
printf 'h1 mn -c\nsh echo cnmark27\nsh pgrep -af "[b]ash --norc"\nexit\n' | root timeout 120 mn --topo single,2 > "$CHECK_DIR/cli.log" 2>&1
echo "h1 mn -c at the CLI:"; grep -E 'Killing|kill|Cleanup complete|cnmark27|bash --norc|Traceback' "$CHECK_DIR/cli.log" | sed 's/^/  /'
# The cleanup of h1 must finish before the next CLI command, not at the exit of mn
m=$(grep -n -m 1 cnmark27 "$CHECK_DIR/cli.log" | cut -d: -f1) c=$(grep -n -m 1 'Cleanup complete' "$CHECK_DIR/cli.log" | cut -d: -f1)
[ -n "$m" ] && [ -n "$c" ] && [ "$c" -lt "$m" ] || bad+=( "h1 mn -c did not finish its cleanup" )
l=$(grep -o 'bash --norc.* mininet:[a-z0-9]*' "$CHECK_DIR/cli.log" | grep -o 'mininet:[a-z0-9]*' | sort -u | tr '\n' ' ')
[ "$l" = 'mininet:h1 ' ] || bad+=( "node shells after h1 mn -c: ${l:-none}, expected only mininet:h1" )
clean_mn

for b in "${bad[@]}"; do echo "BAD: $b"; done
[ ${#bad[@]} = 0 ] || fail "${#bad[@]} faults (BAD lines above)"
pass "mn -c removed the hung network (bridge, programs, links, logs) and kept the foreign bridge, file and ping; h1 mn -c finished and left only the shell of h1"
