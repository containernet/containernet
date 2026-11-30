#!/usr/bin/env python3

"""
Smoke test for the Containernet examples without a test of their own:
each example starts, answers at its CLI, and stops with exit status 0.
Nothing follows the stop message on its line, and each container has
an interface.
"""

import io
import os
import re
import shutil

import pytest
import pexpect

PROMPT = 'containernet>'
PINGALL = [ ( 'pingall', r'Results: 0% dropped' ) ]
EXAMPLES = [
    ( 'python -m mininet.examples.containernet_example', PINGALL ),
    ( 'python -m mininet.examples.containernet_example_ipc', PINGALL ),
    ( 'python -m mininet.examples.containernet_volume_example', PINGALL ),
    ( 'python -m mininet.examples.containernet_topology_example', PINGALL ),
    # The CMD of the httpd image must run httpd, and httpd must answer d1
    # over the network. The image has no ip, but d2 gets its address.
    ( 'python -m mininet.examples.containernet_example_cmd_field',
      [ ( 'sh docker top mn.d2', 'httpd' ),
        ( 'd1 curl -s -m 10 http://10.0.0.252/', 'It works!' ) ] ),
    ( 'python -m mininet.examples.dockerhosts', [] ),
]


@pytest.mark.parametrize( 'cmd, dialogue', EXAMPLES,
                          ids=[ 'example', 'ipc', 'volume', 'topology',
                                'cmd_field', 'dockerhosts' ] )
def testSmoke( cmd, dialogue ):
    # The volume example mounts /home/user/vol1 of the host
    hadHomeUser = os.path.exists( '/home/user' )
    try:
        p = pexpect.spawn( cmd, timeout=300, encoding='utf-8' )
        p.logfile_read = out = io.StringIO()
        p.expect( PROMPT )
        for line, answer in dialogue:
            p.sendline( line )
            p.expect( answer )
            p.expect( PROMPT )
        p.sendline( 'exit' )
        p.expect( pexpect.EOF )
        p.close()
        assert p.exitstatus == 0
        assert not re.findall( r'.*Stopping network\S.*', out.getvalue() )
        assert 'has no interfaces' not in out.getvalue()
    finally:
        if not hadHomeUser:
            shutil.rmtree( '/home/user', ignore_errors=True )
