#!/usr/bin/env python3

"""Test nodes and links: the batch startup of Open vSwitch, the Linux
   bridge, the Linux router, the CPU-limited host, the Docker host, and the
   control shell of a node: cleanup() of a running node, the fds of
   the shells, and services that outlive the script."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import docker
from mininet.clean import cleanup
from mininet.net import Containernet, Mininet
from mininet.node import ( CPULimitedHost, Controller, Docker, Node, OVSBridge,
                           OVSSwitch, RemoteController )
from mininet.nodelib import LinuxBridge, LinuxRouter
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

    def testLinuxRouter( self ):
        """LinuxRouter forwards IPv4 and IPv6 and puts the forwarding
           settings of its namespace back at the stop"""
        net = Mininet( controller=None )
        r0 = net.addHost( 'r0', cls=LinuxRouter, ip=None )
        h1 = net.addHost( 'h1', ip='10.1.0.2/24', defaultRoute='via 10.1.0.1' )
        h2 = net.addHost( 'h2', ip='10.2.0.2/24', defaultRoute='via 10.2.0.1' )
        net.addLink( h1, r0, params2={ 'ip': '10.1.0.1/24' } )
        net.addLink( h2, r0, params2={ 'ip': '10.2.0.1/24' } )
        before = [ r0.forwardState[ k ] for k in LinuxRouter.keys ]
        # A new namespace has IPv6 forwarding off
        self.assertIn( '0', before )
        # The handle keeps the namespace of r0 after its stop
        ns = os.open( '/proc/%d/ns/net' % r0.pid, os.O_RDONLY )
        try:
            net.start()
            for node, intf, addr, gw in (
                    ( h1, 'h1-eth0', '2001:db8:1::2/64', '2001:db8:1::1' ),
                    ( h2, 'h2-eth0', '2001:db8:2::2/64', '2001:db8:2::1' ),
                    ( r0, 'r0-eth0', '2001:db8:1::1/64', None ),
                    ( r0, 'r0-eth1', '2001:db8:2::1/64', None ) ):
                node.cmd( 'ip -6 address add %s dev %s nodad' % ( addr, intf ) )
                if gw:
                    node.cmd( 'ip -6 route add default via ' + gw )
            during = r0.cmd( 'sysctl -n', *LinuxRouter.keys ).split()
            loss4 = net.ping( [ h1, h2 ] )
            # The first packet can wait seconds for neighbor discovery: a
            # ping each second, until one reply or 5 seconds
            out6 = h1.cmd( 'ping -6 -c 1 -w 5 2001:db8:2::2' )
            net.stop()
            after = subprocess.check_output(
                [ 'nsenter', '--net=/proc/self/fd/%d' % ns, 'sysctl', '-n',
                  *LinuxRouter.keys ], pass_fds=( ns, ),
                universal_newlines=True ).split()
        finally:
            os.close( ns )
            net.stop()
        self.assertEqual( during, [ '1', '1' ] )
        self.assertEqual( loss4, 0.0 )
        # A reply through the router: one hop less
        self.assertIn( 'ttl=63', out6 )
        self.assertEqual( after, before )

    def testCleanupLiveNodes( self ):
        """cleanup() closes the control shell of a running container and
           of a running switch at once, and their fds leave the maps.
           The container and the switch keep running."""
        net = Containernet( controller=None, switch=OVSBridge )
        d1 = net.addDocker( 'd1', ip='10.0.0.1', dimage=IMAGE )
        d2 = net.addDocker( 'd2', ip='10.0.0.2', dimage=IMAGE )
        s1 = net.addSwitch( 's1' )
        net.addLink( d1, s1 )
        net.addLink( d2, s1 )
        try:
            net.start()
            # A shell in a command that ignores the hangup does not exit
            s1.sendCmd( 'trap "" HUP; sleep 60' )
            for node in d1, d2, s1:
                fd = node.stdout.fileno()
                done = threading.Thread( target=node.cleanup, daemon=True )
                done.start()
                done.join( 30 )
                self.assertFalse( done.is_alive(), node )
                self.assertNotIn( fd, Node.inToNode )
                self.assertNotIn( fd, Node.outToNode )
            self.assertTrue( d1._is_container_running() )
            self.assertTrue( d2._is_container_running() )
            self.assertEqual( errRun( 'ovs-vsctl br-exists s1' )[ 2 ], 0 )
        finally:
            net.stop()

    def testFdsAfterCycles( self ):
        """Each start/stop cycle of a network closes the pty fds of its
           nodes and takes them out of the maps"""
        def ptys():
            fds = os.listdir( '/proc/self/fd' )
            return sorted( fd for fd in fds if os.path.realpath(
                '/proc/self/fd/' + fd ).startswith( '/dev/pts/' ) )
        before = ptys()
        for _ in range( 3 ):
            net = Containernet( controller=None, switch=OVSBridge )
            d1 = net.addDocker( 'd1', ip='10.0.0.1', dimage=IMAGE )
            s1 = net.addSwitch( 's1' )
            net.addLink( d1, s1 )
            net.start()
            net.stop()
            for node in d1, s1:
                self.assertNotIn( node, Node.inToNode.values() )
                self.assertNotIn( node, Node.outToNode.values() )
            self.assertEqual( ptys(), before )

    def testServicesOutliveScript( self ):
        """A service of cmdDetached() and a service of cmd() keep running
           after the script exits without net.stop(), also after
           cleanup() of the host"""
        script = ( 'import sys\n'
                   'from mininet.net import Containernet\n'
                   'net = Containernet( controller=None )\n'
                   'd1 = net.addDocker( "d1", dimage="%s" )\n'
                   'd1.cmdDetached( "sleep 1001" )\n'
                   'd1.cmd( "sleep 1002 &" )\n'
                   'if sys.argv[ 1 ] == "cleanup":\n'
                   '    d1.cleanup()\n' % IMAGE )
        client = docker.from_env()
        for how in 'exit', 'cleanup':
            with self.subTest( how=how ):
                try:
                    child = subprocess.run(
                        [ sys.executable, '-c', script, how ],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        universal_newlines=True, timeout=120 )
                    self.assertEqual( child.returncode, 0, child.stdout )
                    top = client.containers.get( 'mn.d1' ).top()
                    cmds = [ p[ -1 ] for p in top[ 'Processes' ] ]
                    self.assertIn( 'sleep 1001', cmds )
                    self.assertIn( 'sleep 1002', cmds )
                finally:
                    cleanup()

    def testDockerPexecNonTtyAndTimeout( self ):
        """Docker.popen()/pexec() defaults to non-pty (separate stdout/stderr,
           no SIGHUP on background daemons), supports timeout= and tty=True,
           and handles stopped containers cleanly"""
        net = Containernet( controller=None )
        d1 = net.addDocker( 'd1', dimage=IMAGE )
        client = docker.from_env()
        try:
            net.start()
            out, err, rc = d1.pexec(
                [ 'bash', '-c', 'printf "out\\n"; printf "err\\n" >&2; exit 7' ] )
            self.assertEqual( ( out, err, rc ), ( 'out\n', 'err\n', 7 ) )
            # Caller overrides stderr=STDOUT or text=True without decode crash
            merged, emptyErr, rc = d1.pexec(
                [ 'bash', '-c', 'printf "a\\n"; printf "b\\n" >&2' ],
                stderr=subprocess.STDOUT )
            self.assertEqual( ( sorted( merged.splitlines() ), emptyErr, rc ),
                              ( [ 'a', 'b' ], '', 0 ) )
            textOut, textErr, rc = d1.pexec( [ 'printf', 'hi' ], text=True )
            self.assertEqual( ( textOut, textErr, rc ), ( 'hi', '', 0 ) )
            # Background daemon survives pexec() return (no transient pty SIGHUP)
            _out, _err, rc = d1.pexec(
                [ 'bash', '-c', 'sleep 1003 </dev/null >/dev/null 2>&1 &' ] )
            self.assertEqual( rc, 0 )
            cmds = [ p[ -1 ] for p in client.containers.get( 'mn.d1' ).top()[ 'Processes' ] ]
            self.assertIn( 'sleep 1003', cmds )
            # timeout= kills hanging command promptly
            start = time.monotonic()
            with self.assertRaises( subprocess.TimeoutExpired ):
                d1.pexec( [ 'sleep', '30' ], timeout=0.5 )
            self.assertLess( time.monotonic() - start, 5 )
            # Opt-in tty=True allocates a pty
            ttyOut, _ttyErr, ttyRc = d1.pexec(
                [ 'bash', '-c', 'test -t 1 && echo yes' ], tty=True )
            self.assertEqual( ttyRc, 0 )
            self.assertIn( 'yes', ttyOut )
            # Stopped container returns exit code 1 instead of crashing
            client.api.stop( d1.did, timeout=0 )
            with self.assertLogs( 'mininet', level='ERROR' ):
                self.assertEqual( d1.pexec( [ 'true' ] ), ( '', '', 1 ) )
        finally:
            net.stop()


if __name__ == '__main__':
    unittest.main()
