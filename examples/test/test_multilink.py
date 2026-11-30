#!/usr/bin/env python3

'''
Test for multiple links between nodes
validates mininet interfaces against systems interfaces
'''

import unittest
import pexpect

class testMultiLink( unittest.TestCase ):

    prompt = 'containernet>'

    def testMultiLink(self):
        p = pexpect.spawn( 'python -m mininet.examples.multilink',
                           encoding='utf-8' )
        p.expect( self.prompt )
        p.sendline( 'intfs' )
        p.expect( r's(\d): lo' )
        intfsOutput = p.before
        # parse interfaces from mininet intfs, and store them in a list
        hostToIntfs = intfsOutput.split( '\r\n' )[ 1:3 ]
        intfList = []
        for hostToIntf in hostToIntfs:
            intfList += [ intf for intf in
                          hostToIntf.split()[1].split(',') ]

        # get interfaces from system by running ip on every host
        sysIntfList = []
        opts = [ r'h(\d)-eth(\d)', self.prompt ]
        p.expect( self.prompt )

        p.sendline( 'h1 ip -br link' )
        while True:
            p.expect( opts )
            if p.after == self.prompt:
                break
            sysIntfList.append( p.after )

        p.sendline( 'h2 ip -br link' )
        while True:
            p.expect( opts )
            if p.after == self.prompt:
                break
            sysIntfList.append( p.after )

        failMsg = ( 'The systems interfaces and mininet interfaces\n'
                    'are not the same' )

        # ip lists the interfaces in the order of the kernel, which need
        # not be the order of their names
        self.assertEqual( sorted( sysIntfList ), sorted( intfList ),
                          msg=failMsg )
        p.sendline( 'exit' )
        p.wait()

if __name__ == '__main__':
        unittest.main()
