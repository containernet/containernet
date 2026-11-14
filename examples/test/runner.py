#!/usr/bin/env python

"""
Run all mininet.examples tests
 -v : verbose output
 -quick : skip tests that take more than ~30 seconds
"""

import unittest
import os
import sys
from mininet.util import ensureRoot
from mininet.clean import cleanup

class MininetTestResult( unittest.TextTestResult ):
    # Python 3.11 and later report a failure before tearDown() runs, so
    # clean up in stopTest(), which runs after tearDown()
    problems = None
    def startTest( self, test ):
        super( MininetTestResult, self ).startTest( test )
        self.problems = len( self.failures ) + len( self.errors )
    def stopTest( self, test ):
        super( MininetTestResult, self ).stopTest( test )
        if len( self.failures ) + len( self.errors ) > self.problems:
            cleanup()
        self.problems = None
    # An error in a class or module fixture comes outside of a test
    def addError( self, test, err ):
        super( MininetTestResult, self ).addError( test, err )
        if self.problems is None:
            cleanup()

class MininetTestRunner( unittest.TextTestRunner ):
    def _makeResult( self ):
        return MininetTestResult( self.stream, self.descriptions, self.verbosity )

def runTests( testDir, verbosity=1 ):
    "discover and run all tests in testDir"
    # ensure root and cleanup before starting tests
    ensureRoot()
    cleanup()
    # discover all tests in testDir
    testSuite = unittest.defaultTestLoader.discover( testDir )
    # run tests
    success = MininetTestRunner( verbosity=verbosity ).run( testSuite ).wasSuccessful()
    sys.exit( 0 if success else 1 )

if __name__ == '__main__':
    # get the directory containing example tests
    testDir = os.path.dirname( os.path.realpath( __file__ ) )
    verbosity = 2 if '-v' in sys.argv else 1
    runTests( testDir, verbosity )
