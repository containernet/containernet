#!/usr/bin/env python3

"""
Test for scratchnet.py
"""

import unittest
import pexpect

from mininet.clean import cleanup
from mininet.util import quietRun

class testScratchNet( unittest.TestCase ):

    opts = [ "1 packets transmitted, 1 received, 0% packet loss", pexpect.EOF ]

    def pingTest( self, name ):
        "Verify that no ping packets were dropped"
        p = pexpect.spawn( 'python -m %s' % name, encoding='utf-8' )
        index = p.expect( self.opts, timeout=120 )
        self.assertEqual( index, 0 )
        p.wait()

    def testPingKernel( self ):
        self.pingTest( 'mininet.examples.scratchnet' )

    def testCleanupRemovesBridge( self ):
        "mn -c removes the bridge dp0 of a scratchnet.py that did not end"
        # Without a controller, the example waits for ever after add-br
        code = ( 'from mininet.log import setLogLevel; '
                 'from mininet.examples.scratchnet import scratchNet; '
                 'setLogLevel( "info" ); scratchNet( cname="true" )' )
        p = pexpect.spawn( 'python', [ '-c', code ], encoding='utf-8' )
        try:
            p.expect( 'Waiting for switch' )
            p.terminate( force=True )
            cleanup()
            bridges = quietRun( 'ovs-vsctl list-br' ).split()
        finally:
            quietRun( 'ovs-vsctl --if-exists del-br dp0' )
        self.assertNotIn( 'dp0', bridges )

if __name__ == '__main__':
    unittest.main()
