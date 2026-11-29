#!/usr/bin/env python3

"""
Test for vmnet.py: veth pairs stand in for the NICs of VMs, a Linux
bridge for a hypervisor network and network namespaces for the VMs
"""

import subprocess
import sys
import unittest
from ipaddress import ip_address, ip_network

import pexpect
from mininet.examples.vmnet import build

VMS = ( 'cnvta', 'cnvtb', 'cnvtc', 'cnvtd' )

# DHCPDISCOVER on the interface argv[1] with the broadcast flag. Prints
# the offered address, the router and the DNS server of the DHCPOFFER.
DHCP = r'''
import os, socket, sys
dev = sys.argv[ 1 ]
mac = open( '/sys/class/net/%s/address' % dev ).read().strip()
s = socket.socket( socket.AF_INET, socket.SOCK_DGRAM )
s.setsockopt( socket.SOL_SOCKET, socket.SO_BROADCAST, 1 )
s.setsockopt( socket.SOL_SOCKET, socket.SO_BINDTODEVICE, dev.encode() )
s.bind( ( '', 68 ) )
s.settimeout( 20 )
xid = os.urandom( 4 )
s.sendto( b'\1\1\6\0' + xid + b'\0\0\x80\0' + bytes( 16 ) +
          bytes.fromhex( mac.replace( ':', '' ) ) + bytes( 202 ) +
          b'\x63\x82\x53\x63\x35\1\1\xff', ( '255.255.255.255', 67 ) )
data = b''
while data[ :1 ] != b'\2' or data[ 4:8 ] != xid:
    data = s.recv( 1500 )
opts, i = {}, 240
while i < len( data ) and data[ i ] != 255:
    if data[ i ]:
        opts[ data[ i ] ] = data[ i + 2 : i + 2 + data[ i + 1 ] ]
        i += 1 + data[ i + 1 ]
    i += 1
print( *( socket.inet_ntoa( a[ :4 ] )
          for a in ( data[ 16:20 ], opts[ 3 ], opts[ 6 ] ) ) )
'''

# DNS query for the A record of argv[2] at the server argv[1]
DNS = r'''
import socket, sys
s = socket.socket( socket.AF_INET, socket.SOCK_DGRAM )
s.settimeout( 5 )
s.sendto( b'\x12\x34\1\0\0\1\0\0\0\0\0\0' +
          b''.join( bytes( [ len( p ) ] ) + p.encode()
                    for p in sys.argv[ 2 ].split( '.' ) ) +
          b'\0\0\1\0\1', ( sys.argv[ 1 ], 53 ) )
print( socket.inet_ntoa( s.recv( 512 )[ -4: ] ) )
'''


def sh( cmd ):
    "Run a shell command, raise on failure"
    subprocess.check_call( cmd, shell=True )


def vm( name, ip=None, gw=None ):
    """A VM stand-in: the namespace name with the end <name>p of the veth
       pair <name>, at ip with the default route via gw"""
    sh( 'ip netns add ' + name )
    sh( 'ip link add %s type veth peer name %sp netns %s'
        % ( name, name, name ) )
    sh( 'ip link set %s up' % name )
    sh( 'ip -n %s link set %sp up' % ( name, name ) )
    if ip:
        sh( 'ip -n %s address add %s dev %sp' % ( name, ip, name ) )
        sh( 'ip -n %s route add default via %s' % ( name, gw ) )
    else:
        # A new namespace takes rp_filter of the host. Without a route,
        # it drops the DHCPOFFER to the UDP socket of the probe.
        sh( 'ip netns exec %s sysctl -q -w net.ipv4.conf.all.rp_filter=0 '
            'net.ipv4.conf.%sp.rp_filter=0' % ( name, name ) )


def inVm( name, *cmd ):
    "Run cmd in the VM stand-in name, return its output"
    return subprocess.check_output( ( 'ip', 'netns', 'exec', name ) + cmd,
                                    universal_newlines=True, timeout=60 )


class testVmnet( unittest.TestCase ):

    net = None

    def setUp( self ):
        self.tearDown()

    def tearDown( self ):
        if self.net:
            self.net.stop()
            self.net = None
        for name in VMS + ( 'cnvtbr', ):
            subprocess.call( 'ip netns del %s; ip link del %s'
                             % ( name, name ), shell=True,
                             stderr=subprocess.DEVNULL )

    def testCli( self ):
        "One VM NIC on one switch: the VM and h1 reach each other"
        vm( 'cnvta', '10.0.1.100/24', '10.0.1.1' )
        p = pexpect.spawn( sys.executable, [ '-m', 'mininet.examples.vmnet',
                                             'cnvta=s1' ],
                           encoding='utf-8', timeout=120 )
        p.expect( 'containernet>' )
        p.sendline( 'h1 ping -c 2 -W 2 10.0.1.100' )
        p.expect( r'(\d+)% packet loss' )
        self.assertEqual( p.match.group( 1 ), '0' )
        p.expect( 'containernet>' )
        self.assertIn( ' 0% packet loss',
                       inVm( 'cnvta', 'ping', '-c', '2', '-W', '2',
                             '10.0.1.2' ) )
        p.sendline( 'exit' )
        p.expect( pexpect.EOF )
        p.close()
        self.assertEqual( p.exitstatus, 0 )

    def testSegments( self ):
        """Four VM NICs on three switches, two of them on one switch, lab
           DHCP on two segments, static addresses on one, DNS"""
        vm( 'cnvta' )
        vm( 'cnvtb', '10.0.1.50/24', '10.0.1.1' )
        sh( 'ip link add cnvtbr type bridge' )
        sh( 'ip link set cnvtb master cnvtbr' )
        sh( 'ip link set cnvtbr up' )
        vm( 'cnvtc' )
        vm( 'cnvtd', '192.168.50.100/24', '192.168.50.1' )
        self.net = build( [ 'cnvta=s1', 'cnvtbr=s1', 'cnvtc=s2', 'cnvtd=s3' ],
                          addr={ 's3': '192.168.50.1/24' },
                          dhcp=[ 's1', 's2' ] )
        for name, n in ( ( 'cnvta', 1 ), ( 'cnvtc', 2 ) ):
            with self.subTest( dhcp=name ):
                ip, router, dns = inVm( name, sys.executable, '-c', DHCP,
                                        name + 'p' ).split()
                self.assertIn( ip_address( ip ),
                               ip_network( '10.0.%d.128/25' % n ) )
                self.assertEqual( ( router, dns ),
                                  ( '10.0.%d.1' % n, '10.0.%d.3' % n ) )
        self.assertEqual( inVm( 'cnvtb', sys.executable, '-c', DNS,
                                '10.0.1.3', 'h3.lab' ).strip(),
                          '192.168.50.2' )
        self.assertIn( ' 0% packet loss',
                       inVm( 'cnvtb', 'ping', '-c', '2', '-W', '2',
                             '192.168.50.100' ) )
        self.assertEqual( self.net.ping( [ self.net[ 'h3' ] ],
                                         manualdestip='10.0.1.50' ), 0.0 )


if __name__ == '__main__':
    unittest.main()
