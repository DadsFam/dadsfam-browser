#!/bin/bash
# Runs a command on a private X screen with a window manager and a compositor (for round corners and shadows).
#   tests/screen.sh 1440x900 python3 tests/something.py
size="$1"; shift
n=$((90 + RANDOM % 900))
export GLYCIN_DISABLE_SANDBOX=1
Xvfb ":$n" -screen 0 "${size}x24" +extension Composite +extension RANDR -nolisten tcp >/dev/null 2>&1 & x=$!
export DISPLAY=":$n" GDK_BACKEND=x11 MOZ_ENABLE_WAYLAND=0 LIBGL_ALWAYS_SOFTWARE=1 NO_AT_BRIDGE=1
for _ in $(seq 100); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.05; done
openbox --config-file "$(dirname "$0")/openbox.xml" >/dev/null 2>&1 & o=$!
picom --backend xrender --no-fading-openclose --config /dev/null >/dev/null 2>&1 & p=$!
sleep 0.4
dbus-run-session -- "$@"; rc=$?
kill $p $o $x 2>/dev/null
exit $rc
