"""
Mininet Cleanup
author: Bob Lantz (rlantz@cs.stanford.edu)

Unfortunately, Mininet and OpenFlow (and the Linux kernel)
don't always clean up properly after themselves. Until they do
(or until cleanup functionality is integrated into the Python
code), this script may be used to get rid of unwanted garbage.
It may also get rid of 'false positives', but hopefully
nothing irreplaceable!
"""

from subprocess import ( Popen, PIPE, check_output as co,
                         CalledProcessError )
from subprocess import call
from shlex import split
import time
import os
import re

from mininet.log import info
from mininet.term import cleanUpScreens
from mininet.net import SAP_PREFIX
from mininet.node import LOGDIR

def sh( cmd ):
    "Print a command and send it to the shell"
    info( cmd + '\n' )
    result = Popen( [ '/bin/sh', '-c', cmd ], stdout=PIPE ).communicate()[ 0 ]
    return result.decode()

def pgrep( *args ):
    "Return the PIDs that pgrep finds with args"
    try:
        return co( ( 'pgrep', ) + args, universal_newlines=True ).split()
    except CalledProcessError:
        return []

def nodeProcs():
    """Return the PIDs of the node shells ("bash --norc ... -is
       mininet:<node>") and of all their descendants. The programs of a
       network, also the controller and ping, are children of node
       shells."""
    pids = pgrep( '-f', 'bash --norc (--noediting )?-is mininet:' )
    procs = []
    while pids:
        procs += pids
        pids = pgrep( '-P', ','.join( pids ) )
    return procs

def ancestors():
    "Return the PIDs of this process and of its ancestors"
    pids, pid = [], os.getpid()
    while pid:
        pids.append( str( pid ) )
        with open( '/proc/%d/stat' % pid ) as f:
            # After the name in parentheses: the state, then the parent PID
            pid = int( f.read().rsplit( ')', 1 )[ 1 ].split()[ 1 ] )
    return pids

class Cleanup:
    "Wrapper for cleanup()"

    @classmethod
    def cleanup( cls):
        """Clean up junk which might be left over from old runs;
           do fast stuff before slow dp and link removal!"""

        info( "*** Killing the node shells and their processes\n" )
        # A cleanup that a node shell started (h1 mn -c) must not end
        # itself or the shell it runs in, so that it finishes its work
        mine = ancestors()
        procs = [ pid for pid in nodeProcs() if pid not in mine ]
        if procs:
            # SIGTERM first: the programs of the lab can then end
            # cleanly. The node shells ignore it and go with SIGKILL.
            pids = ' '.join( procs )
            sh( 'kill %s 2> /dev/null' % pids )
            time.sleep( 1 )
            sh( 'kill -9 %s 2> /dev/null' % pids )

        # And kill off sudo mnexec
        sh( 'pkill -9 -f "sudo mnexec"')

        info( "*** Removing %s\n" % LOGDIR )
        sh( 'rm -rf ' + LOGDIR )

        info( "*** Removing old X11 tunnels\n" )
        cleanUpScreens()

        info( "***  Removing the OVS bridges of Containernet\n" )
        for br in sh( 'ovs-vsctl --timeout=1 list-br' ).split():
            # Only the bridges with the mark of OVSSwitch.bridgeOpts()
            if sh( 'ovs-vsctl --timeout=1 br-get-external-id %s '
                   'containernet' % br ).strip():
                sh( 'ovs-vsctl --timeout=1 --if-exists del-br ' + br )

        info( "*** Removing all links of the pattern foo-ethX\n" )
        links = sh( "ip link show | "
                    "egrep -o '([-_.[:alnum:]]+-eth[[:digit:]]+)'"
                    ).splitlines()
        # Delete blocks of links
        n = 1000  # chunk size
        for i in range( 0, len( links ), n ):
            cmd = ';'.join( 'ip link del %s' % link
                             for link in links[ i : i + n ] )
            sh( '( %s ) 2> /dev/null' % cmd )

        info( "*** Removing the veth pairs of addExternal()\n" )
        # One delete removes both ends cnxv<n>a and cnxv<n>b
        for end in re.findall( r'^\d+: (cnxv\d+a)[@:]',
                               sh( 'ip -o link show' ), re.M ):
            sh( 'ip link del ' + end )

        # Containernet should also cleanup pending Docker
        # Podman waits for the stop timeout before a forced removal kills
        # a container, Docker kills at once. -v removes the anonymous
        # volumes, as Docker.terminate() does. Nothing to do without one.
        cmd = ( "c=$( docker ps --filter 'label=com.containernet' -a -q ); "
                "[ -z \"$c\" ] || { docker stop -t 0 $c; docker rm -f -v $c; }" )
        call(cmd, shell=True, stdout=open(os.devnull, 'wb'), stderr=open(os.devnull, 'wb'))

        # cleanup any remaining iptables rules from external SAPs with NAT.
        # Use the iptables tool, as Containernet.addSAPNAT() does: it sees
        # the same tables (nftables or legacy) that the rules went to.
        info("***  Removing SAP NAT rules\n")
        for table, chain in ( ( 'nat', 'POSTROUTING' ), ( 'filter', 'FORWARD' ) ):
            for rule in sh( 'iptables -t %s -S %s' % ( table, chain ) ).splitlines():
                args = split( rule )
                if any( opt in ( '-i', '-o' ) and intf.startswith( SAP_PREFIX )
                        for opt, intf in zip( args, args[ 1: ] ) ):
                    # "-S" prints the rule in the input format of
                    # iptables-restore, so give it back to that tool
                    rule = '-D' + rule[ 2: ]
                    info( 'iptables -t %s %s\n' % ( table, rule ) )
                    Popen( [ 'iptables-restore', '--noflush' ], stdin=PIPE
                           ).communicate( ( '*%s\n%s\nCOMMIT\n' %
                                            ( table, rule ) ).encode() )

        info( "*** Cleanup complete.\n" )


cleanup = Cleanup.cleanup
