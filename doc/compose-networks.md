# Docker Compose networks in a Containernet lab

A Compose project runs unchanged under `docker compose up`.
An override file gives its network a fixed subnet and a bridge name.
The lab attaches a switch to that bridge with `net.addExternal()`.
Lab nodes on that switch then share the subnet with the services.

The directory `examples/compose_network/` holds a full example.
`doc/vm-integration.md` describes the method `addExternal()`.

This guide is a draft.
Each command block has the mark "tested" or "not tested".
A test ran each block with the mark "tested" in the same form.

## Steps

1. Leave the Compose file of the project unchanged.
2. Write the override file `lab.yaml` next to the Compose file.
3. Start the project with both files.
4. In the topology script, attach a lab switch to the bridge.
5. Give the lab nodes on that switch addresses from the upper half of the subnet.
6. Start the lab. The lab nodes reach the services at their Compose addresses.
7. Stop the lab. The project keeps running.
8. Stop the project with `docker compose down`.

The override file for step 2:

Tested.

```yaml
networks:
  default:
    driver_opts:
      com.docker.network.bridge.name: cnet-app0
    ipam:
      config:
        - subnet: 172.30.0.0/24
          ip_range: 172.30.0.0/25
```

The commands for step 3 and the example lab:

Tested.

```
sudo docker compose -f compose.yaml -f lab.yaml up -d
sudo env PATH="$PATH" python3 lab.py
```

The lines of the topology script for steps 4 and 5:

Tested.

```python
d1 = net.addDocker( 'd1', dimage='containernet_example:debian13',
                    ip='172.30.0.129/24', network_mode='none' )
net.addLink( d1, s1 )
net.addExternal( 'cnet-app0', s1 )
```

## The override file

- Always give the network an explicit subnet. The default address pools of Docker can overlap other networks of the host.
- Docker gives the services addresses from `ip_range` only. The lab uses the rest of the subnet.
- The bridge name is optional. Without it, attach the switch by the name of the network, for example `app_default`.
- The keys fit a project that uses the network `default`. For a named network, write the keys under its name.
- An entry `ipv4_address` for a service gives it a fixed address. The example uses one for the service `web`.

Stop the lab before `docker compose down`.
A new `docker compose up` makes a new bridge, and the lab keeps the veth pair of the old bridge.

## A lab router as the gateway, with IPv6

The services can route through a lab router in place of the host.
The example `examples/internetinabox.py` and its override file `examples/compose_network/internetinabox.yaml` use this method:

- `com.docker.network.bridge.inhibit_ipv4: "true"` keeps the gateway address off the bridge. A lab router on the switch holds this address.
- The Docker network has no IPv6, and the file sets `enable_ipv6: false`.
- The endpoint sysctl `net.ipv6.conf.IFNAME.disable_ipv6=0` keeps IPv6 on in each service. Docker disables IPv6 on an interface that it gives no IPv6 address.
- The lab router sends router advertisements with a prefix. Each service then gets a SLAAC address and its IPv6 default route.
- A service with a fixed MAC address gets a fixed SLAAC address.

The Docker network has no IPv6 on purpose.
For a network with IPv6, Docker turns on IPv6 forwarding for the whole machine and leaves it on.
A machine that learns its own IPv6 route from router advertisements then loses that route.
The bridge has `accept_ra` 0, so the host takes nothing from the router advertisements of the lab.

The keys of the override file, a part of `internetinabox.yaml`:

Not tested in this short form. The full file ran in a test.

```yaml
networks:
  default:
    enable_ipv6: false
    driver_opts:
      com.docker.network.bridge.name: cnet-inetbox0
      com.docker.network.bridge.inhibit_ipv4: "true"
    ipam:
      config:
        - subnet: 198.51.100.0/24
          ip_range: 198.51.100.0/25
          gateway: 198.51.100.1
services:
  web:
    networks:
      default:
        mac_address: 02:42:c6:33:64:0a
        driver_opts:
          com.docker.network.endpoint.sysctls: net.ipv6.conf.IFNAME.disable_ipv6=0
```

## Firewall rules

The attachment works on layer 2.
The lab frames cross the bridge, and the host does not route them.
The Docker rules for routed traffic into a network do not apply.

With the module `br_netfilter` and `net.bridge.bridge-nf-call-iptables` at 1, the bridged frames pass iptables.
The frames enter through the bridge of the network, so the Docker rules for that bridge accept them.

## Limits

- Containernet does not emulate the links between the services. Delay and loss apply only on the lab side of the switch.
- Without `inhibit_ipv4`, the services keep the Docker gateway as their default route. A lab node outside the Compose subnet then needs source NAT on a lab router.
- The DNS server of Docker answers only inside the service containers. Lab nodes use the addresses of the services.
- The bridge has the gateway address of Docker. A lab node with a default route to that address reaches the internet through the NAT of Docker.
- The example `lab.py` uses IPv4 only. The section "A lab router as the gateway, with IPv6" and [internetinabox.md](internetinabox.md) show IPv6.
