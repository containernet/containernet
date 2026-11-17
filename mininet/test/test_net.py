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

    def testStopTwice( self ):
        "A second stop() does nothing"
        net = self.lab()
        net.stop()
        net.stop()

    def testNatBeforeStart( self ):
        "addNAT() before start() gives the hosts the NAT as default route"
        net = Mininet( switch=OVSBridge, controller=None )
        h1 = net.addHost( 'h1' )
        s1 = net.addSwitch( 's1' )
        net.addLink( h1, s1 )
        nat = net.addNAT()
        net.start()
        route = h1.cmd( 'ip -color=never route show default' )
        natIP = nat.IP()
        net.stop()
        self.assertIn( 'default via %s ' % natIP, route )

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

    def testIperfUdpNoReport( self ):
        "iperf() over UDP returns when the server gets nothing"
        net = self.lab()
        net.configLinkStatus( 's1', 'h2', 'down' )
        result = net.iperf( l4Type='UDP', seconds=1 )
        waiting = net.get( 'h2' ).waiting
        net.stop()
        self.assertEqual( result[ 1 ], '' )
        self.assertFalse( waiting )

    def testIperfLateReport( self ):
        """iperf() reads a server report that comes 2 s after the end of
           the client: a filter of the server holds back each line with
           'sec' for 2 s, not the connection line, and drops it at the
           Ctrl-C of iperf()"""
        net = self.lab()
        net.get( 'h2' ).cmd( 'iperf() { stdbuf -oL iperf "$@" | ( trap exit '
                             'INT; while IFS= read -r l; do case $l in *sec*)'
                             ' sleep 2 ;; esac; echo "$l"; done ); }' )
        result = net.iperf( seconds=1 )
        net.stop()
        self.assertRegex( result[ 0 ], r'/sec$' )

    def testIperfTcpNoServer( self ):
        "iperf() over TCP stops the server when the client cannot connect"
        net = self.lab()
        net.configLinkStatus( 's1', 'h2', 'down' )
        with self.assertRaises( Exception ):
            net.iperf( seconds=1 )
        waiting = net.get( 'h2' ).waiting
        net.stop()
        self.assertFalse( waiting )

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
