# Containernet and virtual machines

This guide connects VMs to a Containernet lab.
The method `net.addExternal( name, switch )` makes a device of the host a port of a lab switch.
The example `examples/vmnet.py` uses it.

This guide is a draft.
Each command block has the mark "tested" or "not tested".
A test ran each block with the mark "tested" in the same form, with other names and addresses.

## The method addExternal()

`net.addExternal( name, switch )` accepts three kinds of devices:

- A plain interface, for example a lab NIC of a VM or a tap device. The interface becomes a port of the switch.
- A Linux bridge, for example the bridge of a libvirt network. Containernet creates a veth pair `cnxv<n>a` and `cnxv<n>b`. The first end joins the bridge, and the second end becomes the switch port.
- A Docker network with the driver `bridge`. Containernet finds the bridge of the network and attaches it as above.

The switch must be an `OVSSwitch`, for example an `OVSBridge`.
A call after `net.start()` also adds the port to the running switch.
`net.stop()` removes the veth pairs, and the device and the bridge stay.

The method refuses these cases with an error:

- A plain interface with an IPv4 address. This rule protects the management NIC.
- A plain interface that is already a port of a bridge or a bond. Attach the bridge in its place.
- A device that the lab already uses. A second attachment makes a loop.
- An Open vSwitch bridge.
- A Docker network with a driver other than `bridge`.

## The example vmnet.py

Each argument `NAME=SWITCH` attaches the device `NAME` to the lab switch `SWITCH`.
Each switch is one segment with one container `h<n>`.
The router `r1` connects all segments.
The lab containers use `network_mode='none'`, so the lab links are their only network.

| Option | Effect |
|---|---|
| `NAME=SWITCH` | Attach the device `NAME` to the switch `SWITCH`. Give one or more. |
| `--addr SWITCH=ADDRESS/PREFIX` | Give `r1` this address on the segment. The default for segment n is `10.0.n.1/24`. |
| `--dhcp SWITCH,...` | Serve DHCP on these segments from a `dnsmasq` container. It also answers DNS queries for the names `h<n>.lab`. |

On each segment, `h<n>` takes the address after `r1`, and the DHCP server takes the next address.
The DHCP server gives addresses from the upper half of each subnet, with `r1` as the router.

Not tested.

```
sudo env PATH="$PATH" python3 examples/vmnet.py --dhcp s1 enp2s0=s1 enp3s0=s1
```

## Situation 1: Containernet inside a VM

The Containernet VM has one management NIC and one lab NIC for each hypervisor network of the lab.
The management NIC keeps its configuration and the default route of the VM.

1. Add one NIC for each lab network to the Containernet VM.
2. Find the name of each lab NIC from its MAC address with `ip -br link`.
3. Remove the lab NICs from the network manager of the VM.
4. Make sure that the lab NICs have no IPv4 address.
5. Attach each lab NIC to a lab switch in the topology script, or use `examples/vmnet.py`.

Two lab NICs on one switch:

Tested.

```python
net.addExternal( 'enp2s0', s1 )
net.addExternal( 'enp3s0', s1 )
```

How to remove a NIC from the network manager:

| Network stack | Setting |
|---|---|
| NetworkManager | `nmcli device set enp2s0 managed no` until the next boot, or `unmanaged-devices+=interface-name:enp2s0` under `[keyfile]` in a file of your own in `/etc/NetworkManager/conf.d/` |
| systemd-networkd with netplan | A `.network` file in `/etc/systemd/network/` with the MAC addresses of the lab NICs under `[Match]` and `Unmanaged=yes` under `[Link]` |
| ifupdown | No `auto` line and no `iface` stanza for the NIC |

If the package `network-manager` is installed, the playbook writes `/etc/NetworkManager/conf.d/99-containernet.conf` and reloads NetworkManager.
The file adds these rules to `unmanaged-devices`:

- `interface-name:*-eth*`: the links of the lab nodes, for example `h1-eth0` and `s1-eth1`.
- `interface-name:cnxv*`: the veth pairs `cnxv<n>a` and `cnxv<n>b` of `addExternal()`.
- `driver:openvswitch`: all Open vSwitch bridges and internal ports, regardless of name (including `ovs-system`, `s1`, `s100`, `sw-lab0`, etc.).
- `interface-name:ovs-system`, `interface-name:s?` and `interface-name:s??`: fallback patterns for `ovs-system` and `LinuxBridge` switches `s1` to `s99`.

The file does not cover a device that you give to `addExternal()`, for example a lab NIC.
The playbook cannot know its name, so step 3 stays necessary for each lab NIC.

The patterns have these limits:

