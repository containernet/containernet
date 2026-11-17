#!/usr/bin/env python3

"""A Docker host from an image without ifconfig gets its address, its MAC
   address and its link: Containernet configures interfaces with ip."""

import io
import unittest

import docker
from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import Controller

IMAGE = 'containernet_iproute:test'
# The example image without net-tools: bash, ip and ping stay
DOCKERFILE = ( b'FROM containernet_example:debian13\n'
               b'RUN dpkg --purge net-tools\n' )


class testIproute( unittest.TestCase ):
    "Interface configuration in a container without ifconfig"

    @classmethod
    def setUpClass( cls ):
        docker.from_env().images.build( fileobj=io.BytesIO( DOCKERFILE ),
                                        tag=IMAGE, rm=True )

    @classmethod
    def tearDownClass( cls ):
        docker.from_env().images.remove( IMAGE, force=True )

    def setUp( self ):
        # A secure-mode switch drops packets until it connects
        self.net = Containernet( controller=Controller, waitConnected=30 )
        self.net.addController( 'c0' )

    def tearDown( self ):
        self.net.stop()
        cleanup()

    def testAddressMacLink( self ):
        "Address, MAC address and link state of d1-eth0"
        net = self.net
        d1 = net.addDocker( 'd1', ip='10.0.0.1/24', mac='00:00:00:00:00:01',
                            dimage=IMAGE )
        d2 = net.addDocker( 'd2', ip='10.0.0.2/24', mac='00:00:00:00:00:02',
                            dimage=IMAGE )
        s1 = net.addSwitch( 's1' )
        net.addLink( d1, s1 )
        net.addLink( d2, s1 )
        net.start()
        self.assertEqual( d1.cmd( 'command -v ifconfig' ).strip(), '' )
        out = d1.cmd( 'ip -color=never address show dev d1-eth0' )
        self.assertIn( 'inet 10.0.0.1/24', out )
        self.assertIn( 'link/ether 00:00:00:00:00:01', out )
        self.assertIn( 'state UP', out )
        intf = d1.defaultIntf()
        self.assertEqual( intf.updateAddr(),
                          ( '10.0.0.1', '00:00:00:00:00:01' ) )
        self.assertTrue( intf.isUp() )
        self.assertEqual( net.ping( [ d1, d2 ] ), 0.0 )
        net.configLinkStatus( 'd1', 's1', 'down' )
        self.assertFalse( intf.isUp() )
        net.configLinkStatus( 'd1', 's1', 'up' )
        self.assertTrue( intf.isUp() )


if __name__ == '__main__':
    unittest.main()
