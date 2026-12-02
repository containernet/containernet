#!/bin/bash
# "sudo env PATH="$PATH" mn -x" on an X display whose cookie is only in ~/.Xauthority of the user: mn runs xhost (installed with the Mininet dependencies) with that cookie and the xterms of the hosts open
. "$CHECKS/lib.sh"

# mn runs the installed package: it must hold the term.py of the tree
inst=$(cd / && python3 -c 'import mininet.term as t; print(t.__file__)') || fail "mininet.term does not import"
sha256sum "$inst" "$D/mininet/term.py"
[ "$(sha256sum < "$inst")" = "$(sha256sum < "$D/mininet/term.py")" ] || fail "the installed $inst differs from the tree"

apt_helper xvfb xauth x11-utils
dpy=:97 XA=$HOME/.Xauthority
[ -e "$XA" ] && cp -p "$XA" "$CHECK_DIR/xa.bak"
cleanup() { clean_mn; kill "${XP:-}" 2>/dev/null; if [ -e "$CHECK_DIR/xa.bak" ]; then cp -p "$CHECK_DIR/xa.bak" "$XA"; else rm -f "$XA"; fi; }
trap cleanup EXIT

# An X server that accepts only clients with its cookie, as a desktop session or "ssh -X"
cookie=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
xauth -q -f "$CHECK_DIR/server.auth" add $dpy . "$cookie"
# -noreset: without clients, Xvfb resets and forgets the xhost list, a desktop does not.
Xvfb $dpy -auth "$CHECK_DIR/server.auth" -nolisten tcp -noreset > "$CHECK_DIR/xvfb.log" 2>&1 & XP=$!
for _ in $(seq 50); do [ -e /tmp/.X11-unix/X${dpy#:} ] && break; sleep 0.2; done
xauth -q -f "$XA" add $dpy . "$cookie"
export DISPLAY=$dpy; unset XAUTHORITY
echo "xhost of the user before: $(xhost 2>&1 | tr '\n' ' ')"
xhost > /dev/null 2>&1 || fail "precondition: the user cannot connect to the X server"
! xhost | grep -q 'SI:localuser:root' || fail "precondition: root is already allowed"
o=$(sudo env -u XAUTHORITY HOME=/root DISPLAY=$dpy xhost 2>&1); echo "root without the cookie: $o"
! grep -q 'access control' <<< "$o" || fail "precondition: the X server accepts root without a cookie, the check would prove nothing"

echo "xhost: $(command -v xhost)"
( for _ in $(seq 60); do xwininfo -root -tree 2>/dev/null | grep -q '"host: h1"' && { echo found > "$CHECK_DIR/win"; break; }; sleep 0.5; done ) & WP=$!
# mn waits until the watcher found the window, at most 30 s
printf 'sh for i in $(seq 60); do [ -e %s/win ] && break; sleep 0.5; done\nexit\n' "$CHECK_DIR" | root mn -x > "$CHECK_DIR/mn.log" 2>&1; rc=$?
wait $WP
grep -v '^\s*$' "$CHECK_DIR/mn.log" | tail -n 12; echo "mn -x exit code $rc"
! grep -q 'Traceback\|FileNotFoundError' "$CHECK_DIR/mn.log" || fail "mn -x failed"
[ "$rc" = 0 ] || fail "mn -x exit code $rc"
a=$(xhost 2>&1 | tr '\n' ' '); echo "xhost of the user after: $a"
grep -q 'SI:localuser:root' <<< "$a" || fail "mn did not run xhost +si:localuser:root on the display (no xhost or no cookie for root)"
[ -e "$CHECK_DIR/win" ] || fail "no xterm window 'host: h1' on the display"
pass "mn -x: xhost granted root, xterm of h1 opened, with the cookie of ~/.Xauthority only"