- A `LinuxBridge` switch with a name outside `s1` to `s99` does not match. Add its name to the file of your own, as for a lab NIC.
- `driver:openvswitch` makes all Open vSwitch bridges unmanaged by NetworkManager, including bridges outside of a lab.
- Each device with `-eth` in its name is unmanaged, also a device outside of a lab.
- The playbook replaces its file at each run. Put your own names into another file with `unmanaged-devices+=`, as in the table above.
- If you install NetworkManager after the playbook, run the playbook again.

The VM sends and receives frames with the MAC addresses of the lab nodes.
The hypervisor must pass these frames on each lab NIC:

| Hypervisor | Setting |
|---|---|
| libvirt with KVM | Use a libvirt network or a Linux bridge, not macvtap. Do not set `macTableManager='libvirt'`. Do not add the filter `clean-traffic`. |
| VMware Workstation on Linux | Give the user who starts Workstation read and write access to `/dev/vmnet<n>`. |
| VirtualBox | Set "Promiscuous Mode" of the adapter to "Allow All". |

## Situation 2: Containernet on the hypervisor host

The host has the network devices of each VM, so the same method works.

### libvirt: a tap device with a fixed name

Give the VM NIC a tap device with a fixed name.
libvirt creates the tap device and connects it to nothing.

Tested.

```xml
<interface type='ethernet'>
  <target dev='cn-vma0'/>
  <model type='virtio'/>
</interface>
```

Tested.

```python
net.addExternal( 'cn-vma0', s1 )
```

Rules for the name of the tap device:

- Do not start the name with `vnet`, `vif`, `macvtap` or `macvlan`. libvirt replaces such a name with a name of its own.
- Do not use the form `<text>-eth<number>`. `mn -c` deletes such interfaces.
- Use at most 15 characters.

### libvirt: the bridge of a network

The line `Bridge:` of `virsh net-info <network>` names the bridge of a libvirt network.
The lab adds a veth pair to that bridge.

Tested.

```python
net.addExternal( 'virbr5', s1 )
```

### VMware Workstation and VirtualBox

A host-only adapter such as `vmnet1` or `vboxnet0` has an address on the host.
Remove the address before the attachment.
The hypervisor can set the address again, for example at the start of a VM.

Not tested.

```
sudo ip addr flush dev vboxnet0
sudo env PATH="$PATH" python3 examples/vmnet.py vboxnet0=s1
```

### A VM that starts after the lab

A tap device that appears after `net.start()` needs its own attachment.
Call the method on the running lab.
It adds the port to the running switch.

Tested.

```python
net.start()
# start the VM, then wait for its tap device
net.addExternal( 'cn-vma0', s1 )
```

When the lab stops, the tap device stays, and the VM sees a link with no traffic.

## Lab services

Follow these rules for DHCP, routes and the management network:

- Use one DHCP server for each segment. For lab DHCP on a libvirt network, use an isolated network with no `<ip>` element.
- Never put the lab DHCP server on the management network or on a bridged network. It answers each DHCP request on that network.
- A VM with the DHCP and the NAT of its hypervisor needs a route to the lab subnets through `r1`.
- Give `r1` an address outside the DHCP range of the hypervisor.

## Firewall rules on a shared host

Docker, libvirt and Containernet all change the firewall of the host.

- When Docker turns on IP forwarding, it sets the policy of the iptables chain `FORWARD` to `DROP`. This policy also drops routed traffic of VMs.
- The Docker daemon option `"ip-forward-no-drop": true` keeps the policy.
- libvirt also adds rules for a network with no `<ip>` element. They reject routed traffic of that bridge and accept the traffic inside it.
- Frames through Open vSwitch do not pass iptables. These rules do not touch a tap device or a plain NIC on a lab switch.
- Frames through a Linux bridge pass iptables when the kernel has the module `br_netfilter` and `net.bridge.bridge-nf-call-iptables` is 1.

For a Linux bridge with `br_netfilter`, this rule accepts the frames inside the bridge:

Not tested.

```
sudo iptables -I DOCKER-USER -i virbr5 -o virbr5 -j ACCEPT
```

## What mn -c removes

`mn -c` removes these objects:

- The Open vSwitch bridges with the mark of Containernet.
- The interfaces with names of the form `<text>-eth<number>`.
- The veth pairs `cnxv<n>a` and `cnxv<n>b`.
- The containers with the label `com.containernet`, with their anonymous volumes.

`mn -c` keeps tap devices, other Open vSwitch bridges, libvirt networks and the devices `vmnet<n>` and `vboxnet<n>`.

## Limits

- The example `vmnet.py` uses IPv4 only. [internetinabox.md](internetinabox.md) describes a lab with IPv4 and IPv6 on two libvirt networks.
- Containernet does not start or configure VMs.
