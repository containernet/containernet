#!/bin/bash
# Docker.updateCpuLimit() and updateMemoryLimit() at runtime change the limits that Docker and the cgroup of the container show
. "$CHECKS/lib.sh"
trap clean_mn EXIT
sudo docker image inspect containernet_example:debian13 > /dev/null 2>&1 || fail "the image containernet_example:debian13 is missing, the playbook builds it"
cat > "$CHECK_DIR/limits.py" <<'EOF'
import sys
from mininet.net import Containernet
from mininet.log import setLogLevel

setLogLevel( 'warning' )
MiB = 1024 * 1024
bad = []

def check( what, got, want ):
    print( '%s %s: %r (want %r)' % ( 'ok ' if got == want else 'BAD', what, got, want ),
           flush=True )
    if got != want:
        bad.append( what )

def hc( d ):
    return d.dcli.inspect_container( d.dc )[ 'HostConfig' ]

def cg( d, f ):
    "A cgroup file of the container, as the container sees it"
    return d.cmd( 'cat /sys/fs/cgroup/%s' % f ).strip()

net = Containernet( controller=None )
d1 = net.addDocker( 'd1', dimage='containernet_example:debian13' )
d2 = net.addDocker( 'd2', dimage='containernet_example:debian13', mem_limit=128 * MiB )
net.start()
try:
    d1.updateCpuLimit( cpu_quota=20000, cpu_period=50000 )
    h = hc( d1 )
    check( 'quota/period: inspect', ( h[ 'CpuQuota' ], h[ 'CpuPeriod' ] ), ( 20000, 50000 ) )
    check( 'quota/period: cpu.max', cg( d1, 'cpu.max' ), '20000 50000' )
    check( 'quota/period: resources',
           ( d1.resources[ 'cpu_quota' ], d1.resources[ 'cpu_period' ] ), ( 20000, 50000 ) )
    d1.updateCpuLimit( cpu_shares=512 )
    check( 'shares: inspect CpuShares', hc( d1 )[ 'CpuShares' ], 512 )
    check( 'shares: quota unchanged in cpu.max', cg( d1, 'cpu.max' ), '20000 50000' )
    d1.updateCpuLimit( cpu_shares=0 )
    check( 'shares=0 ignored: inspect', hc( d1 )[ 'CpuShares' ], 512 )
    check( 'shares=0 ignored: resources', d1.resources[ 'cpu_shares' ], 512 )
    d1.updateCpuLimit( cpu_quota=-1 )
    # Docker writes the default period with an unlimited quota: only the quota counts.
    check( 'quota=-1: cpu.max quota', cg( d1, 'cpu.max' ).split()[ 0 ], 'max' )
    d1.updateCpuLimit( cores='0' )
    check( 'cores: inspect CpusetCpus', hc( d1 )[ 'CpusetCpus' ], '0' )
    check( 'cores: Cpus_allowed_list of pid 1',
           d1.cmd( 'grep Cpus_allowed_list /proc/1/status' ).split()[ -1 ], '0' )
    # d1 has no memory limit and no swap limit from its start
    d1.updateMemoryLimit( mem_limit=64 * MiB )
    h = hc( d1 )
    check( 'd1 memory: inspect Memory', h[ 'Memory' ], 64 * MiB )
    check( 'd1 memory: memory.max', cg( d1, 'memory.max' ), str( 64 * MiB ) )
    check( 'd1 memory: resources', d1.resources[ 'mem_limit' ], 64 * MiB )
    d1.updateMemoryLimit( mem_limit=0 )
    check( 'd1 mem_limit=0 ignored: inspect', hc( d1 )[ 'Memory' ], 64 * MiB )
    check( 'd1 mem_limit=0 ignored: resources', d1.resources[ 'mem_limit' ], 64 * MiB )
    # d2 has a memory limit and Docker's swap limit (2 x memory) from its start
    swap = hc( d2 )[ 'MemorySwap' ]
    d2.updateMemoryLimit( mem_limit=96 * MiB )
    h = hc( d2 )
    check( 'd2 memory: inspect Memory', h[ 'Memory' ], 96 * MiB )
    check( 'd2 memory: memory.max', cg( d2, 'memory.max' ), str( 96 * MiB ) )
    check( 'd2 memory: swap limit kept', h[ 'MemorySwap' ], swap )
except Exception as e:  # pylint: disable=broad-except
    print( 'EXCEPTION %s: %s' % ( type( e ).__name__, e ) )
    bad.append( 'exception' )
finally:
    net.stop()
print( 'failed checks: %d' % len( bad ) )
sys.exit( 1 if bad else 0 )
EOF
root timeout 300 python3 "$CHECK_DIR/limits.py" 2>&1 || fail "a runtime limit did not reach Docker or the cgroup (BAD lines above)"
pass "CPU quota/period/shares/cpuset and memory limits changed at runtime as asked"
