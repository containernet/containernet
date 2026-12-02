# Containernet with Podman

Containernet can use Podman in place of Docker as its container engine.
Podman support is best effort.
The Python code of Containernet stays on the Docker API, and Podman serves this API on its socket.

Each command block has the mark "tested" or "not tested".
A test ran each block with the mark "tested" in the same form.

## Requirements

- Podman 5.1 or later from the distribution.
- Debian 13, Ubuntu 26.04 or later, Kali Linux, or another Debian-based distribution with such a Podman.
- No Docker on the same machine. Both engines claim the `docker` command and the Docker socket.

The tests passed with Podman 5.4.2 on Debian 13, Podman 5.7.0 on Ubuntu 26.04 and Podman 5.8.6 on Kali.

## Install

Follow the direct installation in [README-beta.md](../README-beta.md#option-1-direct-installation).
Give the playbook the option `-e containernet_engine=podman`.

Tested.

```bash
sudo ansible-playbook -i "localhost," -c local containernet/ansible/install.yml -e containernet_engine=podman
```

The playbook installs `podman`, `podman-docker` and `podman-compose` from the distribution.
It also does these steps:

- It creates `/etc/containers/nodocker`. Without it, each `docker` command of Podman prints a note to stderr. Containernet reads this output.
- It writes `/etc/containers/registries.conf.d/50-containernet.conf`. With it, Podman pulls a short image name such as `user/image` from Docker Hub, as Docker does.
- It starts `podman.socket` and enables it at boot. `docker.from_env()` finds this socket through `/run/docker.sock`.

The playbook stops if Docker is installed.
It also stops before it installs anything if the distribution offers no Podman 5.1 or later.

A later run of the playbook needs the same option.
Without the option, the playbook stops with the message "Podman is installed. Run the playbook with -e containernet_engine=podman."
It does not install Docker over Podman.

Then install Containernet in a venv, as [README-beta.md](../README-beta.md#option-1-direct-installation) shows.

## Use

Run Containernet as root, as with Docker.
The containers of Containernet are in the store of root Podman.

Tested.

```bash
sudo docker ps -a
```

`util/m` enters a container of Containernet with `sudo docker exec`.
A user without root rights has no access to the containers of root Podman.
Podman has no `docker` group.

Tested.

```bash
util/m d1 hostname
```

## Differences from Docker

Containernet removes these differences, so a topology works the same on both engines:

- Containernet stops a container with a timeout of 0 before it removes the container. Podman otherwise waits 10 s before a forced removal kills a container.
- Containernet adds the capability `NET_RAW` to each container. Docker gives it by default, and Podman does not. Without it, `ping` of a current Ubuntu image fails.
- Containernet stops the hosts in the reverse order of their start. Podman refuses to remove a container while another container shares one of its namespaces, for example with `ipc_mode`.
- `addExternal()` finds the bridge of a Podman network by its gateway address. Podman names the bridge `podman<n>`, and its Docker API does not give this name.
- Containernet writes the DNS servers of a host with `network_mode='none'` into its `/etc/resolv.conf`. Podman ignores them in this mode.
- All Docker hosts share one client of the Docker API. A new client asks the engine for its version, and Podman can take seconds for this answer.

These differences stay:

- Podman takes its subnets from `10.0.0.0/8`, the default subnet of Mininet. Docker takes them from `172.16.0.0/12` and `192.168.0.0/16`.
  - The default network `podman` has `10.88.0.0/16`. Each container of Containernet has its `eth0` in it.
  - A new network without a subnet gets a `/24` from `10.89.0.0` on, for example `10.89.0.0/24`.
- A Mininet host sends packets for `10.0.0.0/8` straight into the Mininet network, not to the NAT of Mininet. So it cannot reach a container in such a Podman network through the NAT. Give the network a subnet outside of `10.0.0.0/8`, or give Mininet another `ipBase`.
- Podman has no network `host`. Docker creates it by default.
- Podman makes the bridge of a network with its first running container and removes it when the last one stops. So `addExternal()` of a Podman network needs a running container in the network.
- Podman refuses `removeDocker()` of a container while another container shares one of its namespaces. The call gives an error line, the container stops, and `net.stop()` removes it after the other container.

## Skipped tests

One test of Containernet has a skip for Podman: `testLab` of `examples/test/test_internetinabox.py`.
The example `examples/internetinabox.py` needs Docker, see [internetinabox.md](internetinabox.md).
With Podman, the example ends at its start with a message and changes nothing. `testPodman` of the same file tests that.
