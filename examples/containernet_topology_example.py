#!/usr/bin/env python3

"""
Create a tree network of Docker hosts, and run the CLI on it.
TreeContainerNet uses the Containernet constructor. Containernet
overrides the buildFromTopo functionality and adds Docker hosts
instead. The tree has depth 2 and fanout 2: 3 switches and
4 Docker hosts. For a larger tree, raise the fanout. Each host
is one container.
"""

from mininet.cli import CLI
from mininet.log import setLogLevel
from mininet.node import OVSSwitch
from mininet.topolib import TreeContainerNet

if __name__ == '__main__':
    setLogLevel( 'info' )
    network = TreeContainerNet( depth=2, fanout=2, switch=OVSSwitch )
    network.run( CLI, network )
