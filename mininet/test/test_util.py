#!/usr/bin/env python3

"""Test helper functions of mininet.util and mininet.term that need no
   network."""

import unittest

from mininet.util import retry


class testRetry( unittest.TestCase ):
    "Test retry()"

    def testGiveUp( self ):
        "retry() raises an exception when each try fails"
        with self.assertRaises( Exception ):
            retry( 2, 0, lambda: False )

    def testLastTry( self ):
        "retry() accepts a success of the last try"
        calls = []

        def fn():
            calls.append( 1 )
            return len( calls ) == 3

        retry( 2, 0, fn )
        self.assertEqual( len( calls ), 3 )


if __name__ == '__main__':
    unittest.main()
