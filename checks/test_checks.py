"""Run each script checks/NN-name.sh as one test. README.md has the rules.

Exit code 0 passes, 77 skips with the reason of the script, 75 fails with
INFRA (a download failed after its tries). Each other code fails.
"""

import glob
import os
import subprocess
import sys
import tempfile
import time

import pytest

CHECKS = os.path.dirname( os.path.abspath( __file__ ) )
PROJECT = os.path.dirname( CHECKS )
# Time limit of a check in seconds, and the checks that need more
LIMIT = 600
LONG = { '09': 750, '13': 1000, '53': 1250 }
SLOW = { '13', '49', '53' }


def params():
    for path in sorted( glob.glob( os.path.join( CHECKS, '[0-9][0-9]-*.sh' ) ) ):
        name = os.path.basename( path )[ :-3 ]
        marks = [ pytest.mark.slow ] if name[ :2 ] in SLOW else []
        yield pytest.param( path, id=name, marks=marks )


def lastLine( out, prefix ):
    "The text after prefix in the last output line that starts with it"
    lines = [ l for l in out.splitlines() if l.startswith( prefix ) ]
    return lines[ -1 ][ len( prefix ): ].strip() if lines else ''


def processes():
    "Each process that is not a zombie: { pid: ( parent pid, start time ) }"
    table = {}
    for pid in filter( str.isdigit, os.listdir( '/proc' ) ):
        try:
            with open( '/proc/%s/stat' % pid ) as f:
                stat = f.read()
        except OSError:
            continue
        # The name in brackets can hold spaces: split only after it
        fields = stat[ stat.rindex( ')' ) + 2: ].split()
        if fields[ 0 ] not in 'ZX':
            table[ int( pid ) ] = ( int( fields[ 1 ] ), fields[ 19 ] )
    return table


def collect( known, root=None ):
    """Add each descendant of root and of the live processes of known
       { pid: start time } to known, across sessions and sudo.
       Return the live processes of known."""
    table = processes()
    live = [ p for p, s in known.items() if p in table and table[ p ][ 1 ] == s ]
    children = {}
    for pid, ( ppid, _start ) in table.items():
        children.setdefault( ppid, [] ).append( pid )
    todo = live + ( [ root ] if root else [] )
    while todo:
        for pid in children.get( todo.pop(), [] ):
            if known.get( pid ) != table[ pid ][ 1 ]:
                known[ pid ] = table[ pid ][ 1 ]
                live.append( pid )
                todo.append( pid )
    return live


def killLeft( known ):
    "Kill the live processes of known and their descendants: 'pid command' lines"
    killed = {}
    for _round in range( 5 ):
        live = collect( known )
        if not live:
            break
        for pid in live:
            try:
                with open( '/proc/%d/cmdline' % pid, 'rb' ) as f:
                    cmd = f.read().replace( b'\0', b' ' ).decode( errors='replace' )
            except OSError:
                cmd = ''
            killed.setdefault( pid, '%d %s' % ( pid, cmd.strip() ) )
        subprocess.run( [ 'sudo', 'kill', '-KILL' ] + [ str( p ) for p in live ],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False )
        time.sleep( 1 )
    return list( killed.values() )


def run( script, limit, env ):
    "Run a check in a new work directory CHECK_DIR: ( output, exit code )"
    work = tempfile.mkdtemp( prefix='check-' )
    env = dict( env, CHECK_DIR=work )
    try:
        proc = subprocess.Popen( [ 'timeout', '-k', '30', str( limit ), 'bash', script ],
                                 cwd=PROJECT, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 universal_newlines=True, errors='replace' )
        # From one second before the limit, note the processes of the check.
        # timeout signals only its process group: a process behind sudo or in
        # another session can live on after the limit.
        end = time.monotonic() + limit - 1
        known, left = {}, None
        while True:
            try:
                out = proc.communicate( timeout=max( end - time.monotonic(), 1 ) )[ 0 ]
                break
            except subprocess.TimeoutExpired:
                if proc.poll() is None:
                    collect( known, proc.pid )
                elif left is None and proc.returncode in ( 124, 137 ):
                    # A process that lives on can hold the output open
                    left = killLeft( known )
        rc = proc.returncode
        if rc in ( 124, 137 ):
            if left is None:
                left = killLeft( known )
            if left:
                out += ( '\n== the processes of the check after the time limit, killed\n' +
                         '\n'.join( left ) + '\n' )
            # The time limit ended the check: show the end of its work files,
            # for example a build log, before they are removed
            tails = subprocess.run( [ 'sudo', 'find', work, '-maxdepth', '1', '-type', 'f',
                                      '-size', '-10M', '-exec', 'tail', '-v', '-n', '30',
                                      '{}', '+' ],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    universal_newlines=True, errors='replace',
                                    check=False )
            out += '\n== the work files at the time limit\n' + tails.stdout
    finally:
        # A check can leave root-owned files in its work directory
        subprocess.run( [ 'sudo', 'rm', '-rf', work ], check=False )
    return out, rc


@pytest.mark.parametrize( 'script', list( params() ) )
def testCheck( script ):
    name = os.path.basename( script )[ :-3 ]
    limit = LONG.get( name[ :2 ], LIMIT )
    env = dict( os.environ, D=PROJECT, CHECKS=CHECKS,
                OWNER='user' if os.access( PROJECT, os.W_OK ) else 'root' )
    if sys.prefix != sys.base_prefix:
        # The venv of this pytest, also without an activated venv
        env.update( VIRTUAL_ENV=sys.prefix,
                    PATH=os.path.join( sys.prefix, 'bin' ) + os.pathsep +
                    env.get( 'PATH', '' ) )
    # The checks run iptables and other root tools with "root". The PATH of
    # a user on Debian has no sbin directory. Check 20 removes them itself.
    path = env.get( 'PATH', '' ).split( os.pathsep )
    env[ 'PATH' ] = os.pathsep.join(
        path + [ d for d in ( '/usr/local/sbin', '/usr/sbin', '/sbin' ) if d not in path ] )
    out, rc = run( script, limit, env )
    print( out )
    if rc == 0:
        return
    if rc == 77:
        pytest.skip( lastLine( out, 'SKIP:' ) )
    # A failed check can leave a network behind. The next check needs a clean system.
    subprocess.run( [ 'sudo', 'env', 'PATH=' + env[ 'PATH' ], 'mn', '-c' ],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False )
    if rc == 75:
        pytest.fail( 'INFRA: ' + lastLine( out, 'INFRA:' ), pytrace=False )
    if rc in ( 124, 137 ):
        pytest.fail( 'TIMEOUT after %ds' % limit, pytrace=False )
    pytest.fail( 'exit code %d, the end of the output:\n%s' %
                 ( rc, '\n'.join( out.splitlines()[ -5: ] ) ), pytrace=False )
