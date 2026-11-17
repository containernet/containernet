#!/usr/bin/env python3

"""Test the names that the code derives from node names: the default
   names of the interfaces of a link and the default datapath ids."""

import hashlib
import os
import signal
import subprocess
import sys
import unittest

from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import OVSBridge
from mininet.nodelib import LinuxBridge

IMAGE = 'containernet_example:debian13'


def timeout( _signum, _frame ):
    "Stop a test that hangs"
    raise Exception( 'the test did not end within 120 s' )


def exists( dev ):
    "Is dev a network device of the host?"
    return os.path.exists( '/sys/class/net/' + dev )


class testIntfNames( unittest.TestCase ):
    "Default interface names for long node names"

    def setUp( self ):
        signal.signal( signal.SIGALRM, timeout )
        signal.alarm( 120 )

    @staticmethod
    def tearDown():
        signal.alarm( 0 )
        cleanup()

    def checkNames( self, net ):
        "Each name fits, ends with -eth<port> and is unique in the lab"
        names = []
        for node in net.values():
            for port, intf in node.intfs.items():
                if intf.name == 'lo':
                    continue
                names.append( intf.name )
                self.assertLessEqual( len( intf.name ), 15, intf.name )
                self.assertTrue( intf.name.endswith( '-eth%d' % port ),
                                 intf.name )
        self.assertEqual( len( names ), len( set( names ) ), names )
        return names

    def lab( self, host, switch, **params ):
        """Two hosts mail-server1 and mail-server2 and the short h1 on the
           switch core-switch01"""
        net = Containernet( controller=None )
        s = net.addSwitch( 'core-switch01', cls=switch )
        h1 = host( net, 'mail-server1', ip='10.0.0.1/24', **params )
        h2 = host( net, 'mail-server2', ip='10.0.0.2/24', **params )
        h3 = host( net, 'h1', ip='10.0.0.3/24', **params )
        for h in h1, h2, h3:
            net.addLink( h, s )
        return net, ( h1, h2, h3 )

    @staticmethod
    def plain( net, name, **params ):
        "A plain host"
        return net.addHost( name, **params )

    @staticmethod
    def docker( net, name, **params ):
        "A Docker host"
        return net.addDocker( name, dimage=IMAGE, network_mode='none',
                              **params )

    def ping( self, host, switch ):
        "The hosts reach each other over the links with short names"
        net, hosts = self.lab( host, switch )
        net.start()
        try:
            names = self.checkNames( net )
            loss = net.ping( hosts )
            inside = hosts[ 0 ].cmd( 'ip -o link show' )
            first = hosts[ 0 ].intf().name
        finally:
            net.stop()
        self.assertEqual( loss, 0 )
        self.assertIn( 'h1-eth0', names )
        self.assertRegex( first, r'^mail[0-9a-f]{4}-eth0$' )
        self.assertIn( first + '@', inside )
        for name in names:
            self.assertFalse( exists( name ), name )

    def testPlainHostsOVS( self ):
        "Plain hosts with long names ping over an OVS bridge with a long name"
        self.ping( self.plain, OVSBridge )

    def testPlainHostsLinuxBridge( self ):
        "Plain hosts with long names ping over a Linux bridge"
        self.ping( self.plain, LinuxBridge )

    def testDockerHosts( self ):
        "Docker hosts with long names ping over an OVS bridge"
        self.ping( self.docker, OVSBridge )

    def testPortTen( self ):
        "A name of 10 characters keeps its form up to port 9"
        net = Containernet( controller=None )
        h = net.addHost( 'mailserver' )
        for i in range( 12 ):
            net.addLink( h, net.addSwitch( 's%d' % ( i + 1 ), cls=OVSBridge ) )
        names = self.checkNames( net )
        net.stop()
        self.assertIn( 'mailserver-eth9', names )
        self.assertNotIn( 'mailserver-eth10', names )

    def testNamesUnique( self ):
        "500 long names with 3 ports each get 1500 different names"
        from mininet.util import canonicalIntfName
        names = { canonicalIntfName( 'branch-office-router%d' % i, n )
                  for i in range( 500 ) for n in ( 0, 10, 1000 ) }
        self.assertEqual( len( names ), 1500 )
        self.assertEqual( max( len( name ) for name in names ), 15 )
        self.assertEqual( canonicalIntfName( 's1', 1 ), 's1-eth1' )

    def testNamesStable( self ):
        "Two runs give the same names"
        code = ( 'from mininet.util import canonicalIntfName as c; '
                 'print( c( "mail-server1", 0 ), c( "branch-gw01", 12 ) )' )
        outs = { subprocess.check_output(
            [ sys.executable, '-c', code ],
            env=dict( os.environ, PYTHONHASHSEED=seed ) )
            for seed in ( '1', '2' ) }
        self.assertEqual( len( outs ), 1, outs )

    def testSwitchStopDeletesPorts( self ):
        "A direct stop() of a switch with a long name deletes its ports"
        net, _hosts = self.lab( self.plain, OVSBridge )
        net.start()
        s = net[ 'core-switch01' ]
        ports = [ i.name for i in s.intfList() if i.name != 'lo' ]
        s.stop()
        left = [ p for p in ports if exists( p ) ]
        net.stop()
        self.assertEqual( left, [] )

    def testCleanup( self ):
        "mn -c removes the links with short names of a lab that did not stop"
        net, _hosts = self.lab( self.plain, OVSBridge )
        net.start()
        names = self.checkNames( net )
        before = [ n for n in names if exists( n ) ]
        cleanup()
        left = [ n for n in names if exists( n ) ]
        self.assertNotEqual( before, [] )
        self.assertEqual( left, [] )
        self.assertNotIn( 'core-switch01', subprocess.check_output(
            [ 'ovs-vsctl', 'list-br' ], universal_newlines=True ).split() )

    def testSwitchNameTooLong( self ):
        "addSwitch() refuses a name of 16 characters before the start"
        for cls in OVSBridge, LinuxBridge:
            net = Containernet( controller=None )
            with self.assertRaises( Exception ) as cm:
                net.addSwitch( 'sw-core-backbone', cls=cls, dpid='1' )
            net.stop()
            self.assertIn( 'more than 15 characters', str( cm.exception ) )
        net = Containernet( controller=None )
        net.addSwitch( 'sw-core-backbon', cls=OVSBridge, dpid='1' )
        net.stop()


