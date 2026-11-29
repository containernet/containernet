#!/usr/bin/env python3

"""
internetinabox.py: a fake internet for a lab, and a showcase of
Containernet 4.x

The lab makes two libvirt networks: cnet-home (192.168.148.0/24 behind
the NAT of a home gateway) and cnet-dmz (203.0.113.0/24). VMs can attach
to both. 12 FRR routers in five autonomous systems connect them, with
eBGP between the systems and IS-IS and iBGP inside them. The Compose
project of compose_network/ joins the lab on 198.51.100.0/24. Each
network also has IPv6 from 2001:db8::/32. The router internet holds the
exit to the real internet, IPv4 only and behind two NAT steps. NAT64
and DNS64 inside the lab give the IPv6 of the lab the outside.

The example needs libvirt (virsh) and Docker Compose. It builds the
router image containernet_example:frr at its first start.

    sudo env PATH="$PATH" python3 examples/internetinabox.py
    containernet> t1aedge vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24'
    containernet> link t1apeer t1bpeer down
    containernet> exit

exit stops the lab, the Compose project and the two libvirt networks.
Ctrl-C during the start, SIGTERM and SIGHUP do the same.
doc/internetinabox.md is the guide.
"""

import io
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from contextlib import contextmanager
from ipaddress import ip_address, ip_interface, ip_network

import docker
from mininet.cli import CLI
from mininet.log import info, setLogLevel
from mininet.net import Containernet
from mininet.node import CPULimitedHost, OVSBridge
from mininet.nodelib import NAT
from mininet.util import ensureRoot, quietRun

HERE = os.path.dirname( os.path.abspath( __file__ ) )
FRR = 'containernet_example:frr'
DEBIAN = 'containernet_example:debian13'

# The libvirt networks, the bridges and the lab switches. Each libvirt
# network is a plain bridge: no address of the host, no DHCP, no NAT.
LIBVIRT = ( ( 'cnet-home', 'cnet-home0', 's1' ),
            ( 'cnet-dmz', 'cnet-dmz0', 's4' ) )
# The Docker network of the Compose project, on switch s5
APP, APPSWITCH = 'internetinabox_default', 's5'

# The routers: AS number, IPv4 and IPv6 loopback. homegw runs only static
# routes, as a home router does.
ROUTERS = {
    'homegw': ( None, None, None ),
    'accedge': ( 64496, '100.114.185.11', '2001:db8:4cbd:ff::1' ),
    'accborder': ( 64496, '100.114.185.12', '2001:db8:4cbd:ff::2' ),
    't1aedge': ( 64497, '100.114.185.21', '2001:db8:e102:ff::1' ),
    't1apeer': ( 64497, '100.114.185.22', '2001:db8:e102:ff::2' ),
    't1acore': ( 64497, '100.114.185.23', '2001:db8:e102:ff::3' ),
    't1bpeer': ( 64499, '100.114.185.31', '2001:db8:b964:ff::1' ),
    't1bedge': ( 64499, '100.114.185.32', '2001:db8:b964:ff::2' ),
    't1bcore': ( 64499, '100.114.185.33', '2001:db8:b964:ff::3' ),
    'hostborder': ( 64498, '100.114.185.41', '2001:db8:9ec3:ff::1' ),
    'servergw': ( 64498, '100.114.185.42', '2001:db8:9ec3:ff::2' ),
    'internet': ( 64500, '100.114.185.51', '2001:db8:3380:ff::1' ),
}

