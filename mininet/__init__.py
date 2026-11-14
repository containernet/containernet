"Docstring to silence pylint; ignores --ignore option for __init__.py"

import os

# Mininet runs programs from the sbin directories, such as iptables, tc and
# sysctl. "sudo -E env PATH=$PATH" keeps the PATH of the user, and on Debian
# that PATH has no sbin directory. Add the missing ones.
# Without PATH, use the default of the shells, which has /usr/local/bin.
_path = os.environ.get(
    'PATH', '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
    ).split( os.pathsep )
os.environ[ 'PATH' ] = os.pathsep.join(
    _path + [ d for d in ( '/usr/local/sbin', '/usr/sbin', '/sbin' )
              if d not in _path ] )
