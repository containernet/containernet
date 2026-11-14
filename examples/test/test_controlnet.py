#!/usr/bin/env python

"""
Test for controlnet.py
"""

import unittest
from mininet.util import pexpect

from sys import stdout

class testControlNet( unittest.TestCase ):

    prompt = 'containernet>'

    def testPingall( self ):
        "Simple pingall test that verifies 0% packet drop in data network"
        p = pexpect.spawn( 'python -m mininet.examples.controlnet', logfile=stdout)
        p.expect( self.prompt )
        p.sendline( 'pingall' )
        p.expect ( r'(\d+)% dropped' )
        percent = int( p.match.group( 1 ) ) if p.match else -1
        self.assertEqual( percent, 0 )
        p.expect( self.prompt )
        p.sendline( 'exit' )
        p.wait()

    def testFailover( self ):
        "Kill controllers and verify that switch, s1, fails over properly"
        p = pexpect.spawn( 'python -m mininet.examples.controlnet', logfile=stdout )
        p.expect( self.prompt )
        # Read the log from its start: the first connection can be more
        # than the 10 lines back that a plain "tail -f" shows
        lp = pexpect.spawn( 'tail -n +1 -f /tmp/s1-ofp.log', logfile=stdout )
        lp.expect( r'tcp:\d+\.\d+\.\d+\.(\d+):\d+: connected' )
        # Start from the first controller in the log. It is not always
        # c0: s1 can miss c0 at startup
        ip = int( lp.match.group( 1 ) )
        for _ in range( 2 ):
            # Controller cN has the address 192.168.123.N+1
            p.sendline( 'c%d ifconfig c%d-eth0 down' % ( ip - 1, ip - 1 ) )
            p.expect( self.prompt )
            lp.expect( r'tcp:\d+\.\d+\.\d+\.(\d+):\d+: connected' )
            # ofprotocol uses at most 3 controllers (MAX_CONTROLLERS), so
            # s1 tries c0, c1 and c2 in order and then starts again at c0
            expected = ip % 3 + 1
            ip = int( lp.match.group( 1 ) )
            self.assertEqual( expected, ip )
        p.sendline( 'exit' )
        p.wait()

if __name__ == '__main__':
    unittest.main()
