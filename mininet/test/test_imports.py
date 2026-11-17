#!/usr/bin/env python3

"""Test the imports of the core modules."""

import subprocess
import sys
import unittest


class testImports( unittest.TestCase ):
    "Test the imports of the core modules"

    def testLinkFirst( self ):
        "mininet.link passes as the first import of mininet"
        p = subprocess.run( [ sys.executable, '-c',
                              'from mininet.link import TCLink' ],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, check=False )
        self.assertEqual( p.returncode, 0, p.stdout )


if __name__ == '__main__':
    unittest.main()
