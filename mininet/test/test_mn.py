#!/usr/bin/env python3

"""Test the command line of mn: its choices, its version, the error
   for a busy controller port, its tests and its CLI. The test runs the
   installed mn command."""

import os
import re
import socket
import subprocess
import tempfile
import unittest
from importlib.metadata import version

import mininet.cli
from mininet.clean import cleanup

# The choices of each option of mn
CHOICES = {
    'switch': 'default lxbr ovs ovsbr ovsk',
    'host': 'cfs proc',
    'controller': 'default none ovsc remote',
    'link': 'default ovs tc',
    'topo': 'linear minimal reversed single torus tree',
}

# The removed choices and options of mn and the text of their replacement
REMOVED = {
    '--switch user': 'Use --switch ovs.',
    '--switch ivs': 'Use --switch ovs.',
    '--controller ref': 'Use --controller default.',
    '--controller nox': 'Use --controller remote.',
    '--controller ryu': 'Use --controller remote.',
    '--host rt': 'Use --host cfs.',
    '--link tcu': 'Use --link tc.',
    '--cluster': 'Containernet 4 runs a lab on one server.',
    '--placement': 'Containernet 4 runs a lab on one server.',
    '--innamespace': 'Leave it out.',
}
# The removed options that take a value
VALUES = { '--cluster': 'a,b', '--placement': 'random' }


def mn( *args, status=0 ):
    "Run mn with args, check its exit status and return its output"
    # A wide terminal: optparse does not break the lines of the help text
    env = dict( os.environ, COLUMNS='1000' )
    # A hung mn fails its test and does not stop the other tests
    p = subprocess.run( [ 'mn' ] + list( args ), env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        timeout=120,
                        universal_newlines=True )
    if p.returncode != status:
        raise AssertionError( 'mn %s: exit status %d, not %d:\n%s' % (
            ' '.join( args ), p.returncode, status, p.stdout ) )
    return p.stdout


class testMn( unittest.TestCase ):
    "Test the options of mn"

    @staticmethod
    def tearDown():
        # Remove what a failed or hung mn left behind
        cleanup()

    def testChoices( self ):
        "mn --help lists exactly the choices of each option"
        out = mn( '--help' )
        for option, choices in CHOICES.items():
            m = re.search( r'--%s=\w+\s+([\w|]+)\[,param=value' % option, out )
            self.assertTrue( m, 'no choices of --%s in:\n%s' % ( option, out ) )
            self.assertEqual( m.group( 1 ).split( '|' ), choices.split() )

    def testRemoved( self ):
        "Each removed choice and option of mn names its replacement"
        for name, use in REMOVED.items():
            with self.subTest( name=name ):
                # The error comes before mn builds the network
                args = name.split() + VALUES.get( name, '' ).split()
                out = mn( *args, '--test', 'none', status=1 )
                self.assertIn( '%s was removed in Containernet 4.0. %s See '
                               '"Removed parts and their replacements" in '
                               'README-beta.md.' % ( name, use ), out )
        out = mn( '--help' )
        for option in ( '--cluster', '--placement', '--innamespace' ):
            self.assertNotIn( option, out )

    def testVersion( self ):
        "mn --version prints the version of the installed package"
        self.assertEqual( mn( '--version' ).strip(), version( 'mininet' ) )

    def testBusyPort( self ):
        "mn stops and names the process that listens on its controller port"
        with socket.socket() as s:
            s.setsockopt( socket.SOL_SOCKET, socket.SO_REUSEADDR, 1 )
            s.bind( ( '127.0.0.1', 6653 ) )
            s.listen()
            # mn prints the exception and ends with exit status 1
            out = mn( '--controller', 'ovsc', '--test', 'build', status=1 )
        self.assertIn( 'Please shut down the controller which is running '
                       'on port 6653', out )
        self.assertIn( 'pid=%d,' % os.getpid(), out )

    def testAll( self ):
        "mn --test all starts the network one time"
        out = mn( '--test', 'all' )
        self.assertEqual( out.count( '*** Starting controller' ), 1, out )
        self.assertNotIn( 'Caught exception', out )

    def testIperfUdp( self ):
        "mn --test iperfudp runs a UDP iperf test"
        out = mn( '--test', 'iperfudp' )
        self.assertNotIn( 'Caught exception', out )
        self.assertIn( "*** Results: ['10M', '", out )

    def testSwitchCommand( self ):
        "The CLI command switch names a wrong switch and shows its usage"
        with tempfile.NamedTemporaryFile( 'w', suffix='.cli' ) as script:
            script.write( 'switch s9 stop\nswitch s1\n' )
            script.flush()
            out = mn( '--pre', script.name, '--test', 'none' )
        self.assertIn( 'invalid switch: s9\n', out )
        self.assertIn( 'switch <switch name> {start, stop}', out )

    def testCustomLinks( self ):
        "A dict links of a --custom file adds its link classes to mn"
        with tempfile.NamedTemporaryFile( 'w', suffix='.py' ) as custom:
            custom.write( 'from mininet.link import TCLink\n'
                          "links = { 'customlink': TCLink }\n" )
            custom.flush()
            out = mn( '--custom', custom.name, '--link', 'customlink',
                      '--test', 'none' )
        self.assertNotIn( 'Caught exception', out )
        self.assertIn( '*** Done', out )

    def testCliDocPrompt( self ):
        "The examples of the module text of the CLI show its prompt"
        self.assertIn( 'containernet> h2 ping h3', mininet.cli.__doc__ )
        self.assertNotIn( 'mininet>', mininet.cli.__doc__ )


if __name__ == '__main__':
    unittest.main()
