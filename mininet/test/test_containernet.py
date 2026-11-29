import pytest
import unittest
import os
import subprocess
import time
import docker
from mininet.net import Containernet
from mininet.node import Controller
from mininet.link import TCLink
from mininet.topolib import TreeContainerNet
from mininet.clean import cleanup


def find_test_container(filename=""):
    """
    Returns absolute path to given file in misc/ folder.
    """
    abs_path = os.path.dirname(__file__).replace(
        "mininet/test", "")
    return os.path.join(abs_path,
                        "examples/example-containers/{}".format(filename))


class testImageBuilding( unittest.TestCase ):

    def testaddDocker(self):
        net = Containernet(controller=Controller)
        path = find_test_container()
        d2 = net.addDocker("d2", ip='10.0.0.252',
                           build_params={"dockerfile": "Dockerfile.alpine3",
                                         "path": path})
        self.assertTrue(d2._check_image_exists(_id=d2.dimage))
        d3 = net.addDocker("d3", ip='10.0.0.253',
                           dimage="alpine_test",
                           build_params={"dockerfile": "Dockerfile.alpine3",
                                         "path": path})
        self.assertTrue(d3._check_image_exists("alpine_test"))
        d4 = net.addDocker("d4", ip='10.0.0.254',
                           build_params={"dockerfile": "Dockerfile.alpine3",
                                         "tag": "alpine_test_2",
                                         "path": path})
        self.assertTrue(d4._check_image_exists("alpine_test_2"))

    @staticmethod
    def tearDown():
        cleanup()

    @staticmethod
    def setUp():
        pass


class simpleTestTopology( unittest.TestCase ):
    """
        Helper class to do basic test setups.
        s1 -- s2 -- s3 -- ... -- sN
    """

    def __init__(self, *args, **kwargs):
        self.net = None
        self.s = []  # list of switches
        self.h = []  # list of hosts
        self.d = []  # list of docker containers
        self.docker_cli = None
        super(simpleTestTopology, self).__init__(*args, **kwargs)

    def createNet(
            self,
            nswitches=1, nhosts=0, ndockers=0,
            autolinkswitches=False):
        """
        Creates a Mininet instance and automatically adds some
        nodes to it.
        """
        # start() does not wait for the switches to connect to the
        # controller, and a secure-mode switch drops packets until then.
        # OVS reports the connection within 5 s. Wait at most 30 s.
        self.net = Containernet( controller=Controller, waitConnected=30 )
        self.net.addController( 'c0' )

        # add some switches
        for i in range(0, nswitches):
            self.s.append(self.net.addSwitch('s%d' % i))
        # if specified, chain all switches
        if autolinkswitches:
            for i in range(0, len(self.s) - 1):
                self.net.addLink(self.s[i], self.s[i + 1])
        # add some hosts
        for i in range(0, nhosts):
            self.h.append(self.net.addHost('h%d' % i))
        # add some dockers
        for i in range(0, ndockers):
            self.d.append(self.net.addDocker('d%d' % i, dimage="containernet_example:debian13"))

    def startNet(self):
        self.net.start()

    def stopNet(self):
        self.net.stop()
        self.s = []
        self.h = []
        self.d = []

    def getDockerCli(self):
        """
        Helper to interact with local docker instance.
        """
        if self.docker_cli is None:
            self.docker_cli = docker.from_env().api
        return self.docker_cli

    @staticmethod
    def setUp():
        pass

    @staticmethod
    def tearDown():
        cleanup()

    def getContainernetContainers(self):
        """
        List the containers managed by containernet
        """
        return self.getDockerCli().containers(filters={"label": "com.containernet"})


