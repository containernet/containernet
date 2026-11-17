#!/usr/bin/env python3

"""Test the command line of mn: its choices.
   The test runs the installed mn command."""

import os
import re
import subprocess
import unittest

# The choices of each option of mn
CHOICES = {
    'switch': 'default ivs lxbr ovs ovsbr ovsk',
    'host': 'cfs proc rt',
    'controller': 'default none nox ovsc remote ryu',
    'link': 'default ovs tc',
    'topo': 'linear minimal reversed single torus tree',
}


def mn( *args ):
    "Run mn with args and return its output"
    # A wide terminal: optparse does not break the lines of the help text
    env = dict( os.environ, COLUMNS='1000' )
    return subprocess.run( [ 'mn' ] + list( args ), env=env, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True ).stdout


class testMn( unittest.TestCase ):
    "Test the options of mn"

    def testChoices( self ):
        "mn --help lists exactly the choices of each option"
        out = mn( '--help' )
        for option, choices in CHOICES.items():
            m = re.search( r'--%s=\w+\s+([\w|]+)\[,param=value' % option, out )
            self.assertTrue( m, 'no choices of --%s in:\n%s' % ( option, out ) )
            self.assertEqual( m.group( 1 ).split( '|' ), choices.split() )


if __name__ == '__main__':
    unittest.main()
