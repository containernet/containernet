#!/usr/bin/env python3

"""Test nodes and links: the batch startup of Open vSwitch, the Linux
   bridge, the CPU-limited host and the Docker host."""

import unittest

from mininet.clean import cleanup
from mininet.net import Mininet
from mininet.node import CPULimitedHost


class testNodes( unittest.TestCase ):
    "Test nodes and links"

    @staticmethod
    def tearDown():
        cleanup()

    def testCPUFracRefusesRT( self ):
        "setCPUFrac() refuses sched='rt' with an error"
        net = Mininet( controller=None )
        h1 = net.addHost( 'h1', cls=CPULimitedHost )
        try:
            with self.assertRaises( Exception ) as e:
                h1.setCPUFrac( .5, sched='rt' )
        finally:
            net.stop()
        self.assertIn( "sched='rt'", str( e.exception ) )


if __name__ == '__main__':
    unittest.main()