# The links in the order of addLink(). Toward a switch: the IPv4 and IPv6
# addresses of the node. Between two nodes: the two prefixes, the first
# node gets .1 and ::1, the second .2 and ::2.
LINKS = (
    ( 'homegw', 's1', '192.168.148.1/24', '2001:db8:4cbd:1::1/64' ),
    ( 'accedge', 'homegw', '100.81.101.204/30', '2001:db8:4cbd:3::/64' ),
    ( 'accedge', 'accborder', '100.79.67.140/30', '2001:db8:4cbd:4::/64' ),
    ( 'accedge', 's2', '100.120.191.1/24', '2001:db8:4cbd:2::1/64' ),
    ( 't1aedge', 'accborder', '100.94.203.16/30', '2001:db8:e102:1::/64' ),
    ( 't1aedge', 't1apeer', '100.125.247.96/30', '2001:db8:e102:2::/64' ),
    ( 't1aedge', 't1acore', '100.105.116.212/30', '2001:db8:e102:4::/64' ),
    ( 't1apeer', 't1acore', '100.86.124.116/30', '2001:db8:e102:3::/64' ),
    ( 't1apeer', 's3', '100.113.111.1/24', '2001:db8:e102:10::1/64' ),
    ( 't1apeer', 't1bpeer', '100.102.87.240/30', '2001:db8:e102:5::/64' ),
    ( 't1bpeer', 't1bedge', '100.125.255.196/30', '2001:db8:b964:1::/64' ),
    ( 't1bpeer', 't1bcore', '100.113.212.228/30', '2001:db8:b964:3::/64' ),
    ( 't1bedge', 't1bcore', '100.111.225.152/30', '2001:db8:b964:2::/64' ),
    ( 't1bedge', 'hostborder', '100.81.106.8/30', '2001:db8:b964:4::/64' ),
    ( 'hostborder', 'servergw', '100.103.71.176/30',
      '2001:db8:9ec3:3::/64' ),
    ( 'servergw', 's4', '203.0.113.1/24', '2001:db8:9ec3:1::1/64' ),
    ( 'servergw', 's5', '198.51.100.1/24', '2001:db8:9ec3:2::1/64' ),
    ( 'internet', 't1acore', '100.104.51.84/30', '2001:db8:3380:1::/64' ),
    ( 'internet', 't1bcore', '100.94.95.40/30', '2001:db8:3380:2::/64' ),
    ( 'uplinknat', 'internet', '100.86.66.48/30', '2001:db8:3380:3::/64' ),
    ( 'dhcpdns', 's1', '192.168.148.2/24', '2001:db8:4cbd:1::2/64' ),
    ( 'dhcpdns', 's4', '203.0.113.2/24', '2001:db8:9ec3:1::2/64' ),
    ( 'cpulimited', 's2', '100.120.191.10/24', '2001:db8:4cbd:2::10/64' ),
    ( 'notools', 's3', '100.113.111.10/24', '2001:db8:e102:10::10/64' ),
)

# Static routes: node, prefix, next hop. The next hop is the address of
# that node on the link or the switch that the two share.
ROUTES = (
    ( 'homegw', '0.0.0.0/0', 'accedge' ),
    ( 'homegw', '::/0', 'accedge' ),
    ( 'accedge', '2001:db8:4cbd:1::/64', 'homegw' ),  # delegated to home
    ( 'internet', '0.0.0.0/0', 'uplinknat' ),
    ( 'dhcpdns', '0.0.0.0/0', 'servergw' ),
    ( 'dhcpdns', '::/0', 'servergw' ),
    ( 'cpulimited', '0.0.0.0/0', 'accedge' ),
    ( 'cpulimited', '::/0', 'accedge' ),
    ( 'notools', '0.0.0.0/0', 't1apeer' ),
    ( 'notools', '::/0', 't1apeer' ),
)

# NAT64 in the router internet: the address of tayga, its IPv4 pool and
# the IPv6 prefix of the IPv4 internet
NAT64 = ( '100.79.112.1', '100.79.112.0/24', '2001:db8:3380:64::/96' )

# The Compose service web: its fixed IPv4 address from the override file,
# and the IPv6 address that SLAAC makes from its fixed MAC address
WEB = ( '198.51.100.10', '2001:db8:9ec3:2:42:c6ff:fe33:640a' )

