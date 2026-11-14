#!/usr/bin/env python

'''
A simple sanity check test for cluster edition
'''

import unittest
from mininet.util import pexpect

class clusterSanityCheck( unittest.TestCase ):

    prompt = 'containernet>'

    def testClusterPingAll( self ):
        p = pexpect.spawn( 'python -m mininet.examples.clusterSanity' )
        p.expect( self.prompt )
        p.sendline( 'py net.waitConnected()' )
        p.expect( self.prompt )
        p.sendline( 'pingall' )
        p.expect ( r'(\d+)% dropped' )
        percent = int( p.match.group( 1 ) ) if p.match else -1
        self.assertEqual( percent, 0 )
        p.expect( self.prompt )
        p.sendline( 'exit' )
        p.wait()


if __name__  == '__main__':
    unittest.main()
