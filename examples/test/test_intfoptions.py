#!/usr/bin/env python3

"""
Test for intfoptions.py
"""

import unittest
import pexpect
import sys

class testIntfOptions( unittest.TestCase ):

    def testIntfOptions( self ):
        "verify that intf.config is correctly limiting traffic"
        p = pexpect.spawn( 'python -m mininet.examples.intfoptions ',
                           encoding='utf-8' )
        tolerance = .25  # plus or minus 25% for cloud CI tests
        opts = [ r"Results: \['([\d\.]+) .bits/sec",
                 r"Results: \['10M', '([\d\.]+) .bits/sec",
                 r"h(\d+)->h(\d+): (\d)/(\d), "
                 r"rtt min/avg/max/mdev ([\d\.]+)/([\d\.]+)/([\d\.]+)/([\d\.]+) ms",
                 pexpect.EOF ]
        seen = set()
        while True:
            index = p.expect( opts, timeout=600 )
            seen.add( index )
            if index == 0:
                BW = 10
                bw = float( p.match.group( 1 ) )
                self.assertGreaterEqual( bw, BW * ( 1 - tolerance ) )
                self.assertLessEqual( bw, BW * ( 1 + tolerance ) )
            elif index == 1:
                BW = 10
                measuredBw = float( p.match.group( 1 ) )
                loss = ( measuredBw / BW ) * 100
                self.assertGreaterEqual( loss, 50 * ( 1 - tolerance ),
                                         'loss of %d%% << 50%%' % loss )
                self.assertLessEqual( loss,  50 * ( 1 + tolerance ),
                                      'loss of %d%% >> 50%%' % loss  )
            elif index == 2:
                delay = float( p.match.group( 6 ) )
                self.assertGreaterEqual( delay, 15 * ( 1 - tolerance ) )
                self.assertLessEqual( delay,  15 * ( 1 + tolerance ) )
            else:
                break
        # An iperf() without a server report prints no matching line
        for index, name in ( ( 0, 'bandwidth' ), ( 1, 'loss' ), ( 2, 'delay' ) ):
            self.assertIn( index, seen, 'no %s measurement' % name )


if __name__ == '__main__':
    unittest.main()