class testContainernetConnectivity( simpleTestTopology ):
    """
    Tests to check connectivity of Docker containers within
    the emulated network.
    """

    def testHostDocker( self ):
        """
        d1 -- h1
        """
        # create network
        self.createNet(nswitches=0, nhosts=1, ndockers=1)
        # setup links
        self.net.addLink(self.h[0], self.d[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 1)
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.pingAll() <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testDockerDocker( self ):
        """
        d1 -- d2
        """
        # create network
        self.createNet(nswitches=0, nhosts=0, ndockers=2)
        # setup links
        self.net.addLink(self.d[0], self.d[1])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 2)
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.pingAll() <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testHostSwtichDocker( self ):
        """
        d1 -- s1 -- h1
        """
        # create network
        self.createNet(nswitches=1, nhosts=1, ndockers=1)
        # setup links
        self.net.addLink(self.h[0], self.s[0])
        self.net.addLink(self.d[0], self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 1)
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.pingAll() <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testDockerSwtichDocker( self ):
        """
        d1 -- s1 -- d2
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=2)
        # setup links
        self.net.addLink(self.d[0], self.s[0])
        self.net.addLink(self.d[1], self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 2)
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.pingAll() <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testDockerMultipleInterfaces( self ):
        """
        d1 -- s1 -- d2 -- s2 -- d3
        d2 has two interfaces, each with its own subnet
        """
        # create network
        self.createNet(nswitches=2, nhosts=0, ndockers=2)
        # add additional Docker with special IP
        self.d.append(self.net.addDocker(
            'd%d' % len(self.d), ip="11.0.0.2", dimage="containernet_example:debian13"))
        # setup links
        self.net.addLink(self.s[0], self.s[1])
        self.net.addLink(self.d[0], self.s[0])
        self.net.addLink(self.d[1], self.s[0])
        self.net.addLink(self.d[2], self.s[1])
        # special link that add second interface to d2
        self.net.addLink(
            self.d[1], self.s[1], params1={"ip": "11.0.0.1/8"})

        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 3)
        self.assertTrue(len(self.net.hosts) == 3)
        # check connectivity by using ping
        self.assertTrue(self.net.ping([self.d[0], self.d[1]]) <= 0.0)
        self.assertTrue(self.net.ping([self.d[2]], manualdestip="11.0.0.1") <= 0.0)
        self.assertTrue(self.net.ping([self.d[1]], manualdestip="11.0.0.2") <= 0.0)
        # stop Mininet network
        self.stopNet()


class testContainernetContainerCommandExecution( simpleTestTopology ):
    """
    Test to check the command execution inside Docker containers by
    using the Mininet API.
    """

    def testCommandSimple( self ):
        """
        d1 ls
        d1 ip link
        d1 ping 127.0.0.1 -c 3
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=1)
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(self.d[0], self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 1)
        self.assertTrue("etc" in self.d[0].cmd("ls"))
        self.assertTrue("d0-eth0" in self.d[0].cmd("ip link"))
        self.assertTrue("0%" in self.d[0].cmd("ping 127.0.0.1 -c 3"))
        # stop Mininet network
        self.stopNet()

    def testNetCmdStoppedContainer( self ):
        """
        d0 stops: a command of the network setup gives an error line
        and runs nothing
        """
        self.createNet(nswitches=1, nhosts=0, ndockers=1)
        self.net.addLink(self.d[0], self.s[0])
        self.startNet()
        self.getDockerCli().stop(self.d[0].did, timeout=0)
        for run in (lambda: self.d[0].netCmd("ip link"),
                    lambda: self.d[0].netPexec(["ip", "link"])[0]):
            with self.assertLogs('mininet', level='ERROR') as logs:
                out = run()
            self.assertEqual(out, '')
            self.assertIn("Can't connect to Container", ''.join(logs.output))
        self.stopNet()

    def testNetCmdRestartedContainer( self ):
        """
        d0 restarts: a command of the network setup and a new link go
        into the network namespace of the restarted container
        """
        self.createNet(nswitches=1, nhosts=0, ndockers=1)
        self.net.addLink(self.d[0], self.s[0])
        self.startNet()
        cli = self.getDockerCli()
        cli.restart(self.d[0].did, timeout=0)
        pid = cli.inspect_container(self.d[0].did)['State']['Pid']
        netns = os.readlink('/proc/%d/ns/net' % pid)
        self.assertEqual(self.d[0].netCmd('readlink /proc/self/ns/net').strip(), netns)
        self.net.addLink(self.d[0], self.s[0], params1={"ip": "10.0.0.9/8"})
        self.assertIn('10.0.0.9/8', self.d[0].netCmd('ip addr show d0-eth1'))
        self.stopNet()

    def testStopWithStopTimeout( self ):
        """
        A docker stop of the user gives the dcmd the stop timeout of
        the engine: a dcmd that ends on SIGTERM ends with its own code
        """
        self.createNet(nswitches=0, nhosts=0, ndockers=0)
        d0 = self.net.addDocker(
            'd0', dimage="containernet_example:debian13",
            dcmd="bash -c 'trap \"exit 3\" TERM; while :; do sleep 1; done'")
        self.startNet()
        cli = self.getDockerCli()
        cli.stop(d0.did)
        self.assertEqual(cli.inspect_container(d0.did)['State']['ExitCode'], 3)
        self.stopNet()

    def testCapAddTuple( self ):
        """
        cap_add can be a tuple, and a list of the caller stays as it is
        """
        caps = ['net_admin']
        self.createNet(nswitches=0, nhosts=0, ndockers=0)
        d0 = self.net.addDocker('d0', dimage="containernet_example:debian13",
                                cap_add=('net_admin', 'sys_admin'))
        self.net.addDocker('d1', dimage="containernet_example:debian13",
                           cap_add=caps)
        self.assertEqual(caps, ['net_admin'])
        self.assertIn('net_raw', d0.cap_add)
        self.startNet()
        self.stopNet()


