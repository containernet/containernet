# A fake internet in a box

`examples/internetinabox.py` starts a small internet with one command.
It has two purposes:

- It is a showcase of the new features of Containernet.
- It is an example of a fake internet for a lab. VMs on two libvirt networks get addresses, names and routes as on the real internet.

The lab has 12 FRR routers in five autonomous systems, a home network behind NAT, a server network and a Docker Compose project.
Each network has IPv4 and IPv6.
One exit leads to the real internet.

Each command block has the mark "tested" or "not tested".
A test ran each block with the mark "tested" in the same form.

## What the lab shows

These features of Containernet are part of the lab:

- `net.addExternal()` attaches two libvirt bridges and a Docker network to lab switches.
- The Docker network joins the lab after `net.start()`.
- The Compose project runs unchanged, with the method of [compose-networks.md](compose-networks.md).
- The host `cpulimited` is a `CPULimitedHost` with a cgroup v2 limit.
- The host `notools` runs on the image `debian:13`, which has no `ip` and no `ping`.
- The `NAT` node `uplinknat` is the second of two NAT steps.
- The router `internet` uses the tun device of the host with the parameter `devices`. The container is not privileged.
- The container `dhcpdns` serves DHCP, router advertisements and DNS, as the DHCP server of `examples/vmnet.py` does.

## Preconditions

