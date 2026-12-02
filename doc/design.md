# Design decisions of Containernet

This document gives the main design decisions of Containernet and the reasons for them. [README-beta.md](../README-beta.md) and the other guides in this directory describe the use.

## Version 4 keeps the core and removes the rest

**Decision.** Version 4 keeps the Python API of Mininet and of Containernet 3, the `mn` command, the CLI, Open vSwitch, traffic control links and the Docker host.
It removes each part that has no use for labs of Docker hosts, VMs and Compose networks.

**Why.** Faultynet is a separate research add-on that such labs do not use.
The cluster edition cannot place a Docker host on another server.
MiniEdit is a Tk editor of almost 4000 lines that must follow each change of the core. `mn -x` still opens an xterm for each node.
Open vSwitch and its test controller replace the OpenFlow reference switch and controller, a C code base from 2013 with local patches.
The heavy examples built very large images or images of an old stack, or they needed an image of a third party.
The code for Python 2, cgroup v1 and old Open vSwitch releases went too, because no supported system runs it.
The section [Removed parts and their replacements](../README-beta.md#removed-parts-and-their-replacements) lists each removed part with its replacement.

## Host devices and VMs join a lab through one method

**Decision.** `net.addExternal( name, switch )` makes a device of the host a port of a lab switch.
The device can be a plain interface, a tap device, a Linux bridge or a Docker network with the driver `bridge`.
Containernet has no driver for a hypervisor. It does not start or configure VMs.

**Why.** Each hypervisor gives a VM a network device or a bridge on the host.
So one method serves libvirt, VMware Workstation and VirtualBox, with Containernet inside a VM or on the hypervisor host.
`mn -c` removes only the objects with the mark of Containernet, so the bridges of a hypervisor stay.
The `NAT` node adds and removes only its own rules, so the firewall rules of Docker and libvirt stay.
The method refuses a plain interface with an IPv4 address. This rule protects the management NIC.
[vm-integration.md](vm-integration.md) has the details.

## Compose projects stay unchanged

**Decision.** A Compose project runs unchanged under `docker compose up`.
A small override file gives its network a fixed subnet and a bridge name, and `addExternal()` attaches a lab switch to that bridge.
Containernet reads no Compose file and does not start a Compose project.

**Why.** The method for VMs also serves Compose, so the project needs no second attachment code.
The project needs no change for the lab, and it keeps running when the lab stops.
[compose-networks.md](compose-networks.md) has the steps and the limits.

## Podman as a best-effort second engine

**Decision.** The playbook option `-e containernet_engine=podman` installs Podman 5.1 or later from the distribution in place of Docker.
The Python code stays on the Docker API, and Podman serves this API on its socket.
Docker stays the default engine. Docker and Podman never run on the same machine.

**Why.** The Docker API keeps one code path for both engines.
Both engines claim the `docker` command and the Docker socket, so the playbook stops when it finds the other engine.
Best effort means this: Containernet repairs each Podman difference that it can, so a topology works the same on both engines.
A difference that stays gets a test skip that names the Podman cause, and [podman.md](podman.md) lists it.
A fault in the code of Containernet gets a repair, not a skip.

## One install path

**Decision.** The playbook `ansible/install.yml` installs the packages, the container engine, Open vSwitch, `mnexec` and the example image.
Then pip installs the Python package into a venv. The nested Docker image runs the same playbook.
The supported systems are Ubuntu 24.04 and 26.04, Debian 13 and Kali Linux.

**Why.** Many options of the old `util/install.sh` failed on current systems.
Two of its options deleted the SSH host keys and changed the boot and sysctl files of the host.
The playbook runs again after a `git pull` and works from a clone of any name and place.
Python 3.11 and later refuse a system-wide pip install, so the package goes into a venv.
The project dropped Ubuntu 22.04, because its standard support ends in 2027 and version 4 starts with this release.

## IPv6 in the example lab

**Decision.** In `examples/internetinabox.py`, each network of the lab has IPv4 and IPv6.
The exit to the internet carries IPv4 only, and NAT64 and DNS64 in the router `internet` give the lab IPv6 to the outside.
The lab never changes an IPv6 setting of the host.

**Why.** IPv6 to the outside needs IPv6 forwarding on the host, and forwarding removes the IPv6 default route that the host learns from router advertisements.
For the same reason, the Compose network has no IPv6 in Docker, and a lab router gives the services their IPv6.
The lab also works when the home or work network of the user has no working IPv6.
[internetinabox.md](internetinabox.md) describes the lab.

## Tests in throwaway machines

**Decision.** The tests run in throwaway VMs, never on a developer machine.
One command, `make testall`, runs the whole suite in one machine. It refuses to run outside of a VM.
Each test machine is a fresh system without Containernet. It installs Containernet with the playbook, as [README-beta.md](../README-beta.md) says.
Before each push, the suite passes on Ubuntu 24.04, Ubuntu 26.04, Debian 13 and Kali Linux.

**Why.** The tests need root rights and change the system. They create bridges, links and firewall rules, install helper packages and pull images.
The playbook is the only install path, so the tests must cover the install too.
Server and desktop installs use different network stacks, and NetworkManager can take over the ports of a lab.
So the playbook gives NetworkManager the name patterns of the lab devices to leave alone.
A check tests these patterns in a lab on each system where NetworkManager runs.
