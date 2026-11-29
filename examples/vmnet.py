#!/usr/bin/env python3

"""
vmnet.py: attach the networks of VMs to a Containernet lab

Each argument NAME=SWITCH attaches the host device NAME to the lab switch
SWITCH with net.addExternal(). NAME is a lab NIC of this VM, the tap
device of a VM, a Linux bridge (for example of a libvirt network) or a
Docker network. Each switch is one segment with one container h<n>. The
router r1 connects all segments.

Segment n has the subnet 10.0.n.0/24: r1 has .1, h<n> has .2 and the
DHCP server has .3. --addr SWITCH=ADDRESS/PREFIX gives r1 another address
on a segment. h<n> and the DHCP server then take the next two addresses.

--dhcp SWITCH,... starts dnsmasq in a container. It gives addresses from
the upper half of the subnet of each of these segments, with r1 as the
router. It also answers DNS queries for the names h<n>.lab.

The lab containers use network_mode='none', so the lab is their only
network.

In a VM with the lab NICs enp2s0 and enp3s0 and no address on them:

    sudo env PATH="$PATH" python3 vmnet.py --dhcp s1,s2 enp2s0=s1 enp3s0=s2
"""

import argparse
from ipaddress import ip_interface

from mininet.cli import CLI
from mininet.log import info, setLogLevel
from mininet.net import Containernet
from mininet.node import OVSBridge
from mininet.nodelib import LinuxRouter
from mininet.util import quietRun

IMAGE = 'containernet_example:debian13'


def build( attachments, addr=None, dhcp=() ):
    """Build and start the lab.
       attachments: list of 'NAME=SWITCH'
       addr: dict SWITCH -> 'ADDRESS/PREFIX' of r1
       dhcp: names of the switches with lab DHCP
       returns: the running Containernet"""
    addr = addr or {}
    pairs = [ a.split( '=', 1 ) for a in attachments ]
    net = Containernet( controller=None )
    try:
        r1 = net.addHost( 'r1', cls=LinuxRouter, ip=None )
        server = net.addDocker( 'dhcp', dimage=IMAGE, ip=None,
                                network_mode='none' ) if dhcp else None
        args = []
        # Each switch once, in the order of the arguments
        for n, name in enumerate( dict.fromkeys( s for _, s in pairs ), 1 ):
            gw = ip_interface( addr.get( name, '10.0.%d.1/24' % n ) )
            prefix = '/%d' % gw.network.prefixlen
            sw = net.addSwitch( name, cls=OVSBridge )
            net.addLink( r1, sw, params1={ 'ip': str( gw ) } )
            h = net.addDocker( 'h%d' % n, dimage=IMAGE, network_mode='none',
                               ip=str( gw.ip + 1 ) + prefix,
                               defaultRoute='via %s' % gw.ip )
            net.addLink( h, sw )
            args.append( '--host-record=h%d.lab,%s' % ( n, gw.ip + 1 ) )
            if name in dhcp:
                net.addLink( server, sw,
                             params1={ 'ip': str( gw.ip + 2 ) + prefix } )
                sub = gw.network
                lo, hi = sub[ sub.num_addresses // 2 ], sub[ -2 ]
                args += [ '--dhcp-range=set:%s,%s,%s,1h' % ( name, lo, hi ),
                          '--dhcp-option=tag:%s,option:router,%s'
                          % ( name, gw.ip ) ]
        for name, switch in pairs:
            net.addExternal( name, switch )
        net.start()
    except Exception:
        net.stop()
        raise
    if server:
        for intf in server.intfNames():
            # A VM can drop a DHCP reply with a partial checksum: compute
            # the checksum in software. The image has no ethtool.
            quietRun( 'nsenter -t %d -n ethtool -K %s tx off'
                      % ( server.pid, intf ) )
            args.append( '--interface=' + intf )
        info( server.cmd( 'dnsmasq --no-resolv --domain=lab '
                          '--dhcp-leasefile=/tmp/leases ' +
                          ' '.join( args ) ) )
    return net


def main():
    "Parse the arguments and run the lab with its CLI"
    p = argparse.ArgumentParser(
        description='Attach the networks of VMs to a Containernet lab' )
    p.add_argument( 'attach', nargs='+', metavar='NAME=SWITCH' )
    p.add_argument( '--addr', action='append', default=[],
                    metavar='SWITCH=ADDRESS/PREFIX' )
    p.add_argument( '--dhcp', default='', metavar='SWITCH,...' )
    a = p.parse_args()
    setLogLevel( 'info' )
    net = build( a.attach, dict( x.split( '=', 1 ) for x in a.addr ),
                 a.dhcp.split( ',' ) if a.dhcp else () )
    CLI( net )
    net.stop()


if __name__ == '__main__':
    main()