- Containernet, installed by the playbook as [README-beta.md](../README-beta.md#installation) says.
- libvirt with the command `virsh`. The install of Containernet does not install libvirt. Without `virsh`, the example ends with a message.
- Docker Compose, the command `docker compose`. Without it, the example ends with a message.
- Docker, not Podman. With Podman, the example ends with a message.
- The tests ran with Docker 29.10.0 and Docker Compose 5.8.0. An older release can lack a key of the override file.
- No libvirt networks with the names `cnet-home` and `cnet-dmz`.

The lab needs a machine of at least this size:

| Resource | Minimum | Measured |
|---|---|---|
| Memory | 2 GB free | The lab used 0.67 GB more than the idle system. Each FRR router used 31 to 35 MB, `internet` 42 MB. |
| CPU | 2 cores | The start used up to 1.9 cores for about 15 seconds. At rest, the lab used less than 0.1 cores. |
| Disk | 1 GB free | The router image `containernet_example:frr` uses 330 MB. |
| Time | 3 minutes for the first start | The first start with the image build took 86 to 112 seconds until all 52 BGP sessions were up. A later start took 54 to 59 seconds. The stop took 11 to 17 seconds. |

The measurements come from a test on a VM with 4 cores and 8 GB of memory.
The minimum values have a margin of about two to three times.

## Start and stop

Run the example in the `containernet` directory with the venv active:

Tested.

```
sudo env PATH="$PATH" python3 examples/internetinabox.py
```

The example does these steps:

1. It defines and starts the libvirt networks `cnet-home` and `cnet-dmz`.
2. It starts the Compose project of `examples/compose_network/` with the override file `internetinabox.yaml`.
3. It builds the image `containernet_example:frr` from `examples/example-containers/Dockerfile.frr`, if the image is missing.
4. It starts the lab and the CLI.

`exit` in the CLI stops the lab, the Compose project and the two libvirt networks.
The two libvirt networks are then undefined.
At their first use after a boot, libvirt and Docker make firewall chains and tables.
They stay after the stop, with no rule other than jumps to empty chains.
So they do not change how the host treats packets.
If Docker built no image since the boot, the image build gives the Docker bridge `docker0` a link-local IPv6 route.
Ctrl-C during the start, SIGTERM and SIGHUP do the same.
A second Ctrl-C during the stop stops no part of the stop.
SIGHUP comes for example when the terminal of the example closes.
An error during the start also stops all parts.

## The networks

| Network | IPv4 | IPv6 | Kind |
|---|---|---|---|
| `cnet-home` | 192.168.148.0/24 | 2001:db8:4cbd:1::/64 | libvirt network, bridge `cnet-home0`, behind the NAT of `homegw` |
| `cnet-dmz` | 203.0.113.0/24 | 2001:db8:9ec3:1::/64 | libvirt network, bridge `cnet-dmz0` |
| Compose | 198.51.100.0/24 | 2001:db8:9ec3:2::/64 | Docker network `internetinabox_default`, bridge `cnet-inetbox0` |
| Links and LANs of the routers | /30 and /24 prefixes of 100.64.0.0/10 | /64 prefixes of 2001:db8::/32 | lab links |

The two libvirt networks have no address of the host, no DHCP of libvirt and no NAT of libvirt.
The lab serves them.
A VM on `cnet-home` gets an address from 192.168.148.100 to 192.168.148.199 and a SLAAC address.
A VM on `cnet-dmz` gets an address from 203.0.113.100 to 203.0.113.199 and a SLAAC address.
The table `LINKS` of the script holds each address of the lab.

## The routing design

| AS | Role | Routers |
|---|---|---|
| 64496 | Access provider of the home network | `accedge`, `accborder` |
| 64497 | Tier-1 network A | `t1aedge`, `t1apeer`, `t1acore` |
| 64499 | Tier-1 network B | `t1bpeer`, `t1bedge`, `t1bcore` |
| 64498 | Hosting provider of the server network and of the Compose project | `hostborder`, `servergw` |
| 64500 | All other networks, with the exit | `internet` |

The home gateway `homegw` runs no BGP.
It has static default routes to its provider, as a real home router does.

- eBGP connects the autonomous systems. The two Tier-1 networks meet on the private peering link `t1apeer` to `t1bpeer`.
- Inside each autonomous system, IS-IS carries the loopbacks and the links. iBGP runs between the loopbacks, as a full mesh.
- The path from `cnet-home` to `cnet-dmz` has 9 routers: `homegw`, `accedge`, `accborder`, `t1aedge`, `t1apeer`, `t1bpeer`, `t1bedge`, `hostborder` and `servergw`.
- When the peering link goes down, the traffic takes the path through the AS 64500. That path has 10 routers.

## The exit to the internet

The whole lab is behind two NAT steps.
The router `internet` masquerades the lab to the exit link.
`uplinknat` masquerades the exit link to the addresses of the host.

The exit carries IPv4 only, for two reasons:

- The lab changes no IPv6 setting of the host. IPv6 to the outside needs IPv6 forwarding of the host. That removes the IPv6 default route that the host learns from router advertisements.
- The lab works when the home or work network of the user has no working IPv6.

NAT64 and DNS64 in the router `internet` give the IPv6 of the lab the outside.
The DNS server unbound gives each outside name an IPv6 address in 2001:db8:3380:64::/96.
The translator tayga turns the IPv6 packets to these addresses into IPv4 packets.
These IPv4 packets then take the two NAT steps.
So a VM of the lab reaches each outside name over IPv6, as in many mobile networks.

## The Compose network

The Docker network has no IPv6 on purpose.
For a network with IPv6, Docker turns on IPv6 forwarding for the whole machine and leaves it on.
A machine that learns its own IPv6 route from router advertisements then loses that route.
So `servergw` gives the services their IPv6.

The override file `examples/compose_network/internetinabox.yaml` does these things:

- It names the bridge `cnet-inetbox0` and gives the network 198.51.100.0/24.
- `com.docker.network.bridge.inhibit_ipv4` keeps the address 198.51.100.1 off the bridge. The router `servergw` holds it.
- The endpoint sysctl `net.ipv6.conf.IFNAME.disable_ipv6=0` keeps IPv6 on in each service. Docker disables IPv6 on an interface that it gives no IPv6 address.
- The service `web` has a fixed MAC address. Its SLAAC address is therefore fixed: 2001:db8:9ec3:2:42:c6ff:fe33:640a.
- The services ask the DNS server of the lab at 203.0.113.2.

Before the first router advertisement, the example checks that the host takes nothing from them.
The Docker network must have no IPv6, and each bridge must have `accept_ra` 0 or IPv6 off.
Else the example stops.

The exit link `uplinknat-eth0` is the one lab interface on the host.
It has the address 2001:db8:3380:3::1/64, so that each network of the lab has IPv6.
The example sets its `accept_ra` to 0 when the link exists, before the first router starts.
So the host takes no route and no address from the lab on it.
The check above covers this interface too.

With the kernel module `br_netfilter`, the frames inside a bridge pass iptables and ip6tables.
A FORWARD policy DROP then drops the frames of the lab.
Docker also drops the frames to the Compose services that come through a bridge port.
In that case, the example adds a rule for each of its three bridges that accepts these frames.
It also adds a rule that accepts the bridged frames to 198.51.100.0/24 before the rules of Docker.
The stop removes these rules.

## DNS

The domain of the lab is `example`.
Each router and the hosts `dhcpdns`, `cpulimited` and `notools` have a name `<node>.example`.
`web.example` names the Compose service.
A router of an autonomous system has the name of its loopback.
Each other node has the name of its first address, for example `homegw.example` is 192.168.148.1.
A VM gets the name of its DHCP host name.
`dhcpdns` keeps the names of `example` local and asks unbound for each other name.

## Commands in the CLI

Tested.

```
containernet> t1aedge vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24'
containernet> t1apeer vtysh -c 'show isis neighbor'
containernet> cpulimited ping -c 2 notools
containernet> cpulimited ping -c 2 2001:db8:9ec3:2:42:c6ff:fe33:640a
containernet> dhcpdns curl -s tftp://198.51.100.10/marker
containernet> dhcpdns curl -s -g tftp://[2001:db8:9ec3:2:42:c6ff:fe33:640a]/marker
```

The CLI replaces the node name `notools` with its address.
The service `web` serves its marker over TFTP.

The failover:

Tested.

```
containernet> link t1apeer t1bpeer down
containernet> t1aedge vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24'
containernet> link t1apeer t1bpeer up
```

After the link goes down, the best path of 203.0.113.0/24 on `t1aedge` has the AS path 64500 64499 64498.
The failover took about 1 second in the test, and the return about 4 seconds.

## Attach a VM

A VM attaches to a libvirt network of the lab while the lab runs.
It needs only DHCP on its interface.
The interface element of the libvirt domain:

Tested.

```xml
<interface type='network'>
  <source network='cnet-home'/>
  <model type='virtio'/>
</interface>
```

## After a crash

`exit` removes all that the example made.
If the example ends without its stop, some parts can stay.
That happens for example after SIGKILL or a power loss.

- The libvirt networks. The next start refuses to run and names them.
- The NAT rules of `uplinknat` in iptables. `mn -c` does not remove them. A later normal stop of the example removes them.
- The value 1 of `net.ipv4.ip_forward`. `uplinknat` sets it. A machine with Docker has the value 1 anyway.
- The Compose project.
- The lab containers and switches.

These commands remove them:

Not tested.

```
sudo virsh net-destroy cnet-home; sudo virsh net-undefine cnet-home
sudo virsh net-destroy cnet-dmz; sudo virsh net-undefine cnet-dmz
docker compose -p internetinabox down
sudo env PATH="$PATH" mn -c
```

## Limits

- The lab uses addresses from 100.64.0.0/10. A host behind carrier-grade NAT or with Tailscale uses this range too. Then some outside addresses can collide with lab addresses.
- The lab also uses 192.168.148.0/24, 203.0.113.0/24 and 198.51.100.0/24. If the network or the DNS server of the host is in one of them, the lab routes these packets inside the lab.
- `web` has a SLAAC address. Docker gives no fixed IPv6 address on a network without IPv6.
- `cpu=0.25` of `cpulimited` is a quarter of all cores of the host, not of one core.
- No IPv6 packet leaves the lab. The lab reaches the outside over IPv6 only through NAT64.
- The example needs Docker. Podman 5.4 refuses the MAC address of a service network in the override file. With a later Podman, the bridge of the Compose network takes router advertisements. So with Podman, the example ends at its start with a message and changes nothing.
- The FRR routers run with the capability `SYS_ADMIN`. zebra and mgmtd of FRR end at their start without it.