def sha( name ):
    "The dpid of a hash of name"
    return hashlib.sha256( name.encode() ).hexdigest()[ :16 ]


class testDpid( unittest.TestCase ):
    "Default datapath ids of switches"

    @staticmethod
    def tearDown():
        cleanup()

    def testDescriptiveNames( self ):
        "sw-lan10 and sw-dmz10 get two ids, canonical names keep their ids"
        net = Containernet( controller=None )
        names = [ 's1', 's23', 'sw-lan10', 'sw-dmz10', 'x', 's2' ]
        for name in names:
            net.addSwitch( name, cls=OVSBridge,
                           **( { 'dpid': '2' } if name == 'x' else {} ) )
        h1 = net.addHost( 'h1', ip='10.0.0.1/24' )
        h2 = net.addHost( 'h2', ip='10.0.0.2/24' )
        net.addLink( h1, net[ 'sw-lan10' ] )
        net.addLink( net[ 'sw-lan10' ], net[ 'sw-dmz10' ] )
        net.addLink( h2, net[ 'sw-dmz10' ] )
        net.start()
        try:
            ids = [ net[ n ].dpid for n in names ]
            ovs = [ subprocess.check_output(
                [ 'ovs-vsctl', 'get', 'bridge', n,
                  'other-config:datapath-id' ],
                universal_newlines=True ).strip().strip( '"' )
                    for n in names ]
            loss = net.ping( [ h1, h2 ] )
        finally:
            net.stop()
        self.assertEqual( ids, [ '0000000000000001', '0000000000000017',
                                 '000000000000000a', sha( 'sw-dmz10' ),
                                 '0000000000000002', sha( 's2' ) ] )
        self.assertEqual( ovs, ids )
        self.assertEqual( loss, 0 )

    def testNameWithoutNumber( self ):
        "A name without a number gets an id from a hash of the name"
        net = Containernet( controller=None )
        s = net.addSwitch( 'br-lan', cls=OVSBridge )
        net.stop()
        self.assertEqual( s.dpid, sha( 'br-lan' ) )

    def testExplicitSame( self ):
        "Two switches with the same explicit dpid raise an exception"
        net = Containernet( controller=None )
        net.addSwitch( 'sa', cls=OVSBridge, dpid='5' )
        with self.assertRaises( Exception ) as cm:
            net.addSwitch( 'sb', cls=OVSBridge, dpid='0:5' )
        net.stop()
        self.assertIn( 'dpid 0000000000000005 of the switch sa',
                       str( cm.exception ) )
        self.assertNotIn( 'sb', net )


if __name__ == '__main__':
    unittest.main()
