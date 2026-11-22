#!/usr/bin/env python3

"""The methods that replace the SAP methods of Containernet: a node in the
   root namespace gives the host an address on a lab segment, addNAT()
   gives the lab the outside, and switch.detach() removes a port at run
   time."""

import unittest

from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import Node, OVSBridge
from mininet.util import quietRun

IMAGE = 'containernet_example:debian13'


def hostPing( ip ):
    "Return True if one ping of the host to ip gets an answer"
    return ' 0% packet loss' in quietRun( 'ping -c 1 -W 2 ' + ip )


class testSapReplacement( unittest.TestCase ):
    "Replacements of addExtSAP(), addSAPNAT() and removeExtSAP()"

    def setUp( self ):
        self.root = None
        # The NAT drops each packet to ipBase: keep a gateway of the host
        # in 10.0.0.0/8 outside of it
        self.net = Containernet( controller=None, ipBase='10.0.0.0/24' )
        self.s1 = self.net.addSwitch( 's1', cls=OVSBridge )
        self.d1 = self.net.addDocker( 'd1', dimage=IMAGE, ip='10.0.0.1/24',
                                      network_mode='none' )
        self.net.addLink( self.d1, self.s1 )

    def tearDown( self ):
        self.net.stop()
        if self.root:
            self.root.terminate()
        cleanup()

    def addRoot( self ):
        """Give the host the address 10.0.0.254 on the lab segment.
           Return the switch port of the root node"""
        self.root = Node( 'root', inNamespace=False )
        link = self.net.addLink( self.root, self.s1 )
        self.root.setIP( '10.0.0.254/24', intf=link.intf1 )
        return link.intf2

    def testRootNode( self ):
        "The host and the lab container reach each other"
        self.addRoot()
        self.net.start()
        self.assertTrue( hostPing( '10.0.0.1' ) )
        self.assertEqual( self.net.ping( [ self.d1 ],
                                         manualdestip='10.0.0.254' ), 0.0 )

    def testNat( self ):
        "The lab container reaches the gateway of the host through the NAT"
        gw = quietRun( 'ip -4 route show default' ).split()
        if 'via' not in gw:
            self.skipTest( 'the host has no default gateway' )
        gw = gw[ gw.index( 'via' ) + 1 ]
        # After the start: addNAT() sets the default route of the
        # configured container
        self.net.start()
        self.net.addNAT( ip='10.0.0.253/24' ).configDefault()
        self.assertEqual( self.net.ping( [ self.d1 ], manualdestip=gw ),
                          0.0 )

    def testDetach( self ):
        "switch.detach() removes the port of the root node at run time"
        port = self.addRoot()
        self.net.start()
        self.assertTrue( hostPing( '10.0.0.1' ) )
        ports = lambda: quietRun( 'ovs-vsctl list-ports s1' ).split()
        self.assertIn( str( port ), ports() )
        self.s1.detach( port )
        self.assertNotIn( str( port ), ports() )
        self.assertFalse( hostPing( '10.0.0.1' ) )


if __name__ == '__main__':
    unittest.main()
