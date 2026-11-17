#!/usr/bin/env python3

"""Test monitor() of the nodes and of the network on a lab with a process
   host and a Docker host."""

import signal
import time
import unittest

from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import OVSBridge


def timeout( _signum, _frame ):
    "Stop a test that hangs"
    raise Exception( 'monitor() did not return within 30 s' )


class testMonitor( unittest.TestCase ):
    "Test Node.monitor() and Mininet.monitor()"

    @staticmethod
    def tearDown():
        signal.alarm( 0 )
        cleanup()

    @staticmethod
    def lab():
        "Start h1 and d1 on the bridge s1, then allow 30 s"
        net = Containernet( switch=OVSBridge, controller=None )
        h1 = net.addHost( 'h1' )
        d1 = net.addDocker( 'd1', dimage='containernet_example:debian13' )
        s1 = net.addSwitch( 's1' )
        net.addLink( h1, s1 )
        net.addLink( d1, s1 )
        net.start()
        signal.signal( signal.SIGALRM, timeout )
        signal.alarm( 30 )
        return net

    def testNodeIdle( self ):
        "Node.monitor() with a timeout returns on an idle host"
        net = self.lab()
        results = []
        for host in net.hosts:
            start = time.time()
            data = host.monitor( timeoutms=500 )
            results.append( ( host.name, data, time.time() - start < 5 ) )
        signal.alarm( 0 )
        net.stop()
        self.assertEqual( results, [ ( 'h1', '', True ),
                                     ( 'd1', '', True ) ] )

    def testIdle( self ):
        "Mininet.monitor() with a timeout returns on an idle lab"
        net = self.lab()
        start = time.time()
        result = next( net.monitor( timeoutms=500 ) )
        elapsed = time.time() - start
        signal.alarm( 0 )
        net.stop()
        self.assertEqual( result, ( None, None ) )
        self.assertLess( elapsed, 5 )


if __name__ == '__main__':
    unittest.main()
