#!/usr/bin/env python3

"""net.addExternal( name, switch ) attaches a host device that exists
   before the lab: a plain interface, a Linux bridge or a Docker network.
   A veth pair, a Linux bridge and a Docker network stand in for the
   devices of a VM or a Compose project."""

import os
import re
import subprocess
import sys
import unittest

from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import OVSBridge
from mininet.nodelib import LinuxBridge

IMAGE = 'containernet_example:debian13'
NS = 'cnxt'          # network namespace of the far end
NS2 = 'cnxtp'        # namespace of a second far end
BRIDGE = 'cnxtbr'    # Linux bridge
DNET = 'cnxtnet'     # Docker network
DPEER = 'cnxt-peer'  # container on the Docker network
DMV = 'cnxtmv'       # Docker network with the driver macvlan


def sh( cmd ):
    "Run a shell command, raise on failure"
    subprocess.check_call( cmd, shell=True )


def quiet( cmd ):
    "Run a shell command, ignore its output and its failure"
    subprocess.call( cmd, shell=True, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL )


def exists( dev ):
    "Is dev a network device of the host?"
    return os.path.exists( '/sys/class/net/' + dev )


def veths():
    "Return the veth ends of addExternal() on the host"
    out = subprocess.check_output( [ 'ip', '-o', 'link', 'show' ],
                                   universal_newlines=True )
    return re.findall( r'^\d+: (cnxv\d+[ab])[@:]', out, re.M )


def farEnd( dev, ip, ns=NS ):
    "Make the veth pair dev and dev-peer with dev-peer in ns at ip"
    sh( 'ip link add %s type veth peer name %sp' % ( dev, dev ) )
    sh( 'ip link set %sp netns %s' % ( dev, ns ) )
    sh( 'ip -n %s address add %s dev %sp' % ( ns, ip, dev ) )
    sh( 'ip -n %s link set %sp up' % ( ns, dev ) )
    sh( 'ip link set %s up' % dev )


