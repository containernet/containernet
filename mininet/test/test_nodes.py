#!/usr/bin/env python3

"""Test nodes and links: the batch startup of Open vSwitch, the Linux
   bridge, the CPU-limited host and the Docker host."""

import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import docker
from mininet.clean import cleanup
from mininet.net import Containernet, Mininet
from mininet.node import ( CPULimitedHost, Controller, Docker, OVSSwitch,
                           RemoteController )
from mininet.nodelib import LinuxBridge
from mininet.topo import LinearTopo
from mininet.util import errRun

IMAGE = 'containernet_example:debian13'


class testNodes( unittest.TestCase ):
    "Test nodes and links"

    @staticmethod
    def tearDown():
        cleanup()

    def testBatchStartup( self ):
        "batchStartup() runs each queued command once and nothing else"
        sw = SimpleNamespace( commands=[ 'add-br x' ], batch=True, intfs={} )
        calls = []
        run = lambda cmd, **_kwargs: calls.append( cmd )
        OVSSwitch.batchStartup( [ sw ], run=run )
        self.assertEqual( calls, [ 'ovs-vsctl add-br x' ] )
        self.assertEqual( ( sw.commands, sw.batch ), ( [], False ) )
        del calls[ : ]
        OVSSwitch.batchStartup( [ sw ], run=run )
        self.assertEqual( calls, [] )

    def testDebugLines( self ):
        "Each debug line of _popen ends with the process ID"
        out = subprocess.run( [ 'mn', '-v', 'debug', '--test', 'none' ],
                              stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,
                              universal_newlines=True, timeout=120 ).stdout
        lines = [ line for line in out.splitlines() if '_popen' in line ]
        self.assertTrue( lines, out )
        for line in lines:
            self.assertRegex( line, r'_popen .* \d+ ?$' )

    def testCPUFracRefusesRT( self ):
        "setCPUFrac() refuses sched='rt' with an error"
        net = Mininet( controller=None )
        h1 = net.addHost( 'h1', cls=CPULimitedHost )
        try:
            with self.assertRaises( Exception ) as e:
                h1.setCPUFrac( .5, sched='rt' )
        finally:
            net.stop()
        self.assertIn( "sched='rt'", str( e.exception ) )

    def testDockerZeroLimit( self ):
        "A limit of 0 keeps the limit that the container has"
        net = Containernet( controller=None )
        d1 = net.addDocker( 'd1', dimage=IMAGE, cpu_shares=512 )
        try:
            d1.update_resources( cpu_shares=0 )
            config = d1.dcli.inspect_container( d1.dc )[ 'HostConfig' ]
        finally:
            net.stop()
        self.assertEqual( ( d1.resources[ 'cpu_shares' ],
                            config[ 'CpuShares' ] ), ( 512, 512 ) )

    def testDockerDocNames( self ):
        "The update methods that the Docker docstring names exist"
        names = re.findall( r'\* (\w+)\(\.\.\.\)', Docker.__init__.__doc__ )
        self.assertTrue( names )
        for name in names:
            self.assertTrue( hasattr( Docker, name ), name )

    def testDockerBuildLeavesNoContainer( self ):
        "The image build of a Docker host leaves no build container"
        path = tempfile.mkdtemp()
        with open( os.path.join( path, 'Dockerfile' ), 'w' ) as f:
            f.write( 'FROM %s\nRUN true\n' % IMAGE )
        client = docker.from_env()
        before = { c.id for c in client.containers.list( all=True ) }
        net = Containernet( controller=None )
        try:
            d1 = net.addDocker( 'd1', build_params={
                'path': path, 'tag': 'cn_nodes_build:test', 'nocache': True } )
            new = { c.id for c in client.containers.list( all=True ) }
        finally:
            net.stop()
            shutil.rmtree( path )
            client.images.remove( 'cn_nodes_build:test', force=True )
        self.assertEqual( new - before, { d1.did } )

    def testStoppedOVSDeletesNoPort( self ):
        "stop() of an OVS switch runs no ovs-vsctl on its deleted bridge"
        net = Mininet( controller=None )
        s1 = net.addSwitch( 's1', cls=OVSSwitch, failMode='standalone' )
        net.addLink( net.addHost( 'h1' ), s1 )
        net.start()
        outs = []
        vsctl = OVSSwitch.vsctl

        def record( sw, *args, **kwargs ):
            out = vsctl( sw, *args, **kwargs )
            outs.append( out )
            return out
        try:
            with mock.patch.object( OVSSwitch, 'vsctl', record ):
                s1.stop()
        finally:
            net.stop()
        self.assertEqual( [ o for o in outs if 'ovs-vsctl:' in ( o or '' ) ],
                          [] )

    def testConnectedAtOnce( self ):
        """waitConnected() returns as soon as ovs-vswitchd has the TCP
           connections to the controller, and a ping works at once"""
        waits = []
        for _ in range( 3 ):
            net = Mininet( topo=LinearTopo( 2 ), controller=Controller )
            net.start()
            for _ in range( 100 ):
                conns = errRun( 'ss -Htnp state established '
                                'dst 127.0.0.1:6653' )[ 0 ]
                if conns.count( '"ovs-vswitchd"' ) == 2:
                    break
                time.sleep( .1 )
            start = time.monotonic()
            connected = net.waitConnected( timeout=10 )
            waits.append( time.monotonic() - start )
            loss = net.pingAll()
            net.stop()
            self.assertTrue( connected )
            self.assertEqual( loss, 0 )
        # is_connected of ovs-vswitchd can be up to 5 s old
        self.assertLess( max( waits ), 1, waits )

    def testWaitConnectedTimeout( self ):
        "waitConnected() without a controller is False after its timeout"
        net = Mininet( topo=LinearTopo( 2 ), controller=lambda name:
                       RemoteController( name, ip='127.0.0.1', port=6699 ) )
        net.start()
        start = time.monotonic()
        connected = net.waitConnected( timeout=1 )
        wait = time.monotonic() - start
        net.stop()
        self.assertFalse( connected )
        self.assertGreaterEqual( wait, 1 )
        self.assertLess( wait, 5 )

    def testLinuxBridgePrioZero( self ):
        "prio=0 gives the bridge priority 0"
        net = Mininet( switch=LinuxBridge, controller=None )
        net.addSwitch( 's1', stp=True, prio=0 )
        net.start()
        try:
            with open( '/sys/class/net/s1/bridge/priority' ) as f:
                prio = f.read().strip()
        finally:
            net.stop()
        self.assertEqual( prio, '0' )


if __name__ == '__main__':
    unittest.main()
