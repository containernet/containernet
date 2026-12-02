# Containernet 4.x beta

<img align="left" width="200" height="200" style="margin: 30px 30px 0 0" src="/assets/logo.png" />

Containernet is a fork of the [Mininet](http://mininet.org) network emulator. It uses [Docker](https://www.docker.com) containers as hosts in emulated network topologies. With it, you can build networking and cloud emulators and testbeds.

This file describes the 4.x beta line of an unofficial fork of Containernet. Version 4 keeps the core Python API of Mininet and Containernet 3: `Containernet`, `addDocker()`, `addSwitch()`, `addLink()` and the CLI. It adds labs with host devices, VMs and Docker Compose networks. It removes parts that do not work on current systems. [Breaking changes](#breaking-changes) lists what changed or went away.

## State of this branch

This branch is the 4.x beta line. Beta means three things:

- The API and the behavior can change from one beta to the next.
- Each beta passes the complete test suite on the supported systems.
- The project promises no final release and no date.

The current beta is `4.0.0b1`. `mn --version` prints it.

## Supported systems

- Ubuntu 24.04 and 26.04
- Debian 13
- Kali Linux (rolling release)

The test suite passes on these systems before each push. Other Debian-based distributions can work, and they are not tested. Ubuntu 22.04 is not supported.

## Requirements

- A machine with one of the supported systems. A VM is fine.
- A user with `sudo` rights. Containernet needs root rights to create the network.
- Access to the internet for the packages and the container images.
- Python 3. The tests pass with Python 3.12 on Ubuntu 24.04, 3.13 on Debian 13 and 3.14 on Ubuntu 26.04 and Kali.
- cgroup v2 for a `CPULimitedHost`. Each supported system boots with cgroup v2 by default.

The playbook installs everything else: Docker, Open vSwitch, the network tools, `mnexec` and the example image.

## Installation

Containernet runs on bare metal, in a VM, or in a nested Docker container. All three use the same Ansible playbook.

### Option 1: Direct installation

A direct installation installs Containernet on the operating system of a physical machine or a VM, not inside a container. This option is the most flexible.

First, install Ansible and git:

```bash
sudo apt-get install ansible git
```

Then clone the repository:

```bash
git clone -b 4.x-beta https://github.com/MeatBunny/containernet.git
```

Run the Ansible playbook to install the dependencies:

```bash
sudo ansible-playbook -i "localhost," -c local containernet/ansible/install.yml
```

The playbook installs the packages, Docker and Open vSwitch. It builds and installs `mnexec` and builds the example image `containernet_example:debian13`. If NetworkManager is installed, the playbook also tells it to leave the devices of a lab alone ([doc/vm-integration.md](doc/vm-integration.md)).

The clone can have any name and any place. Give the path of its `ansible/install.yml` to the playbook. You can run the playbook again, for example after a `git pull`. To install Podman in place of Docker, follow [doc/podman.md](doc/podman.md).

Finally, install Containernet in a virtual environment (venv). On the supported systems, pip does not install into the Python of the system, also not for root (PEP 668, the error `externally-managed-environment`). Create the venv in the clone and activate it:

```bash
cd containernet
python3 -m venv venv
source venv/bin/activate
```

Then run one of these four `pip install` lines. In edit mode, a change of the clone shows at once. The extra `test` adds the packages that the tests need.

```bash
# Edit mode
pip install -e .
# Normal mode
pip install .
# Normal mode with the extra "test"
pip install ".[test]"
# Edit mode with the extra "test"
pip install -e ".[test]"
```

To install the man pages of `mn` and `mnexec`, run this command in the venv:

```bash
sudo env PATH="$PATH" make install-manpages
```

Activate the venv again in each new shell with `source venv/bin/activate`. After the install, go to [Get started](#get-started).

### Option 2: Nested Docker deployment

Containernet can run in a privileged Docker container (nested container deployment). This branch does not publish an image, so build the image from your clone.

**Attention:** The nested container deployment does not support resource limits of containers, for example CPU share limits. If you need these limits, use a direct installation.

The host needs Docker. Build the image in the directory of the clone:

```bash
sudo docker build -t containernet/containernet .
```

The image build runs the same playbook. It installs Containernet with the extra `test` in the venv `/opt/venv` of the image.

The examples use the example image `containernet_example:debian13`. The container uses the Docker of the host, so build this image on the host:

```bash
sudo docker build -t containernet_example:debian13 -f examples/example-containers/Dockerfile.debian13 examples/example-containers
```

Start the default example of Containernet:

```bash
sudo docker run --name containernet -it --rm --privileged --pid='host' --net='host' -v /var/run/docker.sock:/var/run/docker.sock containernet/containernet
```

Or start a container with a shell:

```bash
sudo docker run --name containernet -it --rm --privileged --pid='host' --net='host' -v /var/run/docker.sock:/var/run/docker.sock containernet/containernet /bin/bash
```

If the container takes a very long time to create controllers, add `--ulimit nofile=524288:524288` to the `docker` command. The cause is in `mnexec.c`. It closes each file descriptor that can be open, and the limit of open files can be very high. The `nofile` value in the container does not have to match the value of the host shell.

## Get started

Containernet works like Mininet. A topology is a Python script, and the `mn` command starts the standard topologies of Mininet. This section assumes a direct installation.

### Run a basic example

Go to the `containernet` directory and activate the venv. Containernet is installed in a venv, but it needs root rights. Start the example topology with this command:

```bash
sudo env PATH="$PATH" python3 examples/containernet_example.py
```

The example starts two Docker containers `d1` and `d2` on two switches, pings between them and opens the CLI.

`env PATH="$PATH"` gives the command the `PATH` of your venv. Do not use `sudo -E` for this. The `sudo` of Ubuntu 26.04 and later (sudo-rs) ignores `-E`. `sudo` does not give most other variables of your environment to the command. If the command needs one of them, give it in the same way. For example, for `DOCKER_HOST`:

```bash
sudo env PATH="$PATH" DOCKER_HOST="$DOCKER_HOST" python3 examples/containernet_example.py
```

### The CLI and the mn command

After the start of the network, the Mininet CLI shows the prompt `containernet>`. A command that starts with a node name runs in that node. For example:

- `containernet> d1 ip address` shows the addresses of container `d1`.
- `containernet> d1 ping -c4 d2` pings from `d1` to `d2`.
- `containernet> pingall` pings between all hosts.
- `containernet> help` lists the commands of the CLI.

`containernet> exit` ends the CLI. The script then stops the network.

From another shell, `util/m d1 hostname` runs a command in the container `d1`.

The `mn` command starts a standard topology without a script, for example:

```bash
sudo env PATH="$PATH" mn --test pingall
```

`sudo env PATH="$PATH" mn -h` lists the options of `mn`.

### Run a client-server example

This example emulates a web server and a client that sends requests to it. It needs a server image and a client image.
First, change into the `examples/basic_webserver` directory. It holds the Python web server `app.py`, the two Dockerfiles and the topology script `demo.py`.

The `docker` commands use `sudo`, because the installation does not add your user to the `docker` group. If you added your user to the `docker` group as described [here](https://docs.docker.com/engine/install/linux-postinstall/), you can omit `sudo`.

To build the server image, run:

```bash
sudo docker build -f Dockerfile.server -t test_server:latest .
```

The client sends a request with `curl`. To build the client image, run:

```bash
sudo docker build -f Dockerfile.client -t test_client:latest .
```

Then start the topology script `demo.py`:

```bash
sudo env PATH="$PATH" python3 demo.py
```

If the example works, it shows this output:

```txt
Execute: client.cmd("time curl 10.0.0.251")
Hello world.
```

The script then opens the CLI. Type `exit` to stop the network.

### Write a topology script

A topology script creates a `Containernet` object, adds nodes and links, starts the network and stops it at the end. This script connects two containers through one switch:

```python
from mininet.net import Containernet
from mininet.node import Controller
from mininet.cli import CLI
from mininet.log import setLogLevel

setLogLevel('info')
net = Containernet(controller=Controller)
net.addController('c0')
d1 = net.addDocker('d1', ip='10.0.0.251', dimage="containernet_example:debian13")
d2 = net.addDocker('d2', ip='10.0.0.252', dimage="containernet_example:debian13")
s1 = net.addSwitch('s1')
net.addLink(d1, s1)
net.addLink(d2, s1)
net.start()
CLI(net)
net.stop()
```

You can also add hosts with resource restrictions or mounted volumes:

```python
from mininet.node import Docker
# ...

d1 = net.addDocker('d1', ip='10.0.0.251', dimage="containernet_example:debian13")
d2 = net.addDocker('d2', ip='10.0.0.252', dimage="containernet_example:debian13", cpu_period=50000, cpu_quota=25000)
d3 = net.addHost('d3', ip='11.0.0.253', cls=Docker, dimage="containernet_example:debian13", cpu_shares=20)
d4 = net.addDocker('d4', dimage="containernet_example:debian13", volumes=["/:/mnt/vol1:rw"])

# ...
```

A link with `cls=TCLink` gets a delay, a bandwidth, a loss and a jitter:

```python
from mininet.link import TCLink
# ...
net.addLink(s1, s2, cls=TCLink, delay='100ms', bw=1)
```

[examples/README.md](examples/README.md) describes the examples of Mininet and the Containernet examples `internetinabox.py` and `vmnet.py`. The `examples/` directory also has other Containernet examples, for example `containernet_volume_example.py` and `dockerhosts.py`.

### Clean up a stopped lab

If a topology script stops before its end, run this command:

```bash
sudo env PATH="$PATH" mn -c
```

`mn -c` removes these parts:

- The node shells with their processes, `/var/log/mininet` and the X11 tunnels.
- The Open vSwitch bridges with the mark of Containernet, the key `external-ids:containernet`.
- The links `<node>-eth<n>` and the veth pairs `cnxv<n>a` of `addExternal()`.
- The containers with the label `com.containernet`, with their anonymous volumes.

Two of these steps go by the name only. `mn -c` deletes each interface in the root namespace with a name of the form `<text>-eth<n>`, whatever program made it. It kills each shell of the form `bash --norc -is mininet:<name>`, also the shells of a plain Mininet on the same machine.

`mn -c` does not remove the iptables rules of a `NAT` node, the Linux bridges of `LinuxBridge` (`--switch lxbr`) and the cgroups of a `CPULimitedHost`. It also does not put back `net.ipv4.ip_forward` and `net.ipv6.conf.all.forwarding`, which `NAT` and `LinuxRouter` set. `net.stop()` removes these parts and puts the values back.

Versions before 4 did not mark their Open vSwitch bridges, so `mn -c` keeps them. To remove a bridge that such a version left, run `sudo ovs-vsctl del-br <bridge>`.

## What is new in version 4

Version 4 attaches devices of the host to a lab, removes parts that do not work on current systems and changes some defaults. This section shows the main new features. [Breaking changes](#breaking-changes) lists what a script of version 3 must change.

### Host devices and VMs on a lab switch

`net.addExternal( name, switch )` of the class `Containernet` attaches a device that exists before the lab starts. The device can be a plain interface, a Linux bridge, a libvirt network bridge or a Docker network with the driver `bridge`. The switch must be an `OVSSwitch`. The method returns the switch port.

```python
net.addExternal( 'virbr5', s1 )
```

A call after `net.start()` also adds the port to the running switch. The method refuses a plain interface with an IPv4 address, so the management NIC stays safe.

The example `examples/vmnet.py` attaches lab NICs, tap devices and bridges and can serve DHCP and DNS. [doc/vm-integration.md](doc/vm-integration.md) connects VMs to a lab, with Containernet inside a VM or on the hypervisor host.

### Docker Compose networks in a lab

A Compose project runs unchanged. A small override file gives its network a fixed subnet and a bridge name, and `addExternal()` attaches a lab switch to that bridge. The directory `examples/compose_network/` holds a full example. [doc/compose-networks.md](doc/compose-networks.md) has the steps.

### A fake internet in a box

`examples/internetinabox.py` shows most of the new features in one lab. It has 12 FRR routers. 11 of them form five autonomous systems, and the home gateway runs only static routes. The routers connect two libvirt networks and a Compose project, with IPv4 and IPv6. The exit to the internet carries IPv4 only, and NAT64 gives the lab IPv6 to the outside. The example needs libvirt and Docker Compose. [doc/internetinabox.md](doc/internetinabox.md) is the guide.

```bash
sudo env PATH="$PATH" python3 examples/internetinabox.py
```

### Podman as a second engine

The playbook option `-e containernet_engine=podman` installs Podman in place of Docker. The Python code stays on the Docker API, and Podman serves this API on its socket. The Podman support is best effort. Docker stays the default. [doc/podman.md](doc/podman.md) has the details.

### Lab images without network tools

Containernet runs `ip`, `tc` and `ethtool` for a Docker host on the host, in the network namespace of the container. The image of a Docker host needs `bash`, but no `ip` and no `ifconfig`. So a plain image such as `debian:13` works as a lab host.

### LinuxRouter for IPv4 and IPv6

`LinuxRouter` of `mininet.nodelib` is a node that forwards IPv4 and IPv6 between its links. At its stop, it puts the forwarding settings back. `examples/linuxrouter.py` uses it.

### New options of addDocker()

A container publishes no port on the host by default. Before version 4, Docker published each exposed port of a container on all addresses of the host. To get this behavior back, give `publish_all_ports=True` to `addDocker()`. To publish one port, give `ports` and `port_bindings`, for example `ports=[80], port_bindings={80: 8080}`.

`extra_hosts` adds names to `/etc/hosts` of a container, also with `network_mode='none'`. An example is `extra_hosts={'server.lab': '10.0.0.2'}`.

`cgroupns='private'` or `cgroupns='host'` sets the cgroup namespace of a container, for example for systemd as PID 1. Without it, the container gets the default of the engine.

`security_opt` gives a list of security options to the engine, as `docker run --security-opt` does. An example is `security_opt=['apparmor=unconfined']` for systemd as PID 1 on a host with AppArmor. Without it, the container gets the default of the engine.

`stop_signal` sets the signal that stops the main process of a container, for example `stop_signal='SIGRTMIN+3'` for systemd as PID 1. `stop_timeout` gives the main process that many seconds after the signal, then the engine kills it. Without `stop_timeout`, the stop of the lab kills each container at once, so it gets no time for a clean shutdown.

`cgroup_parent` sets the cgroup parent of a container. Without it, the container uses the cgroup parent of Docker.

A container also gets `eth0` on a Docker network by default. `Containernet( dockerNetMode='none' )` gives `network_mode='none'` to each `addDocker()` without `network_mode`. Then the lab links are the only network of these containers. The `network_mode` of a host wins.

### Detached commands

`d1.cmdDetached( '<command>' )` runs a command in the container without the control shell of the host, and it returns at once. Use it to start a service. The service keeps running when the script exits without `net.stop()`. The output of the command goes nowhere, so send it to a file.

`cleanup()` of a node closes its control shell and its pty. The container or the switch keeps running. A later `cmd()` of a Docker host starts a new control shell.

This script starts a service and exits. The lab keeps running until `mn -c` removes it:

```python
from mininet.net import Containernet
from mininet.node import OVSBridge

net = Containernet(controller=None, switch=OVSBridge)
d1 = net.addDocker('d1', ip='10.0.0.251', dimage="containernet_example:debian13")
s1 = net.addSwitch('s1')
net.addLink(d1, s1)
net.start()
d1.cmdDetached('dnsmasq --keep-in-foreground --port=5353 > /var/log/dnsmasq.log 2>&1')
for node in net.hosts + net.switches:
    node.cleanup()
# The script ends without net.stop()
```

### A cleanup that keeps other bridges and containers

`mn -c` removes only the Open vSwitch bridges and the containers with the mark of Containernet. Other Open vSwitch bridges, the bridges of a hypervisor and the containers of other programs stay. Interfaces and node shells still go by their names, see [Clean up a stopped lab](#clean-up-a-stopped-lab). The `NAT` node adds and removes only its own firewall rules, so the rules of Docker and libvirt stay. [Changed behavior](#changed-behavior) lists the details.

### Interface names

`addLink()` names the interfaces of a link `<node>-eth<n>`, for example `h1-eth0`. `<n>` is the port number. Linux takes at most 15 characters for an interface name. If `<node>-eth<n>` is longer, the name is `<the first 4 characters of the node><tag>-eth<n>`. For example, the node `mail-server` gets `mailab9f-eth0`. The tag has 4 hex digits from the CRC-32 of the node name. Each node of the program gets its own tag, and the tag is the same on each run. From port 1000 on, the name keeps only 3 characters of the node. A name that fits stays as it is.

In a script, `link.intf1.name` and `link.intf2.name` give the interface names of a link. `host.intf().name` gives the first interface of a host.

A switch name has at most 15 characters, because the switch has a device with that name. `addSwitch()` raises an exception for a longer name.

### Datapath ids

A switch without `dpid` gets its datapath id from the first number in its name, for example 1 for `s1` and `0x17` for `s23`. A name without a number gives the first 16 hex digits of the SHA-256 of the name. If another switch of the network has that id already, the new switch also gets the id from the hash. If the hash id is taken too, the hash of `<name>/1`, `<name>/2` and so on gives the id. So `sw-lan10` gets `0xa`, and a later `sw-dmz10` gets an id from its hash. The id is the same on each run of the same topology. `switch.dpid` gives the id in a script. `addSwitch()` raises an exception for an explicit `dpid` that another switch of the network has.

### Current system tools

- Containernet runs on Python 3 only.
- `CPULimitedHost` and `mnexec -g` use cgroup v2, the default of each supported system.
- Containernet sets links and addresses with `ip` of `iproute2`, not with `ifconfig`. The install has no `net-tools` and no `bridge-utils`. `intf.ifconfig( 'up' )` and `intf.ifconfig( 'down' )` still work and use `ip`.
- `Controller` runs `ovs-testcontroller` of Open vSwitch.
- One install path: the playbook `ansible/install.yml`, then `pip install` in a venv.

### Tests in throwaway machines

`make testall` runs the whole suite in one machine: the unit tests, the example tests and the checks. A check is a shell script that tests one user action, for example a documented command. [Tests](#tests) has the commands.

## Guides

- [doc/vm-integration.md](doc/vm-integration.md): connect VMs and host devices to a lab with `addExternal()`.
- [doc/compose-networks.md](doc/compose-networks.md): connect the network of a Docker Compose project to a lab.
- [doc/internetinabox.md](doc/internetinabox.md): the fake internet example with FRR routers, IPv4 and IPv6.
- [doc/podman.md](doc/podman.md): use Podman in place of Docker.
- [doc/design.md](doc/design.md): the main design decisions and their reasons.
- [examples/README.md](examples/README.md): the examples of Mininet and the Containernet examples `internetinabox.py` and `vmnet.py`.
- [checks/README.md](checks/README.md): how the checks run and how to add one.
- The [Mininet website](http://mininet.org/) has the documentation of Mininet. `pydoc mininet.net` shows the API.

## Breaking changes

Some scripts and commands of version 3 need changes for version 4. The common removed choices and options of `mn` stop it with an error that names the replacement. The import of `UserSwitch`, `IVSSwitch`, `NOX`, `Ryu` or `TCULink` does the same.

### Removed parts and their replacements

| Removed part | Replacement |
|---|---|
| `util/install.sh`, `util/colorfilters`, `INSTALL` | The playbook and the section [Installation](#installation) |
| `Vagrantfile`, `StandaloneVagrantfile`, `ansible/install_vagrant.yml`, `util/motd` | The playbook in a VM |
| `util/vm/`, `util/kbuild/`, `util/sch_htb-ofbuf/`, `util/build-ovs-packages.sh`, `util/unpep8` | None. They did not work on current systems. |
| `clear_crash.sh` | `mn -c` |
| `make doc`, `doc/doxygen.cfg`, `util/doxify.py` | `pydoc mininet.net` |
| `make man` | `make mn.1 mnexec.1`, or `make install-manpages` to build and install the man pages |
| `make install`, `make develop` and `util/sysctl_addon` | The playbook, then `pip install .` in a venv, see [Installation](#installation) |
| `.pylint`, `util/versioncheck.py`, the `pylint` step of `make codecheck` | `pyflakes3` and `pycodestyle` in `make codecheck`, `pyflakes3` in `make errcheck` |
| The OpenFlow reference code and its build in the playbook, `util/openflow-patches/`, `UserSwitch`, `TCULink`, `MininetWithControlNet`, the parameter `inNamespace` of `Mininet`, the choices `--switch user`, `--controller ref`, `--link tcu` and the option `--innamespace` of `mn`, `examples/controlnet.py` and `examples/scratchnetuser.py` | `OVSSwitch` and the test controller of Open vSwitch. `Controller` runs `ovs-testcontroller`. |
| `IVSSwitch`, `NOX`, `Ryu`, `util/nox-patches/` and the choices `--switch ivs`, `--controller nox`, `--controller ryu` of `mn` | `RemoteController` or `Controller( command=... )` for another controller |
| `--host rt`, `sched='rt'` of `CPULimitedHost`, the cgroup v1 code, `mnexec -r` | `--host cfs` and `sched='cfs'` |
| The terminal `gterm` in the CLI | `xterm` |
| `addExtSAP()` | A node in the root namespace with a link and an address: `Node( 'root', inNamespace=False )` |
| `addSAPNAT()`, `removeSAPNAT()` | `net.addNAT()`. `net.stop()` removes its rules. |
| `removeExtSAP()` | `switch.detach( intf )` |
| The parameter `flush` of `NAT` | None. The `NAT` node adds and removes only its own rules. |
| `addCleanupCallback()` and `killprocs()` of `mininet.clean` | None. `mn -c` kills the node shells with their processes. |
| `NullCodec` and the `Pexpect` wrapper of `mininet.util` | `bytes.decode()`, `str.encode()` and `import pexpect` |
| `run()` and `oldQuietRun()` of `mininet.util` | `errRun()` and `quietRun()` |
| `OVS_KMOD`, `OF_KMOD`, `TUN`, `lsmod()`, `rmmod()`, `modprobe()` and `moduleDeps()` of `mininet.moduledeps` | None. Containernet loads no kernel module, and each supported system ships Open vSwitch 2.17 or later. `pathCheck()` of `mininet.moduledeps` stays. |
| `OVSSwitch.attachInternalIntf()` | None. Each call of it failed. |
| `examples/tree1024.py` and its test | `examples/treeping64.py` |
| `examples/test/runner.py` and its option `-quick` | `pytest examples/test/` and the mark `slow` |
| The example images on CentOS 7, CentOS Stream 8 and Ubuntu 14.04 to 20.04, `Dockerfile.iperf` | `Dockerfile.debian13`, `Dockerfile.ubuntu2404` and `Dockerfile.alpine3` in `examples/example-containers/` |
| The image `ubuntu:trusty` in the examples and the tests | `containernet_example:debian13`, which the playbook builds |
| `examples/ray_distributed_learning/`, `examples/proxied_webserver/` and `examples/docker_cpuset.py` | None. `examples/basic_webserver/` shows a server and a client. |
| The packages `net-tools`, `bridge-utils` and `telnet` of the install | `ip`, `bridge` and `ss` of `iproute2`, and `/dev/tcp` of `bash` |
| `pytest` and `pexpect` as run-time needs of the package | The extra `test`: `pip install ".[test]"` |
| Faultynet: `mininet/fault_injectors.py`, `mininet/faultlogger.py`, `mininet/fault_controllers/`, `examples/faultinjector_examples/` and the parameters `faultFilepath` and `faultControllerStarter` of `Mininet` | None. |
| `Python3`, `BaseString`, `Encoding`, `decode()`, `encode()` and `checkRun()` of `mininet.util` | `True`, `str`, `'utf-8'`, `bytes.decode()`, `str.encode()` and `subprocess.check_call()` |
| `OVSSwitch.isOldOVS()` | None. Each supported system ships Open vSwitch 2.17 or later. |
| `CPULimitedHost.checkRtGroupSched()` | None. `sched='rt'` raises an error. |
| `examples/miniedit.py` and `examples/consoles.py` | None. `mn -x` opens an xterm for each node. |
| The cluster edition: `mn --cluster`, `mn --placement`, `examples/cluster.py`, `clustercli.py`, `clusterdemo.py`, `clusterperf.py`, `clusterSanity.py` and `util/clustersetup.sh` | None. Containernet runs a lab on one server. |

Two old names of Mininet still work. `mn --switch ovsk` means `--switch ovs`. `intf.ifconfig( 'up' )` and `intf.ifconfig( 'down' )` use `ip`.

### Changed behavior

- `mn --version` prints the version of Containernet, `4.0.0b1`. Version 3 printed the Mininet version `2.3.1b1`.
- `mn -c` removes only the Open vSwitch bridges with the key `external-ids:containernet`. Version 3 removed each Open vSwitch bridge. [Clean up a stopped lab](#clean-up-a-stopped-lab) lists what `mn -c` removes and what it keeps.
- `mn -c` keeps the `.log` and `.out` files in `/tmp` and the `ping` and `controller` processes of other programs. Version 3 deleted these files and killed these processes.
- `Controller` and the default controller of `mn` run `ovs-testcontroller` of Open vSwitch. Version 3 ran `controller` of the OpenFlow reference code.
- The controllers write their logs to `/var/log/mininet`, for example `c0.log`. Version 3 wrote them to `/tmp`.
- `mn` ends with exit code 1 after an error in the lab. Version 3 ended with exit code 0.
- A Docker host publishes no port on the host by default. Give `publish_all_ports=True` for the old behavior. The section [New options of addDocker()](#new-options-of-adddocker) has an example.
- A Docker host uses the cgroup parent of Docker. Version 3 used the fixed parent `mininetcgroup.slice`. The parameter `cgroup_parent` of `addDocker()` sets another parent.
- A failed pull of an image raises `docker.errors.APIError`. Version 3 ignored the error.
- `retry()` of `mininet.util` raises an exception when the last try fails. Version 3 ended the program with `exit( 1 )`.
- `pip install .` installs only `docker` as a run-time need.
- `examples/containernet_topology_example.py` builds a tree of 4 Docker hosts. Version 3 built a tree of 10,000 Docker hosts.
- A node with a long name gets a short default interface name, see [Interface names](#interface-names). Version 3 failed with an error of `ip link`.
- `addSwitch()` refuses a switch name of more than 15 characters. Version 3 made a switch without its device.
- Two switches of a network never get the same datapath id, see [Datapath ids](#datapath-ids). Version 3 gave `sw-lan10` and `sw-dmz10` the same id and raised an exception for a name without a number.

### Known limits

- The guides [doc/vm-integration.md](doc/vm-integration.md) and [doc/compose-networks.md](doc/compose-networks.md) are drafts. A command block with the mark "not tested" did not run in a test. This includes the blocks for VMware Workstation and VirtualBox.
- `addExternal()` attaches devices only to an `OVSSwitch`. Containernet does not start or configure VMs.
- The examples `vmnet.py` and `compose_network/lab.py` use IPv4 only. [doc/internetinabox.md](doc/internetinabox.md) describes a lab with IPv4 and IPv6. [doc/compose-networks.md](doc/compose-networks.md) lists the limits of a Compose network in a lab.
- `examples/internetinabox.py` needs libvirt, which the install does not give.
- A `CPULimitedHost` needs cgroup v2. On a system that boots with cgroup v1, `CPULimitedHost` raises an error.
- The nested Docker deployment does not support the resource limits of containers.
- Podman needs Podman 5.1 or later and no Docker on the same machine. [doc/podman.md](doc/podman.md) lists the supported systems and the differences from Docker.

## Tests

The tests need root rights, and they change the network, the firewall and the Docker state of the machine. So run them only in a throwaway VM with a finished install. Install Containernet with the extra `test`, for example `pip install -e ".[test]"`.

`make test` runs `pytest` on `mininet/test/` and on the example tests without the mark `slow`:

```bash
sudo env PATH="$PATH" make test
```

`make slowtest` runs all example tests:

```bash
sudo env PATH="$PATH" make slowtest
```

`make testall` runs the whole suite: the unit tests and the example tests as root, then the checks as the user. Run it as a normal user with `sudo` rights, in the venv:

```bash
make testall
```

`make testall` runs only in a VM, on a GitHub-hosted runner of GitHub Actions, or with `THROWAWAY=yes`. On any other machine, it refuses to run. On a throwaway machine that is not a VM, run `make testall THROWAWAY=yes`.

`SUITE` selects the parts, and `PYTEST_ARGS` gives arguments to `pytest`. This command runs one check:

```bash
make testall SUITE=checks PYTEST_ARGS='-k 16-nat-rules'
```

[checks/README.md](checks/README.md) describes the checks.

## Contributing

Your contributions are very welcome. Report a problem on the [issue page](https://github.com/MeatBunny/containernet/issues) of this fork, not to the upstream project. Send a change as a pull request to [this fork](https://github.com/MeatBunny/containernet).

Test your change with the whole suite in a throwaway VM with `make testall`, see [Tests](#tests).

## Credits and license

Containernet 4 builds on the work of the authors of Mininet and Containernet (see `CONTRIBUTORS` and `LICENSE`). Research that uses it can cite the Containernet paper [MeDICINE](http://ieeexplore.ieee.org/document/7919490/) (IEEE NFV-SDN 2016, doi: 10.1109/NFV-SDN.2016.7919490).

The license is in the file `LICENSE`.
