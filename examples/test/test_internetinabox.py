#!/usr/bin/env python3

"""
Test for internetinabox.py: two Linux bridges stand in for the libvirt
networks, network namespaces for the VMs on them. The IPv6 settings of
the host must be the same before, during and after the lab.
"""

import glob
import json
import os
import re
import subprocess
import sys
import time
import unittest
from ipaddress import ip_address, ip_network

import pytest
from mininet.examples.internetinabox import ( APP, ROUTERS, build, compose,
                                             image, stop )
from mininet.util import numCores, quietRun
from test_vmnet import DHCP, inVm, sh, vm

SRC = os.path.join( os.path.dirname( os.path.abspath( __file__ ) ), '..' )
HOME, DMZ = 'cnsh-home0', 'cnsh-dmz0'
VMS = ( 'cnsha', 'cnshb' )  # the VM stand-ins on HOME and on DMZ
WEB = ( '198.51.100.10', '2001:db8:9ec3:2:42:c6ff:fe33:640a' )
NAT64 = ip_network( '2001:db8:3380:64::/96' )

# DNS query of the type argv[3] (1 A, 28 AAAA) for argv[2] at the server
# argv[1]. Prints the address of each answer of that type.
DNS = r'''
import socket, struct, sys
server, name, qtype = sys.argv[ 1 ], sys.argv[ 2 ], int( sys.argv[ 3 ] )
s = socket.socket( socket.AF_INET, socket.SOCK_DGRAM )
s.settimeout( 10 )
q = b''.join( bytes( [ len( p ) ] ) + p.encode()
              for p in name.split( '.' ) ) + b'\0'
s.sendto( b'\x12\x34\1\0\0\1\0\0\0\0\0\0' + q + struct.pack( '>HH', qtype, 1 ),
          ( server, 53 ) )
d = s.recv( 4096 )
i = 12 + len( q ) + 4
for _ in range( struct.unpack( '>H', d[ 6:8 ] )[ 0 ] ):
    while d[ i ] and d[ i ] < 192:
        i += d[ i ] + 1
    i += 2 if d[ i ] else 1
    t, _c, _ttl, l = struct.unpack( '>HHIH', d[ i:i + 10 ] )
    if t == qtype:
        print( socket.inet_ntop( socket.AF_INET6 if t == 28 else
                                 socket.AF_INET, d[ i + 10:i + 10 + l ] ) )
    i += 10 + l
'''


def until( check, seconds ):
    "Call check until it returns a true value or the time is over"
    end = time.time() + seconds
    while True:
        result = check()
        if result or time.time() > end:
            return result
        time.sleep( 1 )


def ping( ns, addr ):
    "The TTL of the reply to one ping from the stand-in ns, or None"
    out = subprocess.run( [ 'ip', 'netns', 'exec', ns, 'ping', '-c', '1',
                            '-W', '2', addr ], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,
                          universal_newlines=True ).stdout
    m = re.search( r'ttl=(\d+)', out )
    return int( m.group( 1 ) ) if m else None


def dns( name, qtype ):
    "The answers of the lab DNS server to the home stand-in, [] if none"
    try:
        return inVm( VMS[ 0 ], sys.executable, '-c', DNS, '192.168.148.2',
                     name, str( qtype ) ).split()
    except subprocess.CalledProcessError:
        return []


def service( name, cmd ):
    "Run cmd in the Compose service name, return its output"
    return subprocess.run( [ 'docker', 'exec', 'internetinabox-%s-1' % name,
                             'sh', '-c', cmd ], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT,
                           universal_newlines=True ).stdout


def addrs6( out, prefix ):
    "The global IPv6 addresses in the output of ip -6 address in prefix"
    return [ a for a in re.findall( r'inet6 ([0-9a-f:]+)/64 scope global',
                                    out )
             if ip_address( a ) in ip_network( prefix ) ]


def podman():
    "Is Podman the engine behind the docker command?"
    return subprocess.check_output( [ 'docker', '--version' ],
                                    universal_newlines=True ).startswith(
                                        'podman' )


def nat64( addr ):
    "The NAT64 address of the IPv4 address addr"
    return str( NAT64[ int( ip_address( addr ) ) ] )


