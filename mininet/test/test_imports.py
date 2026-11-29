#!/usr/bin/env python3

"""Test the imports of the core modules."""

import subprocess
import sys
import unittest

import mininet.link
import mininet.node


class testImports( unittest.TestCase ):
    "Test the imports of the core modules"

    def testLinkFirst( self ):
        "mininet.link passes as the first import of mininet"
        p = subprocess.run( [ sys.executable, '-c',
                              'from mininet.link import TCLink' ],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, check=False )
        self.assertEqual( p.returncode, 0, p.stdout )

    def testRemovedClass( self ):
        "The import of a removed class names its replacement"
        for module, name, use in (
                ( 'mininet.node', 'UserSwitch', 'Use OVSSwitch.' ),
                ( 'mininet.node', 'IVSSwitch', 'Use OVSSwitch.' ),
                ( 'mininet.node', 'NOX', 'Use RemoteController or' ),
                ( 'mininet.node', 'Ryu', 'Use RemoteController or' ),
                ( 'mininet.link', 'TCULink', 'Use TCLink.' ) ):
            with self.subTest( name=name ):
                with self.assertRaises( ImportError ) as e:
                    exec( 'from %s import %s' % ( module, name ), {} )
                self.assertIn( '%s.%s was removed in Containernet 4.0. %s'
                               % ( module, name, use ), str( e.exception ) )
                self.assertIn( 'See "Removed parts and their replacements" '
                               'in README-beta.md.', str( e.exception ) )

    def testUnknownName( self ):
        "A name that never existed stays a plain AttributeError"
        for module in ( mininet.node, mininet.link ):
            with self.subTest( module=module.__name__ ):
                with self.assertRaisesRegex( AttributeError,
                                             "no attribute 'NoSuchThing'" ):
                    getattr( module, 'NoSuchThing' )
                self.assertFalse( hasattr( module, 'NoSuchThing' ) )


if __name__ == '__main__':
    unittest.main()