class testAddExternal( unittest.TestCase ):
    "Attach host devices to a lab switch"

    def setUp( self ):
        self.tearDownDevices()
        sh( 'ip netns add ' + NS )
        sh( 'ip -n %s link set lo up' % NS )
        self.net = Containernet( controller=None )
        self.s1 = self.net.addSwitch( 's1', cls=OVSBridge )

    def addD1( self ):
        "Add the lab container d1 on s1, for the tests that ping from it"
        self.d1 = self.net.addDocker( 'd1', dimage=IMAGE, ip='10.9.0.1/24',
                                      network_mode='none' )
        self.net.addLink( self.d1, self.s1 )

    def tearDown( self ):
        self.stop()
        cleanup()
        self.tearDownDevices()

    def stop( self ):
        "Stop the lab once"
        if self.net:
            self.net.stop()
            self.net = None

    @staticmethod
    def tearDownDevices():
        "Remove the stand-ins"
        quiet( 'ip netns del ' + NS )
        quiet( 'ip netns del ' + NS2 )
        for dev in ( 'cnxt0', 'cnxt1', 'cnxt2', 'cnxt3', BRIDGE ):
            quiet( 'ip link del ' + dev )
        quiet( 'ovs-vsctl --if-exists del-br cnxtovs' )
        quiet( 'docker rm -f ' + DPEER )
        quiet( 'docker network rm %s %s' % ( DNET, DMV ) )

    def pingFar( self, ip='10.9.0.100' ):
        "Packet loss of a ping from d1 to ip"
        return self.net.ping( [ self.d1 ], manualdestip=ip, timeout=2 )

    def bridge( self ):
        "Make the Linux bridge with the far end on cnxt1"
        sh( 'ip link add %s type bridge' % BRIDGE )
        sh( 'ip link set %s up' % BRIDGE )
        farEnd( 'cnxt1', '10.9.0.100/24' )
        sh( 'ip link set cnxt1 master ' + BRIDGE )

    def testPlainDevice( self ):
        "A plain interface becomes a switch port and stays after the stop"
        self.addD1()
        farEnd( 'cnxt0', '10.9.0.100/24' )
        port = self.net.addExternal( 'cnxt0', self.s1 )
        self.assertEqual( port.name, 'cnxt0' )
        self.net.start()
        self.assertEqual( self.pingFar(), 0.0 )
        self.stop()
        self.assertTrue( exists( 'cnxt0' ) )

    def testSwitchNameInDevice( self ):
        """A device whose name holds the switch name, ens33 on s3, is
           attached, and a direct switch.stop() and net.stop() keep it"""
        if exists( 'ens33' ):
            self.skipTest( 'the host has a device ens33' )
        sh( 'ip link add ens33 type dummy' )
        self.addCleanup( quiet, 'ip link del ens33' )
        s3 = self.net.addSwitch( 's3', cls=OVSBridge )
        self.net.addExternal( 'ens33', s3 )
        self.net.start()
        self.assertIn( 'ens33', s3.cmd( 'ovs-vsctl list-ports s3' ).split() )
        s3.stop()
        self.assertTrue( exists( 'ens33' ) )
        s3.start( [] )
        self.assertIn( 'ens33', s3.cmd( 'ovs-vsctl list-ports s3' ).split() )
        self.stop()
        self.assertTrue( exists( 'ens33' ) )

    def testBridge( self ):
        "A Linux bridge gets a veth pair that the stop removes"
        self.addD1()
        self.bridge()
        port = self.net.addExternal( BRIDGE, 's1' )
        self.assertRegex( port.name, r'^cnxv\d+b$' )
        self.net.start()
        self.assertEqual( self.pingFar(), 0.0 )
        self.stop()
        self.assertEqual( veths(), [] )
        self.assertTrue( exists( BRIDGE ) )

    def testDockerNetwork( self ):
        "A Docker network: the lab container and its container meet"
        self.addD1()
        sh( 'docker network create --subnet 10.9.0.0/24 --gateway 10.9.0.254 '
            + DNET )
        sh( 'docker run -d --name %s --network %s --ip 10.9.0.100 %s '
            'sleep infinity' % ( DPEER, DNET, IMAGE ) )
        self.net.addExternal( DNET, self.s1 )
        self.net.start()
        self.assertEqual( self.pingFar(), 0.0 )
        out = subprocess.check_output(
            [ 'docker', 'exec', DPEER, 'ping', '-c', '1', '-W', '2',
              '10.9.0.1' ], universal_newlines=True )
        self.assertIn( ' 0% packet loss', out )
        self.stop()
        self.assertEqual( veths(), [] )

    def testDockerNetworkWithoutContainer( self ):
        """A Docker network without a container: Docker has its bridge,
           Podman makes it with the first container of the network"""
        sh( 'docker network create --subnet 10.9.0.0/24 ' + DNET )
        engine = subprocess.check_output( [ 'docker', '--version' ],
                                          universal_newlines=True )
        if engine.startswith( 'podman' ):
            with self.assertRaisesRegex( Exception, 'Start a container in '
                                         'the network first' ):
                self.net.addExternal( DNET, self.s1 )
        else:
            self.net.addExternal( DNET, self.s1 )

    def testAttachAfterStart( self ):
        "A bridge attachment to the running switch"
        self.addD1()
        self.bridge()
        self.net.start()
        self.net.addExternal( BRIDGE, self.s1 )
        self.assertEqual( self.pingFar(), 0.0 )

    def testDeviceMadeAgain( self ):
        """A bridge and a plain device that go away and come back with
           the same name (docker compose down and up, a VM restart) can
           be attached again, and their old ports go"""
        self.addD1()
        net, s1 = self.net, self.s1
        self.bridge()
        # In NS, 10.9.0.101 would also answer through the bridge
        sh( 'ip netns add ' + NS2 )
        farEnd( 'cnxt0', '10.9.0.101/24', NS2 )
        net.start()
        net.addExternal( BRIDGE, s1 )
        net.addExternal( 'cnxt0', s1 )
        sh( 'ip link del %s; ip link del cnxt0' % BRIDGE )
        sh( 'ip link add %s type bridge' % BRIDGE )
        sh( 'ip link set %s up' % BRIDGE )
        sh( 'ip link set cnxt1 master ' + BRIDGE )
        farEnd( 'cnxt0', '10.9.0.101/24', NS2 )
        new = net.addExternal( BRIDGE, s1 ).name
        net.addExternal( 'cnxt0', s1 )
        self.assertEqual( self.pingFar(), 0.0 )
        self.assertEqual( self.pingFar( '10.9.0.101' ), 0.0 )
        ports = s1.cmd( 'ovs-vsctl list-ports s1' ).split()
        self.assertEqual( sorted( ports ), sorted( [ 's1-eth1', new,
                                                     'cnxt0' ] ) )
        # The old veth pair is gone, only the new one is left
        self.assertEqual( sorted( veths() ), [ new[ :-1 ] + 'a', new ] )

    def testDetachAtRunTime( self ):
        "switch.detach() removes an external port at run time"
        self.addD1()
        farEnd( 'cnxt0', '10.9.0.100/24' )
        port = self.net.addExternal( 'cnxt0', self.s1 )
        self.net.start()
        self.assertEqual( self.pingFar(), 0.0 )
        self.s1.detach( port )
        self.assertEqual( self.pingFar(), 100.0 )
        self.assertNotIn( 'cnxt0', self.s1.cmd( 'ovs-vsctl list-ports s1' ) )

    def testCleanupAfterKill( self ):
        "mn -c removes the veth pair of a killed lab and keeps the bridge"
        self.bridge()
        lab = ( 'import time\n'
                'from mininet.net import Containernet\n'
                'from mininet.node import OVSBridge\n'
                'net = Containernet( controller=None )\n'
                'net.addSwitch( "s9", cls=OVSBridge )\n'
                'net.start()\n'
                'print( "PORT", net.addExternal( "%s", "s9" ), flush=True )\n'
                'time.sleep( 600 )\n' % BRIDGE )
        p = subprocess.Popen( [ sys.executable, '-c', lab ],
                              stdout=subprocess.PIPE,
                              universal_newlines=True )
        try:
            port = ''
            for line in p.stdout:
                if line.startswith( 'PORT ' ):
                    port = line.split()[ 1 ]
                    break
            self.assertRegex( port, r'^cnxv\d+b$' )
            self.assertIn( port, veths() )
        finally:
            p.kill()
            p.wait()
        # mn -c kills the node shells: stop the lab of setUp first
        self.stop()
        cleanup()
        self.assertEqual( veths(), [] )
        self.assertTrue( exists( BRIDGE ) )

    def testRefusals( self ):
        "Each refused case raises an error and attaches nothing"
        net, s1 = self.net, self.s1
        self.bridge()
        sh( 'ip link add cnxt0 type veth peer name cnxt2' )
        sh( 'ip address add 10.9.9.1/24 dev cnxt0' )
        sh( 'ip link add cnxt3 type dummy' )
        # Docker has the network host, Podman has no network of another
        # driver by default
        sh( 'docker network create -d macvlan -o parent=cnxt3 ' + DMV )
        sh( 'ip link set cnxt3 master ' + BRIDGE )
        sh( 'ovs-vsctl add-br cnxtovs' )
        lb = net.addSwitch( 'lb1', cls=LinuxBridge )
        net.addExternal( BRIDGE, s1 )
        ports = s1.intfNames()
        cases = [ ( 'cnxt0', s1, 'IPv4 address' ),
                  ( BRIDGE, s1, 'already attached' ),
                  ( 'cnxtovs', s1, 'Open vSwitch bridge' ),
                  ( DMV, s1, 'driver macvlan' ),
                  ( 'cnxt3', s1, 'already a port of ' + BRIDGE ),
                  ( 'cnxt2', lb, 'not an OVSSwitch' ),
                  ( 'cnxtnone', s1, 'virsh net-info' ) ]
        for name, switch, text in cases:
            with self.subTest( name=name ):
                with self.assertRaisesRegex( Exception, text ):
                    net.addExternal( name, switch )
        self.assertEqual( s1.intfNames(), ports )


if __name__ == '__main__':
    unittest.main()
