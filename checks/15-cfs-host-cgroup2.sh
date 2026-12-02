#!/bin/bash
# mn --host cfs,cpu=.5 --pin on cgroup v2: cpu.max, pinned cores, shell/popen/util/m in the host cgroup; setCPUs lists; sched=rt refused without a stale shell
. "$CHECKS/lib.sh"
trap clean_mn EXIT
grep -q '^cgroup2 /sys/fs/cgroup ' /proc/mounts || skip "/sys/fs/cgroup is not a cgroup2 mount"
n=$(grep -c processor /proc/cpuinfo)   # as numCores() counts
want_max="$((50000 * n)) 100000" want_h2=$((1 % n))
echo "cores $n: want h1 cpu.max '$want_max', h1 pinned to 0, h2 pinned to $want_h2"
out=$(root timeout 180 mn --host cfs,cpu=.5 --pin <<EOF 2>&1
sh echo CHK h1max \$(cat /sys/fs/cgroup/h1/cpu.max)
sh echo CHK cpus \$(cat /sys/fs/cgroup/h1/cpuset.cpus) \$(cat /sys/fs/cgroup/h2/cpuset.cpus)
h1 echo CHK h1shell \$(cat /proc/self/cgroup) \$(grep Cpus_allowed_list /proc/self/status)
h2 echo CHK h2shell \$(grep Cpus_allowed_list /proc/self/status)
py 'CHK popen ' + h1.popen( 'cat /proc/self/cgroup' ).communicate()[ 0 ].decode()
sh echo CHK utilm \$(bash $D/util/m h1 cat /proc/self/cgroup)
pingall
exit
EOF
)
echo "$out" | grep -E 'CHK|\(cfs|dropped|rror|xception'
v() { echo "$out" | sed -n "s/^.*CHK $1 //p" | head -n 1 | tr -d '\r'; }
[ "$(v h1max)" = "$want_max" ] || fail "h1 cpu.max is '$(v h1max)'"
[ "$(v cpus)" = "0 $want_h2" ] || fail "cpuset.cpus of h1 h2 is '$(v cpus)'"
[ "$(v h1shell)" = "0::/h1 Cpus_allowed_list: 0" ] || fail "h1 shell: '$(v h1shell)'"
[ "$(v h2shell)" = "Cpus_allowed_list: $want_h2" ] || fail "h2 shell: '$(v h2shell)'"
[ "$(v popen)" = "0::/h1" ] || fail "h1.popen() runs in '$(v popen)'"
[ "$(v utilm)" = "0::/h1" ] || fail "util/m h1 runs in '$(v utilm)'"
echo "$out" | grep -q 'Results: 0% dropped' || fail "pingall of the cfs hosts"

cat > "$CHECK_DIR/cg.py" <<'EOF'
import time
from mininet.net import Mininet
from mininet.node import CPULimitedHost
from mininet.log import setLogLevel
from mininet.util import quietRun, numCores
setLogLevel( 'warning' )
try:
    CPULimitedHost( 'h9', sched='rt' )
    print( 'CHK rt no exception' )
except Exception as e:  # pylint: disable=broad-except
    print( 'CHK rt %s' % str( e ).strip() )
time.sleep( .5 )
# the pattern is split so that the text of this file does not hold it
print( 'CHK rtshells %r' % quietRun( [ 'pgrep', '-f', 'mini' + 'net:h9$' ] ).strip() )
net = Mininet( host=CPULimitedHost, controller=None )
h1 = net.addHost( 'h1' )
net.start()
cores = '0-1' if numCores() > 1 else '0'
h1.setCPUs( [ 0, 1 ] if numCores() > 1 else [ 0 ] )
print( 'CHK list %s %s' % ( quietRun( 'cat /sys/fs/cgroup/h1/cpuset.cpus' ).strip(),
                            h1.cmd( 'grep Cpus_allowed_list /proc/self/status' ).split()[ -1 ] ) )
print( 'CHK want %s' % cores, flush=True )
h1.setCPUs( 99 )
net.stop()
EOF
out=$(root timeout 120 python3 "$CHECK_DIR/cg.py" 2>&1)
echo "$out"
echo "$(v rt)" | grep -q "CPULimitedHost has only sched='cfs'" || fail "sched=rt: '$(v rt)'"
[ "$(v rtshells)" = "''" ] || fail "sched=rt left the shell $(v rtshells)"
[ "$(v list)" = "$(v want) $(v want)" ] || fail "setCPUs list: cpuset.cpus and shell '$(v list)', want '$(v want)'"
echo "$out" | grep -q 'error: setCPUs: cpuset.cpus=99' || fail "no error line for setCPUs( 99 )"
pass "cpu.max, --pin cores, cgroup of shell/popen/util/m, setCPUs list and error, sched=rt refused"
