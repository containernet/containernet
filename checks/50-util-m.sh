#!/bin/bash
# util/m finds and enters a Docker host as a user without the docker group: a command gives clean output (no CR, stderr apart), a loop over hosts with stdin from a file reaches every host, and the shell reads its input from a pipe and from a terminal; a variable input or cgexec of the environment does not reach docker exec or mnexec; a command for a CPULimitedHost runs in its cgroup; a user in the docker group without sudo and a user without sudo who reaches the engine by DOCKER_HOST also enter the Docker host (Docker only, Podman has no docker group)
. "$CHECKS/lib.sh"
up=$CHECK_DIR/up stop=$CHECK_DIR/stop u=mndgu v=mndhu sock=$CHECK_DIR/v.sock
trap 'touch "$stop"; sudo pkill -f "[U]NIX-LISTEN:$sock"; wait; clean_mn; sudo userdel -r $u > /dev/null 2>&1; sudo userdel -r $v > /dev/null 2>&1' EXIT

echo "groups of $(id -un): $(id -nG)"
id -nG | grep -qw docker && echo "NOTE: the user is in the docker group, the sudo part of util/m is not tested here"
sudo docker image inspect containernet_example:debian13 > /dev/null 2>&1 || fail "the image containernet_example:debian13 is missing, the playbook builds it"
cat > "$CHECK_DIR/topo.py" <<EOF
import os, time
from mininet.net import Containernet
from mininet.node import CPULimitedHost
from mininet.log import setLogLevel
setLogLevel( 'info' )
net = Containernet()
net.addController( 'c0' )
d1 = net.addDocker( 'd1', ip='10.0.0.1', dimage='containernet_example:debian13' )
h1 = net.addHost( 'h1', ip='10.0.0.2' )
h2 = net.addHost( 'h2', ip='10.0.0.3', cls=CPULimitedHost, cpu=0.5 )
s1 = net.addSwitch( 's1' )
net.addLink( d1, s1 ); net.addLink( h1, s1 ); net.addLink( h2, s1 )
net.start()
open( '$up', 'w' ).close()
while not os.path.exists( '$stop' ):
    time.sleep( 1 )
net.stop()
EOF
root python3 "$CHECK_DIR/topo.py" > "$CHECK_DIR/topo.log" 2>&1 &
for _ in $(seq 120); do [ -e "$up" ] && break; sleep 1; done
[ -e "$up" ] || { tail -n 5 "$CHECK_DIR/topo.log"; fail "the topology did not start"; }

x=$(util/m d1 hostname); echo "util/m d1 hostname: $(printf %s "$x" | od -An -c | tr -s ' ')"
[ "$x" = d1 ] || fail "util/m d1 hostname did not give exactly 'd1'"
o=$(util/m d1 'echo out; echo err >&2' 2> "$CHECK_DIR/err"); echo "stdout '$o', stderr '$(tail -n 1 "$CHECK_DIR/err")'"
[ "$o" = out ] && grep -q '^err$' "$CHECK_DIR/err" || fail "stdout and stderr of a command are mixed"
printf 'd1\nh1\n' > "$CHECK_DIR/hosts"
l=$(while read -r h; do echo "$h=$(util/m "$h" hostname)"; done < "$CHECK_DIR/hosts" | tr '\n' ' ')
echo "loop over d1 h1 with stdin from a file: $l"
[ "$l" = "d1=d1 h1=$(hostname) " ] || fail "the loop did not reach each host (a host read the rest of the input)"
o=$(input=x util/m d1 hostname 2>&1); echo "input=x util/m d1 hostname: $o"; [ "$o" = d1 ] || fail "the variable input of the environment changed the docker exec command"
o=$(cgexec=x util/m h1 hostname 2>&1); echo "cgexec=x util/m h1 hostname: $o"
[ "$o" = "$(hostname)" ] || fail "the variable cgexec of the environment changed the mnexec command"
o=$(util/m h2 cat /proc/self/cgroup 2>&1); echo "util/m h2 cat /proc/self/cgroup (CPULimitedHost): $o"
[ "$o" = 0::/h2 ] || fail "util/m h2 did not run the command in the cgroup of h2"
o=$(echo hostname | util/m d1); echo "shell from a pipe: $o"; [ "$o" = d1 ] || fail "the shell of util/m d1 did not read the pipe"
# The bash of a current image writes terminal control sequences (bracketed paste) around the output
o=$(printf 'hostname\nexit\n' | script -qec "util/m d1" /dev/null | tr -d '\r' | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | grep -x d1); echo "shell at a terminal: $o"
[ "$o" = d1 ] || fail "the shell of util/m d1 at a terminal did not run the input"

ok="util/m d1: clean output, loop reaches d1 and h1, shell from a pipe and a terminal, input of the environment ignored"
# Only root reaches the containers of root Podman. It has no docker group.
[ "$ENGINE" = docker ] || pass "$ok; no docker group part: $(sudo docker --version) has no docker group"
echo "== user $u: in the docker group, no sudo right (a new login session, no terminal)"
id $u > /dev/null 2>&1 || sudo useradd -m -s /bin/bash -G docker $u || fail "useradd $u failed"
echo "$u: $(id $u)"
! sudo -u $u sudo -n true 2> /dev/null || fail "$u has a sudo right"
chmod 755 "$CHECK_DIR"; cp util/m "$CHECK_DIR/m"; chmod 755 "$CHECK_DIR/m"
o=$(sudo -i -u $u setsid -w timeout 30 "$CHECK_DIR/m" d1 hostname < /dev/null 2>&1); echo "$u: util/m d1 hostname: $o"
[ "$o" = d1 ] || fail "a user in the docker group without sudo could not enter d1"
echo "== user $v: not in the docker group, no sudo right, DOCKER_HOST = a socket of $v in front of the Docker socket"
id $v > /dev/null 2>&1 || sudo useradd -m -s /bin/bash $v || fail "useradd $v failed"
! sudo -u $v sudo -n true 2> /dev/null || fail "$v has a sudo right"
sudo socat "UNIX-LISTEN:$sock,fork,user=$v,mode=600" UNIX-CONNECT:/var/run/docker.sock 2> /dev/null &
for _ in $(seq 50); do sudo test -S "$sock" && break; sleep 0.2; done
o=$(sudo -i -u $v setsid -w timeout 30 env DOCKER_HOST=unix://$sock "$CHECK_DIR/m" d1 hostname < /dev/null 2>&1); echo "$v: DOCKER_HOST=unix://$sock util/m d1 hostname: $o"
[ "$o" = d1 ] || fail "a user without sudo who reaches the engine by DOCKER_HOST could not enter d1"
pass "$ok, a docker group user and a DOCKER_HOST user, both without sudo, enter d1"
