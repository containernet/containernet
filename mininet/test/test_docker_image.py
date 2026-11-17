"""Test the image and the container settings of Docker hosts: a failed
   pull raises."""

import unittest

import docker

from mininet.clean import cleanup
from mininet.node import Docker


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


if __name__ == '__main__':
    unittest.main()