def hostState():
    """The settings of the host: IPv6 forwarding and accept_ra of each
       interface, net.ipv4.ip_forward, the IPv6 routes and global
       addresses without their lifetimes, iptables-save and ip6tables-save
       without counters, the links, the containers, the OVS bridges"""
    state = {}
    for path in sorted( glob.glob( '/proc/sys/net/ipv6/conf/*/forwarding' ) +
                        glob.glob( '/proc/sys/net/ipv6/conf/*/accept_ra' ) +
                        [ '/proc/sys/net/ipv4/ip_forward' ] ):
        with open( path ) as f:
            state[ path ] = f.read().strip()
    # A route or address from a router advertisement counts down
    lifetimes = r' expires \d+sec| +(valid|preferred)_lft \S+'
    for key, cmd in ( ( 'default routes', 'ip -6 route show default' ),
                      ( 'routes', 'ip -6 route' ),
                      ( 'addresses', 'ip -6 -o address show scope global' ) ):
        state[ key ] = re.sub( lifetimes, '', quietRun( cmd ) )
    # A table without a rule and with the policy ACCEPT changes no packet.
    # Docker leaves an empty table raw when the containers of a network end.
    for cmd in 'iptables-save', 'ip6tables-save':
        state[ cmd ] = re.sub( r'^\*\w+\n(:[A-Z]+ ACCEPT *\n)*COMMIT\n', '',
                               re.sub( r'^#.*\n|\[\d+:\d+\]', '',
                                       quietRun( cmd, shell=True ),
                                       flags=re.M ), flags=re.M )
    state[ 'links' ] = sorted( re.findall( r'^\d+: ([^:@]+)',
                                           quietRun( 'ip -o link' ), re.M ) )
    state[ 'containers' ] = sorted( quietRun(
        'docker ps -a --format {{.Names}}' ).split() )
    state[ 'OVS bridges' ] = quietRun( 'ovs-vsctl list-br' )
    return state


