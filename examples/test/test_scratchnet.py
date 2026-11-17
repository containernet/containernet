#!/usr/bin/env python3

"""
Test for scratchnet.py
"""

import unittest
import pexpect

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

if __name__ == '__main__':
    unittest.main()