class testContainernetDynamicTopologies( simpleTestTopology ):
    """
    Tests to check dynamic topology support which allows to add
    and remove containers to/from a running Mininet network instance.
    """

    def testRemoveWithoutStopTimeout( self ):
        """
        The removal of a container does not wait for the stop timeout
        of the engine (10 s)
        """
        self.createNet(nswitches=0, nhosts=0, ndockers=1)
        self.startNet()
        start = time.monotonic()
        self.d[0].terminate()
        took = time.monotonic() - start
        self.stopNet()
        self.assertLess(took, 5)

    def testRemoveSharedNamespace( self ):
        """
        d1 shares the IPC namespace of d0: removeDocker() of d0 returns,
        with an error line if the engine refuses, and stop() removes both
        """
        self.createNet(nswitches=0, nhosts=0, ndockers=0)
        self.net.addDocker('d0', dimage="containernet_example:debian13",
                           ipc_mode="shareable")
        self.net.addDocker('d1', dimage="containernet_example:debian13",
                           ipc_mode="container:mn.d0")
        self.startNet()
        with self.assertLogs('mininet', level='DEBUG') as logs:
            removed = self.net.removeDocker('d0')
        if not removed:
            # Podman refuses to remove a container whose namespace is shared
            self.assertIn('mn.d0', ''.join(logs.output))
        self.stopNet()
        self.assertEqual(self.getDockerCli().containers(
            all=True, filters={"label": "com.containernet"}), [])

    def testSimpleAdd( self ):
        """
        start: d0 -- s0
        add d1
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=1)
        # setup links
        self.net.addLink(self.s[0], self.d[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 1)
        self.assertTrue(len(self.net.hosts) == 1)
        # add d2 and connect it on-the-fly
        d2 = self.net.addDocker('d2', dimage="containernet_example:debian13")
        self.net.addLink(d2, self.s[0], params1={"ip": "10.0.0.254/8"})
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 2)
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.ping([self.d[0]], manualdestip="10.0.0.254") <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testSimpleRemove( self ):
        """
        start: d0 -- s0 -- d1
        remove d1
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=2)
        # setup links
        self.net.addLink(self.s[0], self.d[0])
        self.net.addLink(self.s[0], self.d[1])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 2)
        self.assertTrue(len(self.net.hosts) == 2)
        self.assertTrue(len(self.net.links) == 2)
        # check connectivity by using ping
        self.assertTrue(self.net.ping([self.d[0]], manualdestip="10.0.0.2") <= 0.0)
        # remove d2 on-the-fly
        self.net.removeLink(node1=self.d[1], node2=self.s[0])
        self.net.removeDocker(self.d[1])
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 1)
        self.assertTrue(len(self.net.hosts) == 1)
        self.assertTrue(len(self.net.links) == 1)
        # check connectivity by using ping (now it should be broken)
        self.assertTrue(self.net.ping(
            [self.d[0]], manualdestip="10.0.0.2", timeout=1) >= 100.0)
        # stop Mininet network
        self.stopNet()

    def testFullyDynamic( self ):
        """
        start: s1 -- h1 (for ping tests)
        add d0, d1, d2, d3
        remove d0, d1
        add d4
        remove d2, d3, d4
        """
        # create network
        self.createNet(nswitches=1, nhosts=1, ndockers=0)
        # setup links
        self.net.addLink(self.s[0], self.h[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 0)
        self.assertTrue(len(self.net.hosts) == 1)
        self.assertTrue(len(self.net.links) == 1)
        # add some containers: d0, d1, d2, d3
        d0 = self.net.addDocker('d0', dimage="containernet_example:debian13")
        self.net.addLink(d0, self.s[0], params1={"ip": "10.0.0.200/8"})
        d1 = self.net.addDocker('d1', dimage="containernet_example:debian13")
        self.net.addLink(d1, self.s[0], params1={"ip": "10.0.0.201/8"})
        d2 = self.net.addDocker('d2', dimage="containernet_example:debian13")
        self.net.addLink(d2, self.s[0], params1={"ip": "10.0.0.202/8"})
        d3 = self.net.addDocker('d3', dimage="containernet_example:debian13")
        self.net.addLink(d3, self.s[0], params1={"ip": "10.0.0.203/8"})
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 4)
        self.assertTrue(len(self.net.hosts) == 5)
        self.assertTrue(len(self.net.links) == 5)
        # check connectivity by using ping
        self.assertTrue(self.net.ping([self.h[0]], manualdestip="10.0.0.200") <= 0.0)
        self.assertTrue(self.net.ping([self.h[0]], manualdestip="10.0.0.201") <= 0.0)
        self.assertTrue(self.net.ping([self.h[0]], manualdestip="10.0.0.202") <= 0.0)
        self.assertTrue(self.net.ping([self.h[0]], manualdestip="10.0.0.203") <= 0.0)
        # remove d0, d1
        self.net.removeLink(node1=d0, node2=self.s[0])
        self.net.removeDocker(d0)
        self.net.removeLink(node1=d1, node2=self.s[0])
        self.net.removeDocker(d1)
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 2)
        self.assertTrue(len(self.net.hosts) == 3)
        self.assertTrue(len(self.net.links) == 3)
        # check connectivity by using ping
        self.assertTrue(self.net.ping(
               [self.h[0]], manualdestip="10.0.0.200", timeout=1) >= 100.0)
        self.assertTrue(self.net.ping(
               [self.h[0]], manualdestip="10.0.0.201", timeout=1) >= 100.0)
        # add container: d4
        d4 = self.net.addDocker('d4', dimage="containernet_example:debian13")
        self.net.addLink(d4, self.s[0], params1={"ip": "10.0.0.204/8"})
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 3)
        self.assertTrue(len(self.net.hosts) == 4)
        self.assertTrue(len(self.net.links) == 4)
        # check connectivity by using ping
        self.assertTrue(self.net.ping([self.h[0]], manualdestip="10.0.0.204") <= 0.0)
        # remove all containers
        self.net.removeLink(node1=d2, node2=self.s[0])
        self.net.removeDocker(d2)
        self.net.removeLink(node1=d3, node2=self.s[0])
        self.net.removeDocker(d3)
        self.net.removeLink(node1=d4, node2=self.s[0])
        self.net.removeDocker(d4)
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 0)
        self.assertTrue(len(self.net.hosts) == 1)
        self.assertTrue(len(self.net.links) == 1)
        # check connectivity by using ping
        self.assertTrue(self.net.ping(
               [self.h[0]], manualdestip="10.0.0.202", timeout=1) >= 100.0)
        self.assertTrue(self.net.ping(
               [self.h[0]], manualdestip="10.0.0.203", timeout=1) >= 100.0)
        self.assertTrue(self.net.ping(
               [self.h[0]], manualdestip="10.0.0.204", timeout=1) >= 100.0)
        # stop Mininet network
        self.stopNet()