class testInternetinabox( unittest.TestCase ):

    net = None
    maxDiff = None

    def setUp( self ):
        self.tearDown()

    def standIns( self ):
        "Save the settings of the host, make the stand-ins, start Compose"
        # The first image build since the boot gives docker0 a link-local
        # route: build before the snapshot
        image( SRC )
        self.before = hostState()
        for br in HOME, DMZ:
            # A libvirt network without an address: a bridge with these
            # sysctls and firewall rules. A rule goes only into a filter
            # table that exists: a new table would stay after the test.
            sh( 'ip link add %s type bridge' % br )
            sh( 'sysctl -qw net.ipv6.conf.%s.disable_ipv6=1 '
                'net.ipv6.conf.%s.accept_ra=0 net.ipv6.conf.%s.autoconf=0'
                % ( br, br, br ) )
            sh( 'ip link set %s up' % br )
            for ipt in 'iptables', 'ip6tables':
                if '*filter' in self.before[ ipt + '-save' ]:
                    sh( '%s -I FORWARD -i %s -o %s -j ACCEPT'
                        % ( ipt, br, br ) )
        for name, br in zip( VMS, ( HOME, DMZ ) ):
            vm( name )
            sh( 'ip link set %s master %s' % ( name, br ) )
        compose( 'up', '-d', src=SRC )

    def tearDown( self ):
        if self.net:
            stop( self.net )
            self.net = None
        subprocess.call( [ 'docker', 'compose', '-p', 'internetinabox',
                           'down', '-t', '1' ], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL )
        for name in VMS:
            subprocess.call( 'ip netns del %s; ip link del %s' % ( name, name ),
                             shell=True, stderr=subprocess.DEVNULL )
        for br in HOME, DMZ:
            for ipt in 'iptables', 'ip6tables':
                rule = 'FORWARD -i %s -o %s -j ACCEPT' % ( br, br )
                if '-A ' + rule in quietRun( ipt + '-save', shell=True ):
                    sh( '%s -D %s' % ( ipt, rule ) )
            subprocess.call( 'ip link del ' + br, shell=True,
                             stderr=subprocess.DEVNULL )

    def assertHost( self, keys ):
        "The values of keys in hostState() are as before the test"
        now = hostState()
        self.assertEqual( { k: now.get( k ) for k in keys },
                          { k: self.before[ k ] for k in keys } )

    def lab( self ):
        "Start the lab, wait for BGP and IS-IS, return the stand-in addresses"
        self.standIns()
        start = time.time()
        net = self.net = build( HOME, DMZ, APP, src=SRC )
        print( 'build(): %.0f s' % ( time.time() - start ) )
        start = time.time()

        def routing():
            up = adj = 0
            for name, ( asn, _, _ ) in ROUTERS.items():
                if not asn:
                    continue
                try:
                    peers = json.loads( net[ name ].cmd(
                        "vtysh -c 'show bgp summary json'" ) ).values()
                except ValueError:
                    peers = []
                up += sum( p.get( 'state' ) == 'Established' for af in peers
                           for p in af.get( 'peers', {} ).values() )
                adj += len( re.findall( r'\bUp\b', net[ name ].cmd(
                    "vtysh -c 'show isis neighbor'" ) ) )
            return ( up, adj )

        result = until( lambda: routing() == ( 52, 16 ), 120 )
        print( 'BGP sessions and IS-IS adjacencies: %s after %.0f s'
               % ( routing(), time.time() - start ) )
        self.assertTrue( result )
        # IPv6 of the host as before. The exit link is the one lab link on
        # the host: it has its address and takes no router advertisement.
        self.assertHost( [ k for k in self.before
                           if k.startswith( '/proc/sys/net/ipv6/' ) ] +
                         [ 'default routes' ] )
        with open( '/proc/sys/net/ipv6/conf/uplinknat-eth0/accept_ra' ) as f:
            self.assertEqual( f.read().strip(), '0' )
        self.assertIn( 'inet6 2001:db8:3380:3::1/64', quietRun(
            'ip -6 address show dev uplinknat-eth0' ) )
        found = {}
        for ns, sub, prefix in ( ( VMS[ 0 ], '192.168.148.0/24',
                                   '2001:db8:4cbd:1::/64' ),
                                 ( VMS[ 1 ], '203.0.113.0/24',
                                   '2001:db8:9ec3:1::/64' ) ):
            sub = ip_network( sub )
            ip, router, server = inVm( ns, sys.executable, '-c', DHCP,
                                       ns + 'p' ).split()
            print( ns, 'DHCP:', ip, router, server )
            self.assertTrue( sub[ 100 ] <= ip_address( ip ) <= sub[ 199 ] )
            self.assertEqual( ( router, server ),
                              ( str( sub[ 1 ] ), str( sub[ 2 ] ) ) )
            sh( 'ip -n %s address add %s/24 dev %sp' % ( ns, ip, ns ) )
            sh( 'ip -n %s route add default via %s' % ( ns, router ) )
            slaac = until( lambda: 'default via fe80' in inVm(
                ns, 'ip', '-6', 'route' ) and addrs6( inVm(
                    ns, 'ip', '-6', 'address' ), prefix ), 20 )
            print( ns, 'SLAAC:', slaac )
            self.assertEqual( len( slaac or [] ), 1 )
            found[ ns ] = ( ip, slaac[ 0 ] )
        return found

    @pytest.mark.slow
    def testLab( self ):
        "The lab with all its parts, then the host as before"
        if podman():
            self.skipTest( 'internetinabox.py needs Docker, the engine of '
                           'this machine is Podman' )
        found = self.lab()
        net = self.net
        home, dmz = found[ VMS[ 0 ] ], found[ VMS[ 1 ] ]
        # DNS of the lab
        for name, qtype, addr in ( ( 'web.example', 1, WEB[ 0 ] ),
                                   ( 'web.example', 28, WEB[ 1 ] ),
                                   ( 't1apeer.example', 1,
                                     '100.114.185.22' ) ):
            self.assertEqual( until( lambda: dns( name, qtype ), 10 ),
                              [ addr ] )
        # 9 routers from home to dmz. The NAT of homegw: the dmz stand-in
        # sees the address of homegw at its provider, and the home network
        # has no route from the outside.
        ipt = 'ip netns exec %s iptables ' % VMS[ 1 ]
        sh( ipt + '-A INPUT -s 100.81.101.206 -p icmp --icmp-type '
            'echo-request' )
        for v in 0, 1:
            self.assertEqual( until( lambda: ping( VMS[ 0 ], dmz[ v ] ), 10 ),
                              55 )
            self.assertEqual( until( lambda: ping( VMS[ 1 ], home[ 1 ] ),
                                     10 ), 55 )
        self.assertRegex( quietRun( ipt + '-v -x -n -L INPUT' ),
                          r'(?m)^\s*[1-9]\d*\s+\d+\s.*100\.81\.101\.206' )
        self.assertIsNone( ping( VMS[ 1 ], home[ 0 ] ) )
        # The Compose network: IPv4 only for Docker, IPv6 from servergw
        self.assertEqual( quietRun( 'docker network inspect -f '
                                    '{{.EnableIPv6}} ' + APP ).strip(),
                          'false' )
        with open( '/proc/sys/net/ipv6/conf/cnet-inetbox0/accept_ra' ) as f:
            self.assertEqual( f.read().strip(), '0' )
        self.assertEqual( quietRun( 'ip -6 address show dev cnet-inetbox0 '
                                    'scope global' ), '' )

        def web():
            "The IPv6 addresses of web if it has its route from servergw"
            return ( 'proto ra' in service( 'web', 'ip -6 route show default' )
                     and addrs6( service( 'web', 'ip -6 address' ),
                                 '2001:db8::/32' ) )

        self.assertEqual( until( web, 20 ), [ WEB[ 1 ] ] )
        self.assertIn( 'default via 198.51.100.1',
                       service( 'web', 'ip route' ) )
        self.assertEqual( len( until( lambda: addrs6( service(
            'worker', 'ip -6 address' ), '2001:db8:9ec3:2::/64' ), 20 ) ), 1 )
        for v in 0, 1:
            self.assertTrue( until( lambda: ping( VMS[ 0 ], WEB[ v ] ), 10 ) )
            self.assertEqual( until( lambda: ping( VMS[ 1 ], WEB[ v ] ), 10 ),
                              63 )
        # web reaches the dmz stand-in with its own IPv6 address
        # A counter rule in the stand-in counts the echo requests by source
        ip6t = 'ip netns exec %s ip6tables ' % VMS[ 1 ]
        sh( ip6t + '-A INPUT -s %s -p ipv6-icmp --icmpv6-type echo-request'
            % WEB[ 1 ] )
        self.assertTrue( until( lambda: ' 0% packet loss' in service(
            'web', 'ping -6 -c 1 -W 2 ' + dmz[ 1 ] ), 10 ) )
        self.assertRegex( quietRun( ip6t + '-v -x -n -L INPUT' ),
                          r'(?m)^\s*[1-9]\d*\s+\d+\s.*%s' % WEB[ 1 ] )
        self.assertTrue( until( lambda: '100.113.111.10' in service(
            'web', 'getent ahostsv4 notools.example' ), 10 ) )
        compose( 'restart', 'web', src=SRC )
        start = time.time()
        self.assertEqual( until( web, 15 ), [ WEB[ 1 ] ] )
        print( 'web after restart: route and address after %.0f s'
               % ( time.time() - start ) )
        # TFTP from the lab to the service
        for url in ( 'tftp://%s/marker' % WEB[ 0 ],
                     'tftp://[%s]/marker' % WEB[ 1 ] ):
            self.assertTrue( until( lambda: 'marker of the service web' in
                                    net[ 'dhcpdns' ].cmd( 'curl -s -g ' +
                                                          url ), 10 ) )
        # The exit: the gateway of this machine, over IPv4 and over NAT64,
        # and DNS64 for an outside name. It needs a gateway that answers
        # ping and a DNS answer from the outside for this machine.
        gw = ( re.findall( r'default via (\S+)',
                           quietRun( 'ip route show default' ) ) or
               [ None ] )[ 0 ]
        if not gw or subprocess.call( [ 'ping', '-c', '1', '-W', '2', gw ],
                                      stdout=subprocess.DEVNULL ):
            print( 'exit not tested: no IPv4 gateway that answers ping' )
        else:
            self.exit( gw )
        # DNS64 is not for the names of the lab
        self.assertEqual( until( lambda: dns( 'web.example', 28 ), 10 ),
                          [ WEB[ 1 ] ] )
        # The failover: the peering link goes down, the path takes the AS
        # internet, then the link comes back
        for status, hops in ( 'down', 54 ), ( 'up', 55 ):
            net.configLinkStatus( 't1apeer', 't1bpeer', status )
            start = time.time()
            for v in 0, 1:
                self.assertEqual( until( lambda: ping(
                    VMS[ 0 ], dmz[ v ] ) == hops, 30 ), True )
            print( 'link %s: %d routers after %.0f s'
                   % ( status, 64 - hops, time.time() - start ) )
            if status == 'down':
                route = json.loads( net[ 't1aedge' ].cmd(
                    "vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24 json'" ) )
                self.assertEqual( [ p[ 'aspath' ][ 'string' ]
                                    for p in route[ 'paths' ]
                                    if p.get( 'bestpath', {} ).get(
                                        'overall' ) ],
                                  [ '64500 64499 64498' ] )
        # The CPU limit: cpu=0.25 is a quarter of all cores of the host.
        # And the host without tools.
        self.assertEqual( quietRun( 'cgget -n -v -r cpu.max /cpulimited'
                                    ).strip(),
                          '%d 100000' % ( 25000 * numCores() ) )
        self.assertEqual( net[ 'notools' ].cmd( 'command -v ip' ).strip(),
                          '' )
        for ns in VMS:
            for addr in '100.113.111.10', '2001:db8:e102:10::10':
                self.assertTrue( until( lambda: ping( ns, addr ), 10 ) )
        rules = [ l for l in quietRun( 'iptables-save' ).splitlines()
                  if 'mininet-nat:uplinknat' in l ]
        self.assertEqual( len( rules ), 4 )
        self.assertEqual( len( set( rules ) ), 4 )
        start = time.time()
        stop( net )
        self.net = None
        print( 'stop(): %.0f s' % ( time.time() - start ) )
        self.assertNotIn( 'mininet-nat:uplinknat', quietRun( 'iptables-save' ) )
        self.assertNotIn( 'cnxv', quietRun( 'ip -o link' ) )
        for br in HOME, DMZ:
            self.assertTrue( os.path.exists( '/sys/class/net/%s/bridge' % br ) )
        self.assertEqual( quietRun( 'docker compose -p internetinabox ps -q '
                                    '--status running' ).count( '\n' ), 2 )
        self.tearDown()
        self.assertHost( list( self.before ) )

    def exit( self, gw ):
        "The lab reaches the gateway gw of this machine through the exit"
        net = self.net

        def nat64rx():
            return int( re.search( r'nat64:\s*\d+\s+(\d+)', net[
                'internet' ].netCmd( 'cat /proc/net/dev' ) ).group( 1 ) )

        rx = nat64rx()
        for target in gw, nat64( gw ):
            self.assertTrue( until( lambda: ' 0% packet loss' in service(
                'web', 'ping -c 1 -W 5 ' + target ), 10 ) )
            for ns in VMS:
                self.assertTrue( until( lambda: ping( ns, target ), 10 ) )
        # tayga writes the request and the reply of each of the 3 pings
        print( 'nat64 packets received: %d' % ( nat64rx() - rx ) )
        self.assertGreaterEqual( nat64rx() - rx, 6 )
        for name in ROUTERS:
            self.assertNotIn( 'unreachable', net[ name ].netCmd(
                'ip -6 route get %s' % nat64( gw ) ) )
        # DNS64 for an outside name, if this machine resolves it
        if quietRun( 'getent ahostsv4 deb.debian.org' ):
            aaaa = until( lambda: dns( 'deb.debian.org', 28 ), 20 )
            print( 'AAAA deb.debian.org:', aaaa )
            self.assertTrue( aaaa )
            self.assertTrue( all( ip_address( a ) in NAT64 for a in aaaa ) )
        else:
            print( 'DNS64 not tested: this machine resolves no outside name' )

    def testNoVirsh( self ):
        "Without virsh, the example ends with exit code 1 and names virsh"
        p = subprocess.run( [ sys.executable, '-m',
                              'mininet.examples.internetinabox' ],
                            env=dict( os.environ, PATH='/nonexistent' ),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, timeout=60 )
        self.assertEqual( p.returncode, 1, p.stdout )
        self.assertIn( 'virsh is missing', p.stdout )

    def testPodman( self ):
        "With Podman, the example ends with exit code 1 and names Podman"
        if not podman():
            self.skipTest( 'the engine of this machine is Docker' )
        p = subprocess.run( [ sys.executable, '-m',
                              'mininet.examples.internetinabox' ],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, timeout=60 )
        self.assertEqual( p.returncode, 1, p.stdout )
        self.assertIn( 'it does not run with Podman', p.stdout )


if __name__ == '__main__':
    unittest.main()
