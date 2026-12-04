#!/bin/bash
# The README playbook install left OVS active and enabled at boot, the OVS test controller stopped and disabled, the Mininet packages (iproute2, xhost, pycodestyle), the OVS test controller program, mnexec with its version and man page, the Docker repository of the distribution rule, Docker and containerd active and enabled at boot (with Podman: the Podman packages and its API socket), NetworkManager (if active) with the unmanaged devices of the playbook and the lab devices unmanaged; the playbook also runs from a clone with another name, and mn --test pingall works
. "$CHECKS/lib.sh"
trap clean_mn EXIT

. /etc/os-release
echo "system: $PRETTY_NAME (ID=$ID ID_LIKE=${ID_LIKE:-} VERSION_CODENAME=${VERSION_CODENAME:-} UBUNTU_CODENAME=${UBUNTU_CODENAME:-})"

# Open vSwitch: the playbook enables and starts it
e=$(systemctl is-enabled openvswitch-switch 2>&1); a=$(systemctl is-active openvswitch-switch 2>&1)
echo "openvswitch-switch: is-enabled=$e is-active=$a"
[ "$e" = enabled ] || fail "openvswitch-switch is not enabled at boot ($e)"
[ "$a" = active ] || fail "openvswitch-switch is not active ($a)"
need "ovs-vsctl show fails" root ovs-vsctl show > /dev/null
# The test controller of OVS listens on the port of the Mininet controller
# systemctl writes notes for a SysV service to stderr: only the state counts
e=$(systemctl is-enabled openvswitch-testcontroller 2> /dev/null); a=$(systemctl is-active openvswitch-testcontroller 2>&1)
echo "openvswitch-testcontroller: is-enabled=$e is-active=$a"
[ "$e" != enabled ] || fail "openvswitch-testcontroller is enabled at boot"
[ "$a" != active ] || fail "openvswitch-testcontroller is active"

# Mininet packages
for p in iproute2 x11-xserver-utils pycodestyle; do
    s=$(dpkg-query -W -f '${Status} ${Version}' "$p" 2>&1); echo "package $p: $s"
    case $s in *"ok installed"*) ;; *) fail "package $p is not installed" ;; esac
done
for f in /usr/bin/ip /usr/sbin/bridge /usr/bin/xhost /usr/bin/pycodestyle; do
    ls -l "$f" || fail "$f is missing"
done
c=$(command -v ovs-testcontroller) && ls -l "$c" || fail "the OVS test controller ovs-testcontroller is not on the PATH"

# mnexec: version from mininet/net.py, man page of mnexec
v=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' mininet/net.py)
mv_=$(mnexec -v 2>&1); echo "mininet/net.py VERSION=$v, $(command -v mnexec) -v: '$mv_'"
[ -n "$v" ] && [ "$mv_" = "$v" ] || fail "mnexec -v ('$mv_') is not the VERSION of mininet/net.py ('$v')"
m=/usr/share/man/man1/mnexec.1
grep -m 1 '^\.TH' "$m" || fail "$m is missing"
grep -q "$v" "$m" || fail "$m does not name version $v"
! grep -q Traceback "$m" || fail "$m holds a Python traceback"

src=/etc/apt/sources.list.d/docker.sources
if [ "$ENGINE" = podman ]; then
    # Podman: the packages of the distribution, no Docker repository, the
    # Docker API of Podman for root, which the Python code uses
    for p in podman podman-docker podman-compose; do
        s=$(dpkg-query -W -f '${Status} ${Version}' "$p" 2>&1); echo "package $p: $s"
        case $s in *"ok installed"*) ;; *) fail "package $p is not installed" ;; esac
    done
    [ ! -e "$src" ] || fail "the playbook wrote $src for Podman"
    e=$(systemctl is-enabled podman.socket 2>&1); a=$(systemctl is-active podman.socket 2>&1)
    echo "podman.socket: is-enabled=$e is-active=$a"
    [ "$e" = enabled ] && [ "$a" = active ] || fail "podman.socket is not enabled and active"
    dv=$(root python3 -c 'import docker; print(docker.from_env().version()["Version"])' 2>&1); echo "Podman API: $dv"
    [[ $dv =~ ^[0-9]+\. ]] || fail "the Docker API of Podman does not answer"
    eng="Podman $dv"