class testContainernetTCLinks( simpleTestTopology ):
    """
    Tests to check TCLinks together with Docker containers.
    """

    def testCustomDelay( self ):
        """
        d0,d1 -- s0 --delay-- d2
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=3)
        # setup links
        self.net.addLink(self.s[0], self.d[0])
        self.net.addLink(self.s[0], self.d[1])
        self.net.addLink(self.s[0], self.d[2], cls=TCLink, delay="100ms")
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 3)
        self.assertTrue(len(self.net.hosts) == 3)
        # check connectivity by using ping: default link
        _, _, res = self.net.pingFull([self.d[0]], manualdestip="10.0.0.2")[0]
        self.assertLessEqual(res[3], 100)
        # check connectivity by using ping: delayed TCLink
        _, _, res = self.net.pingFull([self.d[0]], manualdestip="10.0.0.3")[0]
        self.assertGreaterEqual(res[3], 200)
        self.assertLessEqual(res[3], 500)
        # stop Mininet network
        self.stopNet()

    def testCustomLoss( self ):
        """
        d0,d1 -- s0 --loss-- d2
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=3)
        # setup links
        self.net.addLink(self.s[0], self.d[0])
        self.net.addLink(self.s[0], self.d[1])
        self.net.addLink(
            self.s[0], self.d[2], cls=TCLink, loss=100)  # 100% loss
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.getContainernetContainers()) == 3)
        self.assertTrue(len(self.net.hosts) == 3)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping(
               [self.d[0]], manualdestip="10.0.0.2", timeout=1) <= 0.0)
        # check connectivity by using ping: lossy TCLink (100%)
        self.assertTrue(self.net.ping(
               [self.d[0]], manualdestip="10.0.0.3", timeout=1) >= 100.0)
        # stop Mininet network
        self.stopNet()


