#!/usr/bin/env python3

"""Docker Compose networks on a lab switch: a Docker network with the
   options of examples/compose_network/lab.yaml, and the Compose project
   of that example, also with br_netfilter"""

import os
import subprocess
import sys
import unittest

import pexpect
from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import OVSBridge

IMAGE = 'containernet_example:debian13'
EXAMPLE = os.path.join( os.path.dirname( os.path.abspath( __file__ ) ),
                        '..', '..', 'examples', 'compose_network' )
COMPOSE = [ 'docker', 'compose', '-f', 'compose.yaml', '-f', 'lab.yaml' ]
NF = '/proc/sys/net/bridge/bridge-nf-call-iptables'


def sh( cmd ):
    "Run a shell command, raise on failure"
    subprocess.check_call( cmd, shell=True )


def quiet( cmd ):
    "Run a shell command, ignore its output and its failure"
    subprocess.call( cmd, shell=True, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL )


def compose( *args ):
    "Run docker compose with the files of the example, return its output"
    return subprocess.check_output( COMPOSE + list( args ), cwd=EXAMPLE,
                                    universal_newlines=True )


class testCompose( unittest.TestCase ):
    "A lab container and the containers of a Docker network meet"

    def tearDown( self ):
        quiet( 'docker rm -f cnxc-peer' )
        quiet( 'docker network rm cnxcnet' )
        if not subprocess.call( 'docker compose version', shell=True,
                                stdout=subprocess.DEVNULL ):
            compose( 'down', '-t', '1' )
        cleanup()

    def testDockerNetwork( self ):
        "A network with the options of lab.yaml, attached by its bridge"
        sh( 'docker network create --subnet 172.31.0.0/24 '
            '--ip-range 172.31.0.0/25 '
            '--opt com.docker.network.bridge.name=cnxcbr0 cnxcnet' )
        sh( 'docker run -d --name cnxc-peer --network cnxcnet '
            '--ip 172.31.0.10 %s sleep infinity' % IMAGE )
        net = Containernet( controller=None )
        s1 = net.addSwitch( 's1', cls=OVSBridge )
        d1 = net.addDocker( 'd1', dimage=IMAGE, ip='172.31.0.129/24',
                            network_mode='none' )
        net.addLink( d1, s1 )
        net.addExternal( 'cnxcbr0', s1 )
        net.start()
        try:
            self.assertEqual( net.ping( [ d1 ], manualdestip='172.31.0.10' ),
                              0.0 )
            out = subprocess.check_output(
                [ 'docker', 'exec', 'cnxc-peer', 'ping', '-c', '1', '-W', '2',
                  '172.31.0.129' ], universal_newlines=True )
            self.assertIn( ' 0% packet loss', out )
        finally:
            net.stop()

    def fetchMarker( self ):
        """Start the project, fetch the marker of web from the lab, stop
           the lab: the project still runs"""
        if subprocess.call( 'docker compose version', shell=True ):
            self.skipTest( 'the command docker compose is missing' )
        compose( 'up', '-d' )
        p = pexpect.spawn( sys.executable, [ 'lab.py' ], cwd=EXAMPLE,
                           encoding='utf-8', timeout=120 )
        p.expect( 'containernet>' )
        p.sendline( 'd1 curl -s -m 10 tftp://172.30.0.10/marker' )
        p.expect( 'containernet>' )
        self.assertIn( 'marker of the service web', p.before )
        p.sendline( 'exit' )
        p.expect( pexpect.EOF )
        p.close()
        self.assertEqual( p.exitstatus, 0 )
        self.assertEqual(
            sorted( compose( 'ps', '--status', 'running',
                             '--services' ).split() ),
            [ 'web', 'worker' ] )

    def testProject( self ):
        "A lab container fetches the marker of a Compose service"
        self.fetchMarker()

    def testProjectBrNetfilter( self ):
        "The same with br_netfilter and bridge-nf-call-iptables=1"
        loaded = os.path.exists( NF )
        if loaded:
            with open( NF ) as f:
                old = f.read()
        sh( 'modprobe br_netfilter' )
        try:
            with open( NF, 'w' ) as f:
                f.write( '1' )
            try:
                self.fetchMarker()
            finally:
                # The packet counters show the chains that the frames pass
                print( subprocess.run(
                    'iptables -t raw -L PREROUTING -v -n -x; '
                    'iptables -L FORWARD -v -n -x; '
                    'iptables -L DOCKER-USER -v -n -x; '
                    'iptables -L DOCKER-FORWARD -v -n -x', shell=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    universal_newlines=True ).stdout )
        finally:
            if loaded:
                with open( NF, 'w' ) as f:
                    f.write( old )
            else:
                # Not modprobe -r: it also unloads bridge with all bridges
                quiet( 'rmmod br_netfilter' )


if __name__ == '__main__':
    unittest.main()
