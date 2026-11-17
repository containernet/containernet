"""Test the image and the container settings of Docker hosts: a failed
   pull raises, a host without limits gets no update call, and a host
   publishes no port on the addresses of the host by default."""

import unittest
from unittest import mock

import docker

from mininet.clean import cleanup
from mininet.net import Containernet
from mininet.node import Docker

IMAGE = 'containernet_example:debian13'


class testDockerImage( unittest.TestCase ):
    "Test the image and the container settings of Docker hosts"

    @staticmethod
    def tearDown():
        cleanup()

    def testPullFails( self ):
        "A failed pull of a missing image raises an error"
        # Only the image code runs: no container, no network
        d = Docker.__new__( Docker )
        d.d_client = docker.from_env()
        d.dcli = d.d_client.api
        # No registry listens on port 1, so the pull must fail
        with self.assertRaises( docker.errors.APIError ):
            d._check_image_exists( 'localhost:1/cn-missing:none', True )

    def testNoUpdateWithoutLimits( self ):
        "A host without limits gets no update call and no cgroup parent"
        net = Containernet( controller=None )
        try:
            with mock.patch.object( docker.APIClient,
                                    'update_container' ) as update:
                d1 = net.addDocker( 'd1', dimage=IMAGE )
            self.assertEqual( update.call_args_list, [] )
            hc = d1.dcli.inspect_container( d1.dc )[ 'HostConfig' ]
            self.assertEqual( hc[ 'CgroupParent' ], '' )
        finally:
            net.stop()

    def testOneClientForAllHosts( self ):
        "The hosts share one client, so the engine gets one version request"
        net = Containernet( controller=None )
        version = docker.APIClient._retrieve_server_version
        try:
            with mock.patch.object( docker.APIClient,
                                    '_retrieve_server_version',
                                    autospec=True,
                                    side_effect=version ) as call:
                net.addDocker( 'd1', dimage=IMAGE )
                net.addDocker( 'd2', dimage=IMAGE )
            self.assertLess( call.call_count, 2 )
        finally:
            net.stop()

    def testNoPublishedPorts( self ):
        "An exposed port of a host gets no host port by default"
        net = Containernet( controller=None )
        try:
            d1 = net.addDocker( 'd1', dimage=IMAGE, ports=[ 8080 ] )
            self.assertFalse( d1.dcli.port( d1.dc, 8080 ) )
        finally:
            net.stop()


if __name__ == '__main__':
    unittest.main()