# Ctrl-C, and the signals that main() turns into an exit
SIGNALS = { signal.SIGINT, signal.SIGTERM, signal.SIGHUP }


def isSwitch( name ):
    "Is name a switch of the lab?"
    return name[ :1 ] == 's' and name[ 1: ].isdigit()


def segments( node ):
    """The links of node in the order of its interfaces:
       { segment: ( IPv4 address, IPv6 address, peer ) }.
       A segment is a switch name or the pair of the two nodes."""
    segs = {}
    for a, b, v4, v6 in LINKS:
        if node not in ( a, b ):
            continue
        if isSwitch( b ):
            segs[ b ] = ( v4, v6, b )
            continue
        n = 1 if node == a else 2
        segs[ ( a, b ) ] = tuple(
            '%s/%d' % ( ip_network( p )[ n ], ip_network( p ).prefixlen )
            for p in ( v4, v6 ) ) + ( b if node == a else a, )
    return segs


def hop( node, peer, family ):
    "The address of peer on the segment of node and peer"
    mine = segments( node )
    for seg, addrs in segments( peer ).items():
        if seg in mine:
            return addrs[ 0 if family == 4 else 1 ].split( '/' )[ 0 ]
    raise Exception( '%s and %s share no segment' % ( node, peer ) )


def frrConf( name ):
    "The frr.conf of the router name"
    asn, lo4, lo6 = ROUTERS[ name ]
    mates = [ r for r in ROUTERS if r != name and asn and
              ROUTERS[ r ][ 0 ] == asn ]
    isis = 'AS%s' % asn
    out = [ 'frr defaults traditional', 'hostname ' + name,
            'log file /var/log/frr/frr.log informational' ]
    for node, prefix, peer in ROUTES:
        if node == name:
            v = ip_network( prefix ).version
            out.append( '%s route %s %s' % ( 'ip' if v == 4 else 'ipv6',
                                             prefix, hop( name, peer, v ) ) )
    # BGP: the neighbors, and the prefixes of the loopbacks, the static
    # routes, the links and NAT64
    nbrs = []
    nets = [ lo4 + '/32', lo6 + '/128' ] if asn else []
    nets += [ p for n, p, _ in ROUTES if n == name ]
    if name == 'internet':
        nets.append( NAT64[ 2 ] )
    for i, ( v4, v6, peer ) in enumerate( segments( name ).values() ):
        out.append( 'interface %s-eth%d' % ( name, i ) )
        if peer in mates:
            out += [ ' ip router isis ' + isis, ' ipv6 router isis ' + isis,
                     ' isis network point-to-point' ]
        if peer in [ APPSWITCH ] + [ s for _, _, s in LIBVIRT ]:
            # Router advertisements to the VMs and the Compose services
            out += [ ' no ipv6 nd suppress-ra',
                     ' ipv6 nd prefix %s' % ip_interface( v6 ).network,
                     ' ipv6 nd ra-interval 10', ' ipv6 nd ra-lifetime 30' ]
        if peer != 'uplinknat':
            # The exit link stays out of BGP: no lab packet goes to
            # the host by this route
            nets += [ str( ip_interface( a ).network ) for a in ( v4, v6 ) ]
        if peer in ROUTERS and ROUTERS[ peer ][ 0 ] not in ( None, asn ):
            nbrs += [ ( hop( name, peer, v ), ROUTERS[ peer ][ 0 ], False )
                      for v in ( 4, 6 ) ]
    if not asn:
        return '\n'.join( out ) + '\n'
    if mates:
        # The system ID of the NET holds the IPv4 loopback in 12 digits
        d = ''.join( '%03d' % int( o ) for o in lo4.split( '.' ) )
        out += [ 'interface lo', ' ip router isis ' + isis,
                 ' ipv6 router isis ' + isis, ' isis passive',
                 'router isis ' + isis, ' is-type level-2-only',
                 ' metric-style wide',
                 ' net 49.0001.%s.%s.%s.00' % ( d[ :4 ], d[ 4:8 ], d[ 8: ] ) ]
        nbrs += [ ( ROUTERS[ m ][ v ], asn, True ) for m in mates
                  for v in ( 1, 2 ) ]
    out += [ 'router bgp %d' % asn, ' bgp router-id ' + lo4,
             ' no bgp ebgp-requires-policy', ' no bgp default ipv4-unicast',
             ' timers bgp 3 9' ]
    for addr, remote, ibgp in nbrs:
        out += [ ' neighbor %s remote-as %d' % ( addr, remote ),
                 ' neighbor %s advertisement-interval 0' % addr ]
        if ibgp:
            out.append( ' neighbor %s update-source lo' % addr )
    for v, family in ( 4, 'ipv4' ), ( 6, 'ipv6' ):
        out.append( ' address-family %s unicast' % family )
        out += [ '  network ' + n for n in nets
                 if ip_network( n ).version == v ]
        for addr, _, ibgp in nbrs:
            if ip_address( addr ).version == v:
                out.append( '  neighbor %s activate' % addr )
                if ibgp:
                    out.append( '  neighbor %s next-hop-self' % addr )
        out.append( ' exit-address-family' )
    return '\n'.join( out ) + '\n'