else
    # Docker repository: Ubuntu and Debian their own; others the Ubuntu one of
    # UBUNTU_CODENAME, else Debian docker_fallback_release
    fb=$(sed -n 's/^ *docker_fallback_release: *//p' ansible/install.yml)
    case $ID in
        ubuntu | debian) os=$ID suite=${VERSION_CODENAME:-} ;;
        *) if [ -n "${UBUNTU_CODENAME:-}" ]; then os=ubuntu suite=$UBUNTU_CODENAME; else os=debian suite=$fb; fi ;;
    esac
    echo "expected Docker repository: linux/$os $suite"; cat "$src" || fail "the playbook did not write $src"
    grep -qx "URIs: https://download.docker.com/linux/$os" "$src" || fail "$src does not use linux/$os"
    grep -qx "Suites: $suite" "$src" || fail "$src does not use suite $suite"
    apt-cache policy docker-ce | sed -n '1,8p'
    apt-cache policy docker-ce | grep -q "download.docker.com/linux/$os $suite" || fail "docker-ce does not come from linux/$os $suite"
    dv=$(sudo docker version --format '{{.Server.Version}}' 2>&1); echo "Docker server: $dv"
    [[ $dv =~ ^[0-9]+\. ]] || fail "the Docker server does not answer"
    # The package starts Docker, a system preset (Kali) can leave it off at boot
    for u in docker containerd; do
        e=$(systemctl is-enabled $u 2>&1); a=$(systemctl is-active $u 2>&1)
        echo "$u: is-enabled=$e is-active=$a"
        [ "$e" = enabled ] && [ "$a" = active ] || fail "$u is not enabled at boot and active"
    done
    eng="Docker linux/$os $suite"
fi

# NetworkManager: the file of the playbook is in its configuration, and it
# leaves the devices of a lab alone
nm="NetworkManager not active"
if systemctl -q is-active NetworkManager; then
    want=$(sed -n 's/^ *unmanaged-devices+=//p' ansible/install.yml)
    have=$(sudo NetworkManager --print-config | sed -n '/^\[keyfile\]/,/^\[/s/^unmanaged-devices=//p')
    echo "playbook: $want"; echo "NetworkManager unmanaged-devices: $have"
    [ -n "$want" ] || fail "no unmanaged-devices+= in ansible/install.yml"
    IFS=';' read -ra specs <<< "$want"
    for s in "${specs[@]}"; do
        [[ ";${have//,/;};" == *";$s;"* ]] || fail "unmanaged-devices of NetworkManager lacks $s"
    done
    sudo ip link add cnetck0 type bridge || fail "no bridge cnetck0"
    cat > "$CHECK_DIR/nm.py" <<'EOF'
import subprocess, time
from mininet.net import Containernet
from mininet.node import OVSSwitch
net = Containernet()
s1 = net.addSwitch( 's1', cls=OVSSwitch, failMode='standalone' )
sw = net.addSwitch( 'sw-nm0', cls=OVSSwitch, failMode='standalone' )
net.addLink( net.addHost( 'h1' ), s1 )
net.addLink( net.addHost( 'h2' ), sw )
net.addExternal( 'cnetck0', s1 )
net.start()
time.sleep( 5 )
print( subprocess.run( [ 'nmcli', '-t', '-f', 'DEVICE,STATE', 'device' ],
                       capture_output=True, text=True ).stdout )
net.stop()
EOF
    root python3 "$CHECK_DIR/nm.py" > "$CHECK_DIR/nm.log" 2>&1; rc=$?
    sudo ip link del cnetck0
    lab=$(grep -E '^(s1|sw-nm0|s1-eth[0-9]+|sw-nm0-eth[0-9]+|cnxv[0-9]+[ab]|ovs-system):' "$CHECK_DIR/nm.log"); echo "nmcli in a lab:" $lab
    [ "$rc" = 0 ] && [ "$(wc -l <<< "$lab")" -ge 7 ] || { tail -n 5 "$CHECK_DIR/nm.log"; fail "the lab for NetworkManager failed (exit code $rc)"; }
    ! grep -v ':unmanaged$' <<< "$lab" || fail "NetworkManager manages a lab device"
    nm="NetworkManager leaves the lab alone"
fi

# The README playbook command on a copy of the tree with another name
n=$CHECK_DIR/my-net; mkdir "$n" && tar -C "$D" --exclude=./venv -cf - . | tar -C "$n" -xf - || fail "no copy of the tree in $n"
echo "== ${PLAY[*]} $n/ansible/install.yml"
download "$CHECK_DIR/play.log" "${PLAY[@]}" "$n/ansible/install.yml"; rc=$?
grep -A1 'PLAY RECAP' "$CHECK_DIR/play.log"; echo "exit code $rc"
[ "$rc" = 0 ] && grep -q 'failed=0' "$CHECK_DIR/play.log" || { grep -A3 -m 3 'fatal:' "$CHECK_DIR/play.log"; fail "the playbook failed in a clone named my-net"; }
# The installed system runs a network (on other Debian-based distributions, mn works only if OVS runs)
root mn --test pingall > "$CHECK_DIR/mn.log" 2>&1; rc=$?
grep 'Results' "$CHECK_DIR/mn.log"; echo "mn --test pingall exit code $rc"
[ "$rc" = 0 ] && grep -q 'Results: 0% dropped' "$CHECK_DIR/mn.log" || { tail -n 5 "$CHECK_DIR/mn.log"; fail "mn --test pingall after the install"; }
pass "install results: pingall 0% dropped, OVS enabled+active, test controller off, packages, controller, mnexec $v, $eng, playbook in a clone named my-net, $nm"
