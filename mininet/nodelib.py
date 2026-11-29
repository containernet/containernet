"""
Node Library for Mininet

This contains additional Node types which you may find to be useful.
"""

from mininet.node import Node, Switch
from mininet.log import warn
from mininet.moduledeps import pathCheck
from mininet.util import quietRun


class LinuxBridge( Switch ):
    "Linux Bridge (with optional spanning tree)"

    nextPrio = 100  # next bridge priority for spanning tree

    def __init__( self, name, stp=False, prio=None, **kwargs ):
        """stp: use spanning tree protocol? (default False)
           prio: optional explicit bridge priority for STP"""
        self.stp = stp
        if prio is not None:
            self.prio = prio
        else:
            self.prio = LinuxBridge.nextPrio
            LinuxBridge.nextPrio += 1
        Switch.__init__( self, name, **kwargs )

    def connected( self ):
        "Are we forwarding yet?"
        if self.stp:
            return 'forwarding' in self.cmd( 'ip -d link show master', self )
        else:
            return True

    def start( self, _controllers ):
        "Start Linux bridge"
        self.cmd( 'ip link set', self, 'down' )
        self.cmd( 'ip link del', self )
        self.cmd( 'ip link add', self, 'type bridge' )
        if self.stp:
            self.cmd( 'ip link set', self, 'type bridge priority', self.prio,
                      'stp_state 1' )
        for i in self.intfList():
            if self.ownsIntfName( i ):
                self.cmd( 'ip link set', i, 'master', self )
        self.cmd( 'ip link set', self, 'up' )

    def stop( self, deleteIntfs=True ):
        """Stop Linux bridge
           deleteIntfs: delete interfaces? (True)"""
        self.cmd( 'ip link set', self, 'down' )
        self.cmd( 'ip link del', self )
        super( LinuxBridge, self ).stop( deleteIntfs )

    def dpctl( self, *args ):
        "Run bridge command"
        return self.cmd( 'bridge', *args )

    @classmethod
    def setup( cls ):
        "Check dependencies and warn about firewalling"
        pathCheck( 'bridge', moduleName='iproute2' )
        # Disable Linux bridge firewalling so that traffic can flow!
        for table in 'arp', 'ip', 'ip6':
            cmd = 'sysctl net.bridge.bridge-nf-call-%stables' % table
            out = quietRun( cmd ).strip()
            if out.endswith( '1' ):
                warn( 'Warning: Linux bridge may not work with', out, '\n' )


class LinuxRouter( Node ):
    """A Node that forwards IPv4 and IPv6 between its interfaces.
       terminate() puts the forwarding settings back"""

    keys = ( 'net.ipv4.ip_forward', 'net.ipv6.conf.all.forwarding' )

    def __init__( self, name, **params ):
        super( LinuxRouter, self ).__init__( name, **params )
        # A kernel without IPv6 has no IPv6 key: it stays out
        state = ( ( k, self.cmd( 'sysctl -n -e', k ).strip() )
                  for k in self.keys )
        self.forwardState = { k: v for k, v in state if v }

    # pylint: disable=arguments-differ
    def config( self, **params ):
        super( LinuxRouter, self ).config( **params )
        self.cmd( 'sysctl -qw', *( '%s=1' % k for k in self.forwardState ) )

    def terminate( self ):
        self.cmd( 'sysctl -qw', *( '%s=%s' % kv
                                   for kv in self.forwardState.items() ) )
        super( LinuxRouter, self ).terminate()


class NAT( Node ):
    "NAT: Provides connectivity to external network"

    def __init__( self, name, subnet='10.0/8',
                  localIntf=None, **params):
        """Start NAT/forwarding between Mininet and external network
           subnet: Mininet subnet (default 10.0/8)"""
        super( NAT, self ).__init__( name, **params )

        self.subnet = subnet
        self.localIntf = localIntf
        self.forwardState = self.cmd( 'sysctl -n net.ipv4.ip_forward' ).strip()

    def rules( self ):
        """Return the NAT rules as ( table, add option, rule ) tuples.
           Each rule has a comment with the node name, so that iptables
           -C and -D find only the rules of this node."""
        intf, subnet = self.localIntf, self.subnet
        tag = '-m comment --comment mininet-nat:%s' % self.name
        return [ ( 'filter', '-I', 'FORWARD -i %s -d %s %s -j DROP' %
                   ( intf, subnet, tag ) ),
                 ( 'filter', '-A', 'FORWARD -i %s -s %s %s -j ACCEPT' %
                   ( intf, subnet, tag ) ),
                 ( 'filter', '-A', 'FORWARD -o %s -d %s %s -j ACCEPT' %
                   ( intf, subnet, tag ) ),
                 ( 'nat', '-A',
                   "POSTROUTING -s %s '!' -d %s %s -j MASQUERADE" %
                   ( subnet, subnet, tag ) ) ]

    # pylint: disable=arguments-differ
    def config( self, **params ):
        """Configure the NAT and iptables"""

        if not self.localIntf:
            self.localIntf = self.defaultIntf()

        super( NAT, self).config( **params )

        # Install NAT rules. config() runs again when build() configures
        # the hosts after configDefault(), so add only the missing rules.
        for table, add, rule in self.rules():
            self.cmd( 'iptables -t', table, '-C', rule,
                      '|| iptables -t', table, add, rule )

        # Instruct the kernel to perform forwarding
        self.cmd( 'sysctl net.ipv4.ip_forward=1' )

    def terminate( self ):
        "Stop NAT/forwarding between Mininet and external network"
        # Remove NAT rules
        for table, _add, rule in self.rules():
            self.cmd( 'iptables -t', table, '-D', rule )
        # Put the forwarding state back to what it was
        self.cmd( 'sysctl net.ipv4.ip_forward=%s' % self.forwardState )
        super( NAT, self ).terminate()