def put( node, path, files ):
    "Write files { name: text } into the directory path of a Docker host"
    data = io.BytesIO()
    with tarfile.open( fileobj=data, mode='w' ) as tar:
        for name, text in files.items():
            raw = text.encode()
            entry = tarfile.TarInfo( name )
            entry.size, entry.mode = len( raw ), 0o644
            tar.addfile( entry, io.BytesIO( raw ) )
    node.dcli.put_archive( node.did, path, data.getvalue() )


def resolvers():
    "The IPv4 DNS servers of this machine, without the local stub"
    for path in '/etc/resolv.conf', '/run/systemd/resolve/resolv.conf':
        try:
            with open( path ) as f:
                found = [ a for a in re.findall( r'^nameserver\s+(\S+)',
                                                 f.read(), re.M )
                          if '.' in a and not a.startswith( '127.' ) ]
        except OSError:
            found = []
        if found:
            return found
    return []


def image( src=HERE ):
    "Build the router image from Dockerfile.frr if it is missing"
    if subprocess.call( [ 'docker', 'image', 'inspect', FRR ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL ):
        info( '*** Building %s, this can take some minutes\n' % FRR )
        subprocess.check_call( [ 'docker', 'build', '-t', FRR, '-f',
                                 'Dockerfile.frr', '.' ],
                               cwd=os.path.join( src, 'example-containers' ) )


def compose( *args, src=HERE, **kwargs ):
    "Run docker compose on the Compose example with the override of the lab"
    subprocess.check_call( [ 'docker', 'compose', '-f', 'compose.yaml', '-f',
                             'internetinabox.yaml' ] + list( args ),
                           cwd=os.path.join( src, 'compose_network' ),
                           **kwargs )


def guard( app, devs ):
    """Stop before the first router advertisement of the lab unless the
       host takes nothing from it on each device of devs"""
    if docker.from_env().networks.get( app ).attrs[ 'EnableIPv6' ]:
        raise Exception( 'internetinabox: the Docker network %s has IPv6. '
                         'Docker then turns on IPv6 forwarding of this '
                         'machine' % app )
    for dev in devs:
        conf = '/proc/sys/net/ipv6/conf/%s/' % dev
        values = [ open( conf + k ).read().strip() if os.path.exists( conf )
                   else '1' for k in ( 'disable_ipv6', 'accept_ra' ) ]
        if values[ 0 ] != '1' and values[ 1 ] != '0':
            raise Exception( 'internetinabox: the device %s takes router '
                             'advertisements (accept_ra %s). This machine '
                             'would take a route from the lab'
                             % ( dev, values[ 1 ] ) )


def build( home, dmz, app, src=HERE ):
    """Build and start the lab.
       home, dmz: the bridges of the two libvirt networks
       app: the Docker network of the Compose project
       src: the directory of the examples, for the image build
       returns: the running Containernet"""
    image( src )
    net = Containernet( controller=None )
    try:
        # stop() removes only the parts that net holds: a signal waits
        # while a container, a cgroup or a link is made
        with deferred():
            addNodes( net, home, dmz )
        net.start()
        # An attachment after the start
        net.addExternal( app, APPSWITCH )
        guard( app, list( net.externals ) + [ 'uplinknat-eth0' ] )
        accept( net.externals )
        configure( net )
    except BaseException:
        # Also Ctrl-C and the signals of main()
        stop( net )
        raise
    return net


def addNodes( net, home, dmz ):
    "The nodes and links of the lab, and the two libvirt bridges"
    # zebra and mgmtd of FRR end at their start without SYS_ADMIN. The
    # containers are not privileged. internet needs the tun device of
    # tayga.
    for name in ROUTERS:
        net.addDocker( name, dimage=FRR, ip=None, network_mode='none',
                       cap_add=[ 'sys_admin' ],
                       devices=[ '/dev/net/tun:/dev/net/tun:rw' ]
                       if name == 'internet' else [] )
    net.addDocker( 'dhcpdns', dimage=DEBIAN, ip=None, network_mode='none' )
    net.addDocker( 'notools', dimage='debian:13', ip=None,
                   network_mode='none' )
    net.addHost( 'cpulimited', cls=CPULimitedHost, cpu=0.25, ip=None )
    exitNet = [ v4 for a, _, v4, _ in LINKS if a == 'uplinknat' ][ 0 ]
    net.addHost( 'uplinknat', cls=NAT, inNamespace=False, ip=None,
                 subnet=exitNet )
    for n in range( 1, 6 ):
        net.addSwitch( 's%d' % n, cls=OVSBridge )
    for a, b, _, _ in LINKS:
        # A switch port has no address: Open vSwitch leaves out a port
        # with an address
        seg = b if isSwitch( b ) else ( a, b )
        net.addLink( a, b, params1={ 'ip': segments( a )[ seg ][ 0 ] },
                     params2={} if isSwitch( b ) else
                     { 'ip': segments( b )[ seg ][ 0 ] } )
    # The exit link is the one lab link in the namespace of the host. The
    # host takes no router advertisement on it.
    quietRun( 'sysctl -qw net.ipv6.conf.uplinknat-eth0.accept_ra=0' )
    for bridge, ( _, _, switch ) in zip( ( home, dmz ), LIBVIRT ):
        net.addExternal( bridge, switch )


@contextmanager
def deferred():
    "Hold Ctrl-C, SIGTERM and SIGHUP until the end of the block"
    held = []
    old = { s: signal.signal( s, lambda s, _: held.append( s ) )
            for s in SIGNALS }
    try:
        yield
    finally:
        for s, handler in old.items():
            signal.signal( s, handler )
        for s in held[ :1 ]:
            signal.raise_signal( s )


@contextmanager
def shielded():
    """Ignore Ctrl-C, SIGTERM and SIGHUP in the block. Each command that
       the block starts inherits this, so that a Ctrl-C of the terminal
       stops no command of the stop"""
    old = { s: signal.signal( s, signal.SIG_IGN ) for s in SIGNALS }
    try:
        yield
    finally:
        for s, handler in old.items():
            signal.signal( s, handler )


def accept( bridges, add=True ):
    """With br_netfilter, the bridged frames of the lab pass iptables and
       ip6tables. Add the rules that accept them, or remove them: in the
       table filter for each bridge, and in the table raw for the frames
       to the Compose network, before the rules of Docker that drop a
       frame to a container from another interface. A rule goes only into
       a table that exists."""
    app = ip_interface( segments( 'servergw' )[ APPSWITCH ][ 0 ] ).network
    for ipt in 'iptables', 'ip6tables':
        conf = '/proc/sys/net/bridge/bridge-nf-call-' + ipt
        calls = os.path.exists( conf ) and open( conf ).read().strip() == '1'
        saved = quietRun( ipt + '-save', shell=True )
        rules = [ ( 'filter', 'FORWARD -i %s -o %s' % ( b, b ) )
                  for b in bridges ]
        if ipt == 'iptables':
            rules.append( ( 'raw', 'PREROUTING -d %s -m physdev '
                            '--physdev-is-in' % app ) )
        for table, rule in rules:
            rule += ' -m comment --comment internetinabox -j ACCEPT'
            there = '-A ' + rule in saved
            if add and calls and not there and '*' + table in saved:
                quietRun( '%s -t %s -I %s' % ( ipt, table, rule ) )
            elif not add and there:
                quietRun( '%s -t %s -D %s' % ( ipt, table, rule ) )


def stop( net ):
    """Stop the lab, also after a signal: end the command that the signal
       left in a shell, net.stop(), remove the rules of accept(). No signal
       stops the stop or one of its commands."""
    with shielded():
        for node in net.values():
            if node.shell and node.waiting:
                node.sendInt()
                end = time.time() + 10
                while node.waiting and time.time() < end:
                    node.monitor( timeoutms=1000 )
                node.waiting = False
        net.stop()
        accept( net.externals, add=False )


def configure( net ):
    "IPv6, the routes, the NAT steps, DNS64 and NAT64, FRR and dnsmasq"
    # The link parameter ip holds one address: IPv6 comes after the start.
    # Linux removes the IPv6 addresses of a link that goes down, unless
    # keep_addr_on_down is set. A node that is not a router forwards
    # nothing and takes no router advertisement: dhcpdns is on two
    # networks. uplinknat is in the namespace of the host.
    for name in dict.fromkeys( n for link in LINKS for n in link[ :2 ]
                               if not isSwitch( n ) ):
        intfs = [ '%s-eth%d' % ( name, i )
                  for i in range( len( segments( name ) ) ) ]
        if name in ROUTERS:
            net[ name ].netCmd(
                'sysctl -qw net.ipv6.conf.all.keep_addr_on_down=1' )
        elif name != 'uplinknat':
            net[ name ].netCmd(
                'sysctl -qw net.ipv6.conf.all.keep_addr_on_down=1 '
                'net.ipv4.ip_forward=0 ' + ' '.join(
                    'net.ipv6.conf.%s.accept_ra=0' % i for i in intfs ) )
        for intf, ( _, v6, _ ) in zip( intfs, segments( name ).values() ):
            net[ name ].netCmd( 'ip -6 address add %s dev %s nodad'
                                % ( v6, intf ) )
    for name, ( asn, lo4, lo6 ) in ROUTERS.items():
        node = net[ name ]
        node.netCmd( 'sysctl -qw net.ipv4.ip_forward=1 '
                     'net.ipv6.conf.all.forwarding=1' )
        if asn:
            node.netCmd( 'ip address add %s/32 dev lo && '
                         'ip -6 address add %s/128 dev lo' % ( lo4, lo6 ) )
    for name, prefix, peer in ROUTES:
        if name not in ROUTERS:
            v = ip_network( prefix ).version
            net[ name ].netCmd( 'ip -%d route add %s via %s'
                                % ( v, prefix, hop( name, peer, v ) ) )
    # The first NAT step: homegw masquerades the home network to its
    # provider. IPv6 of the home network is routed.
    home4 = segments( 'homegw' )[ 's1' ][ 0 ]
    net[ 'homegw' ].netCmd(
        'iptables -t nat -A POSTROUTING -s %s -o homegw-eth1 -j MASQUERADE'
        % ip_interface( home4 ).network )
    # The exit carries IPv4 only, for two reasons. The lab changes no IPv6
    # setting of this machine: IPv6 to the outside would need IPv6
    # forwarding of the host, and that drops the IPv6 default route that
    # the host learns from router advertisements. And the lab works where
    # the home or work network has no working IPv6. NAT64 and DNS64 in
    # internet give the IPv6 clients of the lab each outside name. The
    # router internet masquerades the lab to the exit link, and uplinknat
    # masquerades the exit link to this machine: two NAT steps.
    inet = net[ 'internet' ]
    inet.netCmd( 'iptables -t nat -A POSTROUTING -o internet-eth2 '
                 '-j MASQUERADE' )
    forward = ''.join( '  forward-addr: %s\n' % a for a in resolvers() )
    put( inet, '/etc', {
        'tayga.conf': 'tun-device nat64\nipv4-addr %s\nprefix %s\n'
                      'dynamic-pool %s\ndata-dir /var/lib/tayga\n'
                      % ( NAT64[ 0 ], NAT64[ 2 ], NAT64[ 1 ] ),
        # Without a DNS server of the host, unbound asks the root servers
        'unbound/lab.conf': 'server:\n  interface: %s\n'
        '  access-control: 0.0.0.0/0 allow\n'
        '  username: ""\n  chroot: ""\n  pidfile: ""\n  do-ip6: no\n'
        '  module-config: "dns64 iterator"\n  dns64-prefix: %s\n'
        '  dns64-ignore-aaaa: .\n' % ( ROUTERS[ 'internet' ][ 1 ], NAT64[ 2 ] )
        + ( 'forward-zone:\n  name: "."\n' + forward if forward else '' ) } )
    inet.cmd( 'tayga --mktun -c /etc/tayga.conf' )
    inet.netCmd( 'ip link set nat64 up && ip route add %s dev nat64 && '
                 'ip -6 route add %s dev nat64' % ( NAT64[ 1 ], NAT64[ 2 ] ) )
    inet.cmd( 'tayga -c /etc/tayga.conf && unbound -c /etc/unbound/lab.conf' )
    info( '*** Starting FRR in %d routers\n' % len( ROUTERS ) )
    for name, ( asn, _, _ ) in ROUTERS.items():
        node = net[ name ]
        put( node, '/etc/frr', {
            'frr.conf': frrConf( name ),
            'vtysh.conf': 'service integrated-vtysh-config\n' } )
        if asn:
            node.cmd( "sed -i -e 's/^bgpd=no/bgpd=yes/' "
                      "-e 's/^isisd=no/isisd=yes/' /etc/frr/daemons" )
        info( node.cmd( '/usr/lib/frr/frrinit.sh start' ) )
    dhcpdns( net[ 'dhcpdns' ] )


def dhcpdns( server ):
    """dnsmasq: DHCPv4, router advertisements with the prefix and the DNS
       server, and DNS for the names <node>.example"""
    args = [ '--no-resolv', '--server=' + ROUTERS[ 'internet' ][ 1 ],
             '--local=/example/', '--domain=example', '--enable-ra',
             '--dhcp-leasefile=/tmp/leases',
             '--host-record=web.example,%s,%s' % WEB ]
    # A router has the name of its loopback, another node the name of its
    # first address
    for name in list( ROUTERS ) + [ 'dhcpdns', 'cpulimited', 'notools' ]:
        asn, lo4, lo6 = ROUTERS.get( name, ( None, None, None ) )
        if not asn:
            lo4, lo6, _ = list( segments( name ).values() )[ 0 ]
        args.append( '--host-record=%s.example,%s,%s'
                     % ( name, lo4.split( '/' )[ 0 ], lo6.split( '/' )[ 0 ] ) )
    for i, ( switch, ( v4, _, _ ) ) in enumerate(
            segments( server.name ).items() ):
        intf = '%s-eth%d' % ( server.name, i )
        sub = ip_interface( v4 ).network
        gw = [ a for a, b, _, _ in LINKS if b == switch and a in ROUTERS ][ 0 ]
        # The routers give the route. dnsmasq gives the DNS server, its
        # router advertisements have the router lifetime 0. Both give the
        # prefix.
        args += [ '--interface=' + intf,
                  '--dhcp-range=set:%s,%s,%s,1h' % ( switch, sub[ 100 ],
                                                     sub[ 199 ] ),
                  '--dhcp-option=tag:%s,option:router,%s'
                  % ( switch, hop( server.name, gw, 4 ) ),
                  '--dhcp-range=::,constructor:%s,ra-only' % intf,
                  '--ra-param=%s,10,0' % intf ]
        # A VM can drop a DHCP reply with a partial checksum: compute the
        # checksum in software, as vmnet.py does
        server.netCmd( 'ethtool -K %s tx off' % intf )
    info( server.cmd( 'dnsmasq ' + ' '.join( args ) ) )


def virsh( *args, **kwargs ):
    "Run virsh on the system connection"
    return subprocess.call( [ 'virsh', '-c', 'qemu:///system' ] + list( args ),
                            **kwargs )


def leave( signum, _frame ):
    "SIGTERM and SIGHUP: stop all, as Ctrl-C does"
    sys.exit( 'internetinabox: stopped by signal %d' % signum )


def main():
    "Make the libvirt networks, start the Compose project, run the lab"
    setLogLevel( 'info' )
    ensureRoot()
    if shutil.which( 'docker' ) and subprocess.check_output(
            [ 'docker', '--version' ],
            universal_newlines=True ).startswith( 'podman' ):
        sys.exit( 'internetinabox: the example needs Docker, it does not '
                  'run with Podman. See doc/internetinabox.md' )
    for cmd in 'virsh', 'docker':
        if not shutil.which( cmd ):
            sys.exit( 'internetinabox: %s is missing. The example needs '
                      'libvirt and Docker Compose, see '
                      'doc/internetinabox.md' % cmd )
    if subprocess.call( [ 'docker', 'compose', 'version' ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL ):
        sys.exit( 'internetinabox: the command docker compose is missing. '
                  'The example needs Docker Compose, see '
                  'doc/internetinabox.md' )
    for sig in signal.SIGTERM, signal.SIGHUP:
        signal.signal( sig, leave )
    for name, _, _ in LIBVIRT:
        if not virsh( 'net-info', name, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL ):
            sys.exit( 'internetinabox: the libvirt network %s exists. '
                      'Remove it with: virsh net-destroy %s; virsh '
                      'net-undefine %s' % ( name, name, name ) )
    made = []
    try:
        for name, bridge, _ in LIBVIRT:
            xml = ( "<network ipv6='yes'><name>%s</name><bridge name='%s' "
                    "stp='on' delay='0'/></network>" % ( name, bridge ) )
            subprocess.run( [ 'virsh', '-c', 'qemu:///system', 'net-define',
                              '/dev/stdin' ], input=xml, check=True,
                            universal_newlines=True )
            made.append( name )
            if virsh( 'net-start', name ):
                raise Exception( 'internetinabox: virsh net-start %s failed'
                                 % name )
        # A stopped compose up can leave a container that compose down
        # does not see: compose up ends before a signal acts
        with deferred():
            compose( 'up', '-d', start_new_session=True )
        net = build( LIBVIRT[ 0 ][ 1 ], LIBVIRT[ 1 ][ 1 ], APP )
        try:
            CLI( net )
        finally:
            stop( net )
    finally:
        # docker compose handles Ctrl-C itself, so it and virsh get a
        # session without the terminal
        with shielded():
            try:
                compose( 'down', '-t', '1', start_new_session=True )
            finally:
                for name in made:
                    virsh( 'net-destroy', name, stderr=subprocess.DEVNULL,
                           start_new_session=True )
                    virsh( 'net-undefine', name, start_new_session=True )


if __name__ == '__main__':
    main()
