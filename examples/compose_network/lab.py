#!/usr/bin/env python3

"""
lab.py: a lab container on the network of a Compose project

net.addExternal() attaches the switch s1 to the bridge of the network of
compose.yaml. lab.yaml gives that bridge the name cnet-app0. The lab
container d1 has an address in the upper half of the subnet.

    sudo docker compose -f compose.yaml -f lab.yaml up -d
    sudo env PATH="$PATH" python3 lab.py
    containernet> d1 curl -s tftp://172.30.0.10/marker
    containernet> exit
    sudo docker compose -f compose.yaml -f lab.yaml down

The project keeps running when the lab stops.
"""

from mininet.cli import CLI
from mininet.log import setLogLevel
from mininet.net import Containernet
from mininet.node import OVSBridge

if __name__ == '__main__':
    setLogLevel( 'info' )
    net = Containernet( controller=None )
    s1 = net.addSwitch( 's1', cls=OVSBridge )
    d1 = net.addDocker( 'd1', dimage='containernet_example:debian13',
                        ip='172.30.0.129/24', network_mode='none' )
    net.addLink( d1, s1 )
    net.addExternal( 'cnet-app0', s1 )
    net.start()
    CLI( net )
    net.stop()
