#!/usr/bin/env python3

"""Docker hosts with network_mode='none': the lab link is the only network
   of a container. Its address, its routes and its DNS setting work, also
   for a container that a script adds and removes at run time."""

import re
import unittest

import docker
from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import OVSBridge

IMAGE = 'containernet_example:debian13'


def links( node ):
    "Return the interface names of node"
    out = node.cmd( 'ip -color=never -o link show' )
    return sorted( re.findall( r'^\d+: ([^:@\s]+)', out, re.M ) )


def routes( node ):
    "Return the routes of node, one line for each"
    out = node.cmd( 'ip -color=never route show' )
    return sorted( ' '.join( line.split() ) for line in out.splitlines()
                   if line.strip() )


class testNetmodeNone( unittest.TestCase ):
    "Containers without a Docker network"

    def setUp( self ):
        self.net = Containernet( controller=None )
        self.s1 = self.net.addSwitch( 's1', cls=OVSBridge )

    def tearDown( self ):
        self.net.stop()
        cleanup()

    def addDocker( self, name, **params ):
        "Add a container without a Docker network"
        return self.net.addDocker( name, dimage=IMAGE, network_mode='none',
                                   **params )

    def testLabLinkRouteDns( self ):
        "Only lo and the lab link, the lab routes and the DNS server"
        net = self.net
        d1 = self.addDocker( 'd1', ip='10.0.0.1/24',
                             defaultRoute='via 10.0.0.254',
                             dns=[ '10.0.0.53' ] )
        d2 = self.addDocker( 'd2', ip='10.0.0.2/24' )
        net.addLink( d1, self.s1 )
        net.addLink( d2, self.s1 )
        net.start()
        self.assertEqual( links( d1 ), [ 'd1-eth0', 'lo' ] )
        self.assertEqual( routes( d1 ),
                          [ '10.0.0.0/24 dev d1-eth0 proto kernel scope '
                            'link src 10.0.0.1',
                            'default via 10.0.0.254 dev d1-eth0' ] )
        self.assertEqual(
            re.findall( r'^nameserver (\S+)',
                        d1.cmd( 'cat /etc/resolv.conf' ), re.M ),
            [ '10.0.0.53' ] )
        self.assertEqual( net.ping( [ d1, d2 ] ), 0.0 )

    def testAddRemoveAtRunTime( self ):
        "A container that joins and leaves the running lab"
        net = self.net
        d1 = self.addDocker( 'd1', ip='10.0.0.1/24' )
        net.addLink( d1, self.s1 )
        net.start()
        d3 = self.addDocker( 'd3' )
        net.addLink( d3, self.s1, params1={ 'ip': '10.0.0.3/24' } )
        self.assertEqual( links( d3 ), [ 'd3-eth0', 'lo' ] )
        self.assertEqual( net.ping( [ d1 ], manualdestip='10.0.0.3' ), 0.0 )
        net.removeLink( node1=d3, node2=self.s1 )
        net.removeDocker( d3 )
        self.assertEqual(
            docker.from_env().containers.list( all=True,
                                               filters={ 'name': 'mn.d3' } ),
            [] )
        self.assertEqual( net.ping( [ d1 ], manualdestip='10.0.0.3',
                                    timeout=1 ), 100.0 )


class testDockerNetMode( unittest.TestCase ):
    "The lab default dockerNetMode of Containernet"

    @staticmethod
    def tearDown():
        cleanup()

    def testLabDefault( self ):
        """dockerNetMode='none' takes the Docker network from each host
           that gives no network_mode, a host value wins"""
        net = Containernet( controller=None, dockerNetMode='none' )
        try:
            d1 = net.addDocker( 'd1', dimage=IMAGE )
            d2 = net.addDocker( 'd2', dimage=IMAGE, network_mode='bridge' )
            self.assertEqual( links( d1 ), [ 'lo' ] )
            self.assertEqual( links( d2 ), [ 'eth0', 'lo' ] )
        finally:
            net.stop()

    def testNoLabDefault( self ):
        "Without dockerNetMode, a host keeps the Docker network"
        net = Containernet( controller=None )
        try:
            d1 = net.addDocker( 'd1', dimage=IMAGE )
            self.assertEqual( links( d1 ), [ 'eth0', 'lo' ] )
        finally:
            net.stop()


if __name__ == '__main__':
    unittest.main()
