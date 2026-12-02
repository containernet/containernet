#!/bin/bash
# addLink() attaches a link to an OVS switch only after its start(), also for a subclass with its own start(); a link added at runtime carries traffic; stop() and net.stop() clear the started flag
. "$CHECKS/lib.sh"
trap clean_mn EXIT
cat > "$CHECK_DIR/link.py" <<'EOF'
import sys
from mininet.net import Mininet
from mininet.node import OVSSwitch
from mininet.log import setLogLevel
from mininet.util import quietRun
setLogLevel( 'warning' )
bad = []
def check( what, got, want ):
    print( '%s %s: %r (want %r)' % ( 'ok ' if got == want else 'BAD', what, got, want ),
           flush=True )
    if got != want:
        bad.append( what )

calls = []
origAttach = OVSSwitch.attach
def attach( self, intf ):
    calls.append( str( intf ) )
    return origAttach( self, intf )
OVSSwitch.attach = attach

class OwnStartSwitch( OVSSwitch ):
    "An OVS switch with its own start(), as code outside the tree may have"
    def start( self, controllers ):
        self.cmd( 'ovs-vsctl --if-exists del-br', self, '-- add-br', self,
                  '-- set bridge', self, 'fail_mode=standalone' )
        for intf in self.intfList():
            if self.ports[ intf ] and not intf.IP():
                self.cmd( 'ovs-vsctl add-port', self, intf )
                self.cmd( 'ip link set', intf, 'up' )

def ping( net, a, b ):
    return min( net.ping( [ a, b ], timeout=1 ) for _ in range( 3 ) )

for cls in OVSSwitch, OwnStartSwitch:
    n = cls.__name__
    del calls[ : ]
    net = Mininet( switch=cls, controller=None )
    h1, h2 = net.addHost( 'h1' ), net.addHost( 'h2' )
    s1 = net.addSwitch( 's1', failMode='standalone' )
    net.addLink( h1, s1 )
    net.addLink( h2, s1 )
    check( n + ' attach() calls before start', calls, [] )
    net.start()
    check( n + ' started after net.start()', s1.started, True )
    h3 = net.addHost( 'h3' )
    link = net.addLink( h3, s1 )
    h3.configDefault()
    check( n + ' attach() of the runtime link', calls, [ link.intf2.name ] )
    check( n + ' runtime port in the bridge',
           link.intf2.name in quietRun( 'ovs-vsctl list-ports s1' ).split(), True )
    check( n + ' ping h1 h3 over the runtime link', ping( net, h1, h3 ), 0.0 )
    s1.stop( deleteIntfs=False )
    check( n + ' started after s1.stop()', s1.started, False )
    s1.start( [] )
    check( n + ' started after s1.start()', s1.started, True )
    net.stop()
    check( n + ' started after net.stop()', s1.started, False )
print( 'failed checks: %d' % len( bad ) )
sys.exit( 1 if bad else 0 )
EOF
root timeout 240 python3 "$CHECK_DIR/link.py" 2>&1 || fail "a started flag or runtime link is wrong (BAD lines above)"
pass "no attach() before start, runtime link attached and pinging, flag follows start/stop, for OVSSwitch and a subclass"