class testContainernetContainerResourceLimitAPI( simpleTestTopology ):
    """
    Test to check the resource limitation API of the Docker integration.
    TODO: Also check if values are set correctly in to running containers,
    e.g., with: docker inspect mn.d1 CLI calls?
    """

    def testCPUShare( self ):
        """
        d1, d2 with CPU share limits
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker('d0', ip='10.0.0.1', dimage="containernet_example:debian13", cpu_shares=10)
        d1 = self.net.addDocker('d1', ip='10.0.0.2', dimage="containernet_example:debian13", cpu_shares=90)
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(d0, self.s[0])
        self.net.addLink(d1, self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping([d0, d1]) <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testCPULimitCFSBased( self ):
        """
        d1, d2 with CPU share limits
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker(
            'd0', ip='10.0.0.1', dimage="containernet_example:debian13",
            cpu_period=50000, cpu_quota=10000)
        d1 = self.net.addDocker(
            'd1', ip='10.0.0.2', dimage="containernet_example:debian13",
            cpu_period=50000, cpu_quota=10000)
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(d0, self.s[0])
        self.net.addLink(d1, self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping([d0, d1]) <= 0.0)
        # stop Mininet network
        self.stopNet()

    def testMemLimits( self ):
        """
        d1, d2 with CPU share limits
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker(
            'd0', ip='10.0.0.1', dimage="containernet_example:debian13",
            mem_limit=132182016)
        d1 = self.net.addDocker(
            'd1', ip='10.0.0.2', dimage="containernet_example:debian13",
            mem_limit=132182016)
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(d0, self.s[0])
        self.net.addLink(d1, self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping([d0, d1]) <= 0.0)
        # stop Mininet network
        self.stopNet()

    @pytest.mark.skipif(os.environ.get("CONTAINERNET_NESTED") is not None,
                        reason="not in nested Docker deployment")
    def testRuntimeCPULimitUpdate(self):
        """
        Test CPU limit update at runtime
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker(
            'd0', ip='10.0.0.1', dimage="containernet_example:debian13",
            cpu_share=0.3)
        d1 = self.net.addDocker(
            'd1', ip='10.0.0.2', dimage="containernet_example:debian13",
            cpu_period=50000, cpu_quota=10000)
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(d0, self.s[0])
        self.net.addLink(d1, self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping([d0, d1]) <= 0.0)
        # update limits
        d0.updateCpuLimit(cpu_shares=512)
        self.assertEqual(d0.resources['cpu_shares'], 512)
        d1.updateCpuLimit(cpu_period=50001, cpu_quota=20000)
        self.assertEqual(d1.resources['cpu_period'], 50001)
        self.assertEqual(d1.resources['cpu_quota'], 20000)
        # stop Mininet network
        self.stopNet()

    @pytest.mark.skipif(os.environ.get("CONTAINERNET_NESTED") is not None,
                        reason="not in nested Docker deployment")
    def testRuntimeMemoryLimitUpdate(self):
        """
        Test mem limit update at runtime
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker(
            'd0', ip='10.0.0.1', dimage="containernet_example:debian13",
            mem_limit=132182016)
        d1 = self.net.addDocker(
            'd1', ip='10.0.0.2', dimage="containernet_example:debian13",
        )
        # setup links (we always need one connection to suppress warnings)
        self.net.addLink(d0, self.s[0])
        self.net.addLink(d1, self.s[0])
        # start Mininet network
        self.startNet()
        # check number of running docker containers
        self.assertTrue(len(self.net.hosts) == 2)
        # check connectivity by using ping: default link
        self.assertTrue(self.net.ping([d0, d1]) <= 0.0)
        # update limits
        d0.updateMemoryLimit(mem_limit=66093056)
        self.assertEqual(d0.resources['mem_limit'], 66093056)
        d1.updateMemoryLimit(memswap_limit=-1)
        self.assertEqual(d1.resources['memswap_limit'], None)
        # stop Mininet network
        self.stopNet()


class testContainernetVolumeAPI( simpleTestTopology ):
    """
    Test the volume API.
    """

    def testContainerVolumes( self ):
        """
        d1, d2 with volumes
        """
        # create network
        self.createNet(nswitches=1, nhosts=0, ndockers=0)
        # add dockers
        d0 = self.net.addDocker('d0', ip='10.0.0.1', dimage="containernet_example:debian13", volumes=["/:/mnt/vol1:rw"])
        d1 = self.net.addDocker('d1', ip='10.0.0.2', dimage="containernet_example:debian13", volumes=["/:/mnt/vol1:rw", "/:/mnt/vol2:rw"])
        # start Mininet network
        self.startNet()
        # check if we can see the root file system
        self.assertTrue("etc" in d0.cmd("ls /mnt/vol1"))
        self.assertTrue("etc" in d1.cmd("ls /mnt/vol1"))
        self.assertTrue("etc" in d1.cmd("ls /mnt/vol2"))
        # stop Mininet network
        self.stopNet()


class testCustomTopologies( unittest.TestCase ):
    """
    Test the behaviour of custom containernet topologies.
    """

    def testTreeTopology( self ):
        net = TreeContainerNet(2, 2, dimage="containernet_example:debian13")
        dropped = net.run( net.pingAll )
        self.assertEqual( dropped, 0 )

    @pytest.mark.skipif(os.environ.get("CONTAINERNET_NESTED") is not None,
                        reason="not in nested Docker deployment")
    def testNATWithTreeTopology( self ):
        # In order to test the NAT we spin up another network on the host which
        # is only accessible through a NAT in the Mininet network.
        dockerClient = docker.from_env()
        # A Mininet host reaches the subnet 10.0.0.0/8 directly, not through
        # the NAT. So the network needs a subnet outside of it. Podman would
        # take 10.89.0.0/24.
        network = dict(
            name="test-nat-network",
            driver="bridge",
            ipam=docker.types.IPAMConfig(
                pool_configs=[docker.types.IPAMPool(subnet="172.31.254.0/24")]),
            labels={"com.containernet": ""}
        )
        # Docker 28 and later block routed access from outside the bridge
        # to the containers, unless the network allows it. Docker 27
        # refuses the gateway mode nat-unprotected and does not block it.
        try:
            dockerClient.networks.create(
                options={"com.docker.network.bridge.gateway_mode_ipv4":
                         "nat-unprotected"},
                **network
            )
        except docker.errors.APIError as e:
            if "gateway_mode_ipv4" not in str(e):
                raise
            dockerClient.networks.create(**network)
        otherContainer = dockerClient.containers.run(
            "containernet_example:debian13",
            network="test-nat-network",
            stdin_open=True,
            detach=True,
            tty=True,
            labels=["com.containernet"]
        )
        # Reload the container to fetch all attributes:
        otherContainer.reload()
        otherContainerIp = otherContainer.attrs['NetworkSettings']['Networks']['test-nat-network']['IPAddress']

        net = TreeContainerNet(2, 2, dimage="containernet_example:debian13")
        net.addNAT().configDefault()
        net.start()

        # Assert that we can reach a container in the other network.
        pingResult = net.ping([net.hosts[0]], manualdestip=otherContainerIp)
        self.assertEqual(pingResult, 0)

        # We only stop this network, tearDown will take care of the extra container.
        net.stop()

    @staticmethod
    def tearDown():
        # cleanup() removes the containers, then the networks go
        cleanup()
        with open(os.devnull, 'w') as devnull:
            subprocess.call(
                "docker network rm $(docker network ls --filter 'label=com.containernet' -q)",
                stdout=devnull,
                stderr=devnull,
                shell=True)


if __name__ == '__main__':
    unittest.main()
