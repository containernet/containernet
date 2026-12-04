# Containernet 4.x beta

<img align="left" width="200" height="200" style="margin: 30px 30px 0 0" src="/assets/logo.png" />

Containernet is a fork of the [Mininet](http://mininet.org) network emulator. Mininet builds a virtual network of hosts, switches and links on one Linux machine. Containernet uses [Docker](https://www.docker.com) containers as the hosts of this network. With it, you can build emulators and testbeds for networks and cloud systems.

This file describes the 4.x beta line of an unofficial fork of Containernet. Version 4 keeps the core Python API of Mininet and Containernet 3: `Containernet`, `addDocker()`, `addSwitch()`, `addLink()` and the command line interface (CLI). Version 4 adds new features: a lab can include network devices of the machine, VMs and Docker Compose networks. Version 4 also removes parts that do not work on current systems. [Breaking changes](#breaking-changes) lists what changed or went away.

## Terms in this file

- **Lab**: the virtual network that Containernet starts, with its hosts, switches and links. A Mininet text calls it a "network" or a "topology".
- **Node**: one element of a lab, for example a host, a switch, a router or a controller.
- **Docker host**: a node of the lab that is a Docker container. Each `addDocker()` call adds one.
- **The machine**: the computer or VM on which Containernet runs. Its operating system is the "host system".
- **Switch**: a virtual network switch of the lab. By default, it is an Open vSwitch bridge (`OVSSwitch`).
- **Controller**: a program that tells the switches how to forward packets (OpenFlow).
- **Clone**: your local copy of this git repository.
- **Playbook**: the Ansible file `ansible/install.yml`. It installs everything that Containernet needs.
- **venv**: a Python virtual environment, a directory with its own Python packages.
- **Engine**: the container program, Docker or Podman.

## State of this branch

This branch is the 4.x beta line. Beta means three things:

- The API and the behavior can change from one beta to the next.
- Each beta passes the complete test suite on the supported systems.
- The project promises no final release and no release date.

The current beta is `4.0.0b1`. The command `mn --version` prints it.

## Supported systems

- Ubuntu 24.04 and 26.04
- Debian 13
- Kali Linux (rolling release)

The complete test suite passes on each of these systems before a change goes into this branch. Other Debian-based distributions can work, but nobody tests them. Ubuntu 22.04 is not supported.

## Requirements

- A machine with one of the supported systems. A VM is fine.
- A user with `sudo` rights. Containernet needs root rights to create the network.
- Internet access, to download the packages and the container images.
- Python 3. The tests pass with Python 3.12 on Ubuntu 24.04, 3.13 on Debian 13 and 3.14 on Ubuntu 26.04 and Kali.
- cgroup v2, if you use hosts with CPU limits (`CPULimitedHost`). cgroup v2 is the Linux kernel interface for resource limits. Each supported system uses it by default.

The playbook installs everything else: Docker, Open vSwitch, the network tools, `mnexec` and the example image. `mnexec` is a small helper program of Mininet that runs commands in the network namespace of a node.

## Installation

There are two ways to install Containernet. Both use the same Ansible playbook:

- [Option 1: Direct installation](#option-1-direct-installation) on a physical machine or in a VM.
- [Option 2: Nested Docker deployment](#option-2-nested-docker-deployment) in a Docker container.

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

The playbook installs the system packages, Docker and Open vSwitch. It builds and installs `mnexec` and builds the example image `containernet_example:debian13`. If NetworkManager is installed, the playbook also configures it to leave the network devices of a lab alone, so that NetworkManager does not change or remove them ([doc/vm-integration.md](doc/vm-integration.md)).

The clone can have any name and can be in any directory. Give the playbook the path to the `ansible/install.yml` file of your clone. You can run the playbook again at any time, for example after a `git pull`. To install Podman instead of Docker, follow [doc/podman.md](doc/podman.md).

Finally, install Containernet in a Python virtual environment (venv). The supported systems do not let `pip` install packages into the Python of the system, not even as root. If you try, `pip` stops with the error `externally-managed-environment` (see PEP 668). Create the venv in the clone and activate it:

```bash
cd containernet
python3 -m venv venv
source venv/bin/activate
```

Then run one of the four `pip install` commands below:

- Edit mode (`-e`): Python uses the files of the clone directly. A change to the code takes effect at once, without a new install. Use it if you want to change Containernet.
- Normal mode: `pip` copies the code into the venv. A change to the clone takes effect only after a new `pip install`.
- The extra `test` also installs the packages that the tests need (`pytest` and `pexpect`). Use it if you want to run the tests.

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

To install the man pages of `mn` and `mnexec`, run this command in the clone. `make` makes the man page of `mn` with the Python of the venv, so the command gives that Python with `PYTHON`:

```bash
sudo make install-manpages PYTHON=venv/bin/python3
```

Each new shell needs the venv again. Activate it with `source venv/bin/activate` in the clone. After the install, go to [Get started](#get-started).

### Option 2: Nested Docker deployment

Containernet can run inside a privileged Docker container. This setup is a nested Docker deployment: Containernet in a container starts the containers of the lab. This branch does not publish a ready-made image, so you build the image from your clone.

**Attention:** The nested Docker deployment does not support resource limits for containers, for example CPU share limits. If you need these limits, use a direct installation.

The machine needs Docker. Run this command in the directory of the clone to build the image:

```bash
sudo docker build -t containernet/containernet .
```

The image build runs the same playbook. It installs Containernet with the extra `test` into the venv `/opt/venv` of the image.

The examples use the example image `containernet_example:debian13`. The Containernet container uses the Docker of the machine to start the lab containers, so this image must exist on the machine. Build it there:

```bash
sudo docker build -t containernet_example:debian13 -f examples/example-containers/Dockerfile.debian13 examples/example-containers
```

Start the default example of Containernet:

```bash
sudo docker run --name containernet -it --rm --privileged --pid='host' --net='host' -v /var/run/docker.sock:/var/run/docker.sock containernet/containernet
```

Or start the container with a shell:

```bash
sudo docker run --name containernet -it --rm --privileged --pid='host' --net='host' -v /var/run/docker.sock:/var/run/docker.sock containernet/containernet /bin/bash
```

If the container takes a very long time to create controllers, add `--ulimit nofile=524288:524288` to the `docker run` command. This option lowers the limit of open files in the container. The cause of the delay is in `mnexec.c`: it closes each file descriptor that can be open, and in a container the limit of open files can be very high. The `nofile` value in the container does not have to match the value of your shell on the machine.

## Get started

Containernet works like Mininet. You describe a lab in a Python script, called a topology script. The `mn` command starts the standard topologies of Mininet without a script. This section assumes a direct installation.

### Run a basic example

Containernet needs root rights, so you start it with `sudo`. But `sudo` does not keep your `PATH`. So a command that runs as root does not find the programs of your venv, even when the venv is active. Give the path of the program in the venv instead: `venv/bin/python3` for a topology script and `venv/bin/mn` for the `mn` command. The Python of the venv finds Containernet by itself.

Go to the `containernet` directory of your clone. Then start the example topology:

```bash
sudo venv/bin/python3 examples/containernet_example.py
```

The example starts two Docker containers `d1` and `d2` on two switches, pings between them and opens the CLI.

The commands in this README use the path `venv/bin/...` from the `containernet` directory. In another directory, give the path to the venv from there, or the full path, for example `~/containernet/venv/bin/python3`.

`sudo` also drops most other variables of your environment. If the command needs one of them, give it with `env`. For example, for `DOCKER_HOST`:

```bash
sudo env DOCKER_HOST="$DOCKER_HOST" venv/bin/python3 examples/containernet_example.py
```

Do not use `sudo -E` to keep your variables. The `sudo` of Ubuntu 26.04 and later (sudo-rs) ignores `-E`.

### The CLI and the mn command

After the network starts, the Mininet CLI shows the prompt `containernet>`. If a command starts with the name of a node, it runs in that node. For example:

- `containernet> d1 ip address` shows the addresses of container `d1`.
- `containernet> d1 ping -c4 d2` pings from `d1` to `d2`.
- `containernet> pingall` pings between all hosts.
- `containernet> help` lists the commands of the CLI.

`containernet> exit` ends the CLI. The script then stops the network.

From another shell, the helper script `util/m` of the clone runs a command in a node of a running lab. For example, `util/m d1 hostname` runs `hostname` in the container `d1`.

The `mn` command starts a standard topology without a script, for example:

```bash
sudo venv/bin/mn --test pingall
```

`sudo venv/bin/mn -h` lists the options of `mn`.

### Run a client-server example

This example emulates a web server and a client that sends requests to it. It needs a Docker image for the server and one for the client.
First, change into the `examples/basic_webserver` directory. It holds the Python web server `app.py`, the two Dockerfiles and the topology script `demo.py`.

The `docker` commands use `sudo`, because the installation does not add your user to the `docker` group. If you added your user to the `docker` group (see [Linux post-installation steps for Docker Engine](https://docs.docker.com/engine/install/linux-postinstall/)), you can omit `sudo` in the `docker` commands.

To build the server image, run:

```bash
sudo docker build -f Dockerfile.server -t test_server:latest .
```

The client sends a request with `curl`. To build the client image, run:

```bash
sudo docker build -f Dockerfile.client -t test_client:latest .
```

Then start the topology script `demo.py`. The venv is two directories up, in the `containernet` directory:

```bash
sudo ../../venv/bin/python3 demo.py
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

You can also add hosts with resource limits or with mounted volumes:

```python
from mininet.node import Docker
# ...

d1 = net.addDocker('d1', ip='10.0.0.251', dimage="containernet_example:debian13")
d2 = net.addDocker('d2', ip='10.0.0.252', dimage="containernet_example:debian13", cpu_period=50000, cpu_quota=25000)
d3 = net.addHost('d3', ip='11.0.0.253', cls=Docker, dimage="containernet_example:debian13", cpu_shares=20)
d4 = net.addDocker('d4', dimage="containernet_example:debian13", volumes=["/:/mnt/vol1:rw"])

# ...
```

In this script:

- `d1` has no limits.
- `d2` can use 25,000 microseconds of CPU time in each period of 50,000 microseconds, so at most half of one CPU.
- `d3` shows the second way to add a Docker host: `addHost()` with `cls=Docker`. `cpu_shares=20` gives it a low CPU weight. The default weight of Docker is 1024, so `d3` gets less CPU time than the other containers when the CPU is busy.
- `d4` sees the root directory `/` of the machine at `/mnt/vol1`, with read and write access. The format is the same as for `docker run -v`.

A link with `cls=TCLink` can limit the bandwidth and add delay, packet loss and jitter. This link has a delay of 100 ms and a bandwidth of 1 Mbit/s:

```python
from mininet.link import TCLink
# ...
net.addLink(s1, s2, cls=TCLink, delay='100ms', bw=1)
```

[examples/README.md](examples/README.md) describes the examples of Mininet and the Containernet examples `internetinabox.py` and `vmnet.py`. The `examples/` directory also has other Containernet examples, for example `containernet_volume_example.py` and `dockerhosts.py`.

### Clean up a stopped lab

If a topology script stops before its end, for example after an error, parts of the lab can stay on the machine. To remove them, run this command in the `containernet` directory:

```bash
sudo venv/bin/mn -c
```

`mn -c` removes these parts:

- The shells of the nodes with their processes, the directory `/var/log/mininet` and the X11 tunnels (the tunnels that let a node open a graphical window, for example an `xterm`).
- The Open vSwitch bridges that Containernet created. Containernet marks each of its bridges with the key `external-ids:containernet`.
- The network interfaces of the links, named `<node>-eth<n>`, and the interface pairs `cnxv<n>a` that `addExternal()` creates.
- The containers with the label `com.containernet`, together with their anonymous volumes.

Two of these steps find their targets by name only, so they can also remove things that Containernet did not create:

- `mn -c` deletes each interface of the machine (in the root network namespace) whose name has the form `<text>-eth<n>`, no matter which program created it.
- `mn -c` kills each shell of the form `bash --norc -is mininet:<name>`. This includes the shells of a plain Mininet on the same machine.

`mn -c` does not remove the iptables firewall rules of a `NAT` node, the Linux bridges of a `LinuxBridge` switch (`--switch lxbr`) or the cgroups of a `CPULimitedHost`. It also does not restore the settings `net.ipv4.ip_forward` and `net.ipv6.conf.all.forwarding`, which `NAT` and `LinuxRouter` change. Only a normal stop with `net.stop()` removes these parts and restores these settings.

Versions before 4 did not mark their Open vSwitch bridges, so `mn -c` keeps them. To remove a bridge that such a version left, run `sudo ovs-vsctl del-br <bridge>`.

## What is new in version 4

Version 4 can attach network devices of the machine to a lab. It also removes parts that do not work on current systems and changes some defaults. This section shows the main new features. [Breaking changes](#breaking-changes) lists what a script for version 3 must change.

### Devices of the machine and VMs on a lab switch

`net.addExternal( name, switch )` of the class `Containernet` connects a lab switch to a network device that already exists on the machine before the lab starts. The device can be a plain network interface, a Linux bridge, the bridge of a libvirt network or a Docker network with the driver `bridge`. The switch must be an `OVSSwitch`. The method returns the new port of the switch.

```python
net.addExternal( 'virbr5', s1 )
```

If you call it after `net.start()`, it also adds the port to the running switch. The method refuses a plain interface that has an IPv4 address. This protects the network connection of the machine: you cannot attach it to a lab by mistake.

The example `examples/vmnet.py` attaches lab network cards, tap devices and bridges, and it can serve DHCP and DNS to them. [doc/vm-integration.md](doc/vm-integration.md) shows how to connect VMs to a lab, with Containernet inside a VM or on the machine that runs the VMs.

### Docker Compose networks in a lab

A Docker Compose project can join a lab without changes to its own files. A small override file gives the network of the project a fixed subnet and a fixed bridge name. Then `addExternal()` attaches a lab switch to that bridge. The directory `examples/compose_network/` holds a full example. [doc/compose-networks.md](doc/compose-networks.md) has the steps.

### A fake internet in a box

`examples/internetinabox.py` shows most of the new features in one lab. It emulates a small internet with 12 routers that run FRR (a routing program). 11 of these routers form five autonomous systems, the networks of separate providers that exchange routes with BGP. The twelfth router is a home router with only static routes. The routers connect two libvirt networks and a Compose project, with IPv4 and IPv6. The exit to the real internet carries IPv4 only. NAT64 translates the IPv6 packets of the lab into IPv4 packets, so the lab can reach the outside over IPv6 too. The example needs libvirt and Docker Compose. [doc/internetinabox.md](doc/internetinabox.md) is the guide.

```bash
sudo venv/bin/python3 examples/internetinabox.py
```

### Podman as a second engine

The playbook option `-e containernet_engine=podman` installs Podman instead of Docker. The Python code still talks to the Docker API, and Podman offers the same API on its socket. Podman support is best effort. Docker stays the default. [doc/podman.md](doc/podman.md) has the details.

### Lab images without network tools

Containernet runs `ip`, `tc` and `ethtool` for a Docker host from the machine, inside the network namespace of the container. So the image of a Docker host needs `bash`, but not `ip` or `ifconfig`. A plain image such as `debian:13` works as a lab host.

### LinuxRouter for IPv4 and IPv6

`LinuxRouter` of `mininet.nodelib` is a node that forwards IPv4 and IPv6 packets between its links. When it stops, it restores the forwarding settings of the machine. `examples/linuxrouter.py` uses it.

### New options of addDocker()

A container publishes no port on the machine by default. Before version 4, Docker published each exposed port of a container on all addresses of the machine. To get this behavior back, give `publish_all_ports=True` to `addDocker()`. To publish one port, give `ports` and `port_bindings`. For example, `ports=[80], port_bindings={80: 8080}` makes port 80 of the container available on port 8080 of the machine.

`extra_hosts` adds names to the file `/etc/hosts` of a container. It also works with `network_mode='none'`. An example is `extra_hosts={'server.lab': '10.0.0.2'}`.

Some options help to run a container with systemd as its main process (PID 1):

- `cgroupns='private'` or `cgroupns='host'` sets the cgroup namespace of a container. Without it, the container gets the default of the engine.
- `security_opt` gives a list of security options to the engine, as `docker run --security-opt` does. An example is `security_opt=['apparmor=unconfined']` on a machine with AppArmor. Without it, the container gets the default of the engine.
- `stop_signal` sets the signal that stops the main process of a container, for example `stop_signal='SIGRTMIN+3'` for systemd. `stop_timeout` gives the main process that many seconds after the signal. After that time, the engine kills it. Without `stop_timeout`, the stop of the lab kills each container at once, with no time for a clean shutdown.

`cgroup_parent` sets the parent cgroup of a container. Without it, the container uses the parent cgroup that Docker uses by default.

By default, each container also gets an interface `eth0` on a Docker network, in addition to its lab links. `Containernet( dockerNetMode='none' )` gives `network_mode='none'` to each `addDocker()` call that sets no `network_mode` itself. Then the lab links are the only network of these containers. A `network_mode` that a host sets itself takes priority.

### Detached commands

Containernet keeps a control shell in each node. The `cmd()` method of a node sends commands to this shell and waits for their output.

`d1.cmdDetached( '<command>' )` runs a command in the container through the engine, without the control shell, and returns at once. Use it to start a service. The service keeps running when the script exits without `net.stop()`. The output of the command is not kept, so redirect it to a file.

`d1.pexec( '<command>', timeout=... )` and `d1.popen( '<command>' )` run `docker exec` without allocating a pty by default (`tty=False`), keeping `stdout` and `stderr` separate and avoiding `SIGHUP` on backgrounded commands when the call returns. Pass `tty=True` when a command requires a pty. On a Docker host, `timeout=` kills the `docker exec` client process.

`cleanup()` of a node closes its control shell and its terminal (pty). The container or the switch keeps running. A later `cmd()` of a Docker host starts a new control shell.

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

`mn -c` removes only the Open vSwitch bridges and the containers that carry the mark of Containernet. Other Open vSwitch bridges, the bridges of a hypervisor such as libvirt, and the containers of other programs stay. Interfaces and node shells are still found by their names, see [Clean up a stopped lab](#clean-up-a-stopped-lab). The `NAT` node adds and removes only its own firewall rules, so the rules of Docker and libvirt stay. [Changed behavior](#changed-behavior) lists the details.

### Interface names

`addLink()` names the interfaces of a link `<node>-eth<n>`, for example `h1-eth0`. `<n>` is the port number. Linux allows at most 15 characters in an interface name. If `<node>-eth<n>` is longer, Containernet shortens the node part to the first 4 characters of the node name plus a tag of 4 hex digits: `<first 4 characters><tag>-eth<n>`. For example, the node `mail-server` gets `mailab9f-eth0`. Containernet computes the tag from the CRC-32 checksum of the node name. Each node in the program gets a different tag, and a node gets the same tag on each run. From port 1000 on, the name keeps only 3 characters of the node name. A name that fits stays as it is.

In a script, `link.intf1.name` and `link.intf2.name` give the interface names of a link. `host.intf().name` gives the name of the first interface of a host.

A switch name can have at most 15 characters, because Linux creates a network device with the name of the switch. `addSwitch()` raises an exception for a longer name.

### Datapath ids

Each OpenFlow switch has a datapath id (dpid), a number that identifies it to the controller. If you give a switch no `dpid`, Containernet takes the id from the first number in the switch name. For example, `s1` gets 1 and `s23` gets `0x17` (23 in hex). If the name has no number, the id is the first 16 hex digits of the SHA-256 hash of the name. If another switch of the network already has the id, the new switch also gets the id from the hash. If the hash id is taken too, Containernet tries the hash of `<name>/1`, `<name>/2` and so on. For example, `sw-lan10` gets `0xa`, and a later `sw-dmz10` gets an id from its hash. The id is the same on each run of the same topology. `switch.dpid` gives the id in a script. `addSwitch()` raises an exception if you give a `dpid` that another switch of the network already has.

### Current system tools

- Containernet runs on Python 3 only.
- `CPULimitedHost` and `mnexec -g` use cgroup v2, the default of each supported system.
- Containernet sets links and addresses with the `ip` command of `iproute2`, not with `ifconfig`. The install has no `net-tools` and no `bridge-utils`. `intf.ifconfig( 'up' )` and `intf.ifconfig( 'down' )` still work, and they use `ip`.
- `Controller` runs `ovs-testcontroller`, the test controller of Open vSwitch.
- There is one install path: the playbook `ansible/install.yml`, then `pip install` in a venv.

### Tests in throwaway machines

`make testall` runs the whole test suite on one machine: the unit tests, the example tests and the checks. A check is a shell script that tests one user action, for example a command of this file. The tests change the machine, so run them only on a throwaway machine, for example a new VM that you delete after the tests. [Tests](#tests) has the commands.

## Guides

- [doc/vm-integration.md](doc/vm-integration.md): connect VMs and network devices of the machine to a lab with `addExternal()`.
- [doc/compose-networks.md](doc/compose-networks.md): connect the network of a Docker Compose project to a lab.
- [doc/internetinabox.md](doc/internetinabox.md): the fake internet example with FRR routers, IPv4 and IPv6.
- [doc/podman.md](doc/podman.md): use Podman instead of Docker.
- [doc/design.md](doc/design.md): the main design decisions and their reasons.
- [examples/README.md](examples/README.md): the examples of Mininet and the Containernet examples `internetinabox.py` and `vmnet.py`.
- [checks/README.md](checks/README.md): how the checks run and how to add one.
- The [Mininet website](http://mininet.org/) has the documentation of Mininet. `pydoc mininet.net` shows the API.

## Breaking changes

Some scripts and commands for version 3 need changes for version 4. If you use a common removed choice or option of `mn`, `mn` stops with an error that names the replacement. An import of `UserSwitch`, `IVSSwitch`, `NOX`, `Ryu` or `TCULink` also fails with an error that names the replacement.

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
| `pytest` and `pexpect` as run-time dependencies of the package | The extra `test`: `pip install ".[test]"` |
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
- A Docker host publishes no port on the machine by default. Give `publish_all_ports=True` for the old behavior. The section [New options of addDocker()](#new-options-of-adddocker) has an example.
- A Docker host uses the parent cgroup of Docker. Version 3 used the fixed parent `mininetcgroup.slice`. The parameter `cgroup_parent` of `addDocker()` sets another parent.
- A failed pull of an image raises `docker.errors.APIError`. Version 3 ignored the error.
- `retry()` of `mininet.util` raises an exception when the last try fails. Version 3 ended the program with `exit( 1 )`.
- `pip install .` installs only `docker` as a run-time dependency.
- `examples/containernet_topology_example.py` builds a tree of 4 Docker hosts. Version 3 built a tree of 10,000 Docker hosts.
- A node with a long name gets a short default interface name, see [Interface names](#interface-names). Version 3 failed with an error of `ip link`.
- `addSwitch()` refuses a switch name of more than 15 characters. Version 3 created a switch without its network device.
- Two switches of a network never get the same datapath id, see [Datapath ids](#datapath-ids). Version 3 gave `sw-lan10` and `sw-dmz10` the same id and raised an exception for a name without a number.
- `Docker.popen()` and `Docker.pexec()` run `docker exec` without a pty by default (`tty=False`), keeping `stdout` and `stderr` separate and avoiding `SIGHUP` on backgrounded commands. Pass `tty=True` for the old behavior.

### Known limits

- The guides [doc/vm-integration.md](doc/vm-integration.md) and [doc/compose-networks.md](doc/compose-networks.md) are drafts. A command block with the mark "not tested" did not run in a test. This includes the blocks for VMware Workstation and VirtualBox.
- `addExternal()` attaches devices only to an `OVSSwitch`. Containernet does not start or configure VMs.
- The examples `vmnet.py` and `compose_network/lab.py` use IPv4 only. [doc/internetinabox.md](doc/internetinabox.md) describes a lab with IPv4 and IPv6. [doc/compose-networks.md](doc/compose-networks.md) lists the limits of a Compose network in a lab.
- `examples/internetinabox.py` needs libvirt, which the install does not install.
- A `CPULimitedHost` needs cgroup v2. On a system that boots with cgroup v1, `CPULimitedHost` raises an error.
- The nested Docker deployment does not support resource limits for containers.
- Podman needs Podman 5.1 or later and no Docker on the same machine. [doc/podman.md](doc/podman.md) lists the supported systems and the differences from Docker.

## Tests

The tests need root rights, and they change the network, the firewall and the Docker state of the machine. So run them only in a throwaway VM, after a complete install. Install Containernet with the extra `test`, for example `pip install -e ".[test]"`.

The tests start `pytest`, `python` and `mn` by name, so as root they need the `PATH` of your venv. `env PATH="$PATH"` gives it to them. Run the two commands below in the clone, with the venv active.

`make test` runs `pytest` on the unit tests in `mininet/test/` and on the example tests that do not have the mark `slow`:

```bash
sudo env PATH="$PATH" make test
```

`make slowtest` runs all example tests:

```bash
sudo env PATH="$PATH" make slowtest
```

`make testall` runs the whole suite: first the unit tests and the example tests as root, then the checks as your user. Run it as a normal user with `sudo` rights, with the venv active:

```bash
make testall
```

`make testall` runs only in a VM, on a GitHub-hosted runner of GitHub Actions, or with `THROWAWAY=yes`. On any other machine, it refuses to run. On a throwaway machine that is not a VM, run `make testall THROWAWAY=yes`.

`SUITE` selects the parts of the suite, and `PYTEST_ARGS` gives arguments to `pytest`. This command runs only one check:

```bash
make testall SUITE=checks PYTEST_ARGS='-k 16-nat-rules'
```

[checks/README.md](checks/README.md) describes the checks.

## Contributing

Contributions are very welcome. Report a problem on the [issue page](https://github.com/MeatBunny/containernet/issues) of this fork, not to the upstream project. Send a change as a pull request to [this fork](https://github.com/MeatBunny/containernet).

Test your change with the whole suite in a throwaway VM with `make testall`, see [Tests](#tests).

## Credits and license

Containernet 4 builds on the work of the authors of Mininet and Containernet (see `CONTRIBUTORS` and `LICENSE`). Research that uses it can cite the Containernet paper [MeDICINE](http://ieeexplore.ieee.org/document/7919490/) (IEEE NFV-SDN 2016, doi: 10.1109/NFV-SDN.2016.7919490).

The license is in the file `LICENSE`.
