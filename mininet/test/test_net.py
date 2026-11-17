#!/usr/bin/env python3

"""Test methods of the class Mininet on small labs of process hosts and
   a bridge without a controller."""

import signal
import unittest

from mininet.clean import cleanup
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.topo import SingleSwitchTopo


def timeout( _signum, _frame ):
    "Stop a test that hangs"
    raise Exception( 'the test did not end within 60 s' )


class testNet( unittest.TestCase ):
    "Test methods of the class Mininet"

    def setUp( self ):
        signal.signal( signal.SIGALRM, timeout )
        signal.alarm( 60 )

    @staticmethod
    def tearDown():
        signal.alarm( 0 )
        cleanup()

    @staticmethod
    def lab():
        "Start h1 and h2 on the bridge s1"
        net = Mininet( topo=SingleSwitchTopo( 2 ), switch=OVSBridge,
                       controller=None )
        net.start()
        return net

    def testLinkNotFast( self ):
        "addLink() with fast=False makes a link that works"
        net = Mininet( controller=None )
        h1, h2 = net.addHost( 'h1' ), net.addHost( 'h2' )
        net.addLink( h1, h2, fast=False )
        net.start()
        loss = net.ping( [ h1, h2 ] )
        net.stop()
        self.assertEqual( loss, 0 )

    def testIntfIfconfig( self ):
        "The old Mininet name Intf.ifconfig() sets a link down and up"
        net = Mininet( controller=None )
        h1, h2 = net.addHost( 'h1' ), net.addHost( 'h2' )
        net.addLink( h1, h2 )
        net.start()
        h1.intf().ifconfig( 'down' )
        down = net.ping( [ h1, h2 ] )
        h1.intf().ifconfig( 'up' )
        up = net.ping( [ h1, h2 ] )
        net.stop()
        self.assertEqual( ( down, up ), ( 100, 0 ) )

    def testCpuLimitTestRefusal( self ):
        "runCpuLimitTest() refuses hosts without CPU limits before it starts"
        net = self.lab()
        with self.assertRaises( Exception ) as cm:
            net.runCpuLimitTest( cpu=0.1, duration=1 )
        jobs = net.get( 'h1' ).cmd( 'jobs -p' )
        net.stop()
        self.assertIn( 'CPULimitedHost', str( cm.exception ) )
        self.assertEqual( jobs.strip(), '' )


if __name__ == '__main__':
    unittest.main()
