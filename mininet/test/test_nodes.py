#!/usr/bin/env python3

"""Test nodes and links: the batch startup of Open vSwitch, the Linux
   bridge, the CPU-limited host and the Docker host."""

import re
import unittest

from mininet.clean import cleanup
from mininet.net import Containernet, Mininet
from mininet.node import CPULimitedHost, Docker

IMAGE = 'containernet_example:debian13'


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

    def testDockerZeroLimit( self ):
        "A limit of 0 keeps the limit that the container has"
        net = Containernet( controller=None )
        d1 = net.addDocker( 'd1', dimage=IMAGE, cpu_shares=512 )
        try:
            d1.update_resources( cpu_shares=0 )
            config = d1.dcli.inspect_container( d1.dc )[ 'HostConfig' ]
        finally:
            net.stop()
        self.assertEqual( ( d1.resources[ 'cpu_shares' ],
                            config[ 'CpuShares' ] ), ( 512, 512 ) )

    def testDockerDocNames( self ):
        "The update methods that the Docker docstring names exist"
        names = re.findall( r'\* (\w+)\(\.\.\.\)', Docker.__init__.__doc__ )
        self.assertTrue( names )
        for name in names:
            self.assertTrue( hasattr( Docker, name ), name )


if __name__ == '__main__':
    unittest.main()
