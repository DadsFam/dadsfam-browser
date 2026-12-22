#!/bin/bash
# Builds everything and lays the Linux files out the way they are installed.
#   packaging/stage.sh ROOT [WORK]
# Needs: gcc (with a static libc if there is one), python3, rsvg-convert.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
root="$(mkdir -p "$1" && cd "$1" && pwd)"
work="${2:-$here/build}"; mkdir -p "$work"; work="$(cd "$work" && pwd)"
version="$(cat "$here/VERSION")"
export PYTHONDONTWRITEBYTECODE=1
umask 022

cd "$here/src"
flags=(-std=c11 -O2 -Wall -Wextra -D_FORTIFY_SOURCE=3 -fstack-protector-strong "-DDFB_VERSION=\"$version\"" -s)
files=(engine-tool.c untar.c brand.c omni.c os.c)
# static if it can be, so that the same file works on every distribution
gcc "${flags[@]}" -static -o "$work/dfb-engine" "${files[@]}" 2>/dev/null || gcc "${flags[@]}" -o "$work/dfb-engine" "${files[@]}"
cd "$here"
python3 tools/make_brand.py "$work/brand" >/dev/null
python3 tools/build_layer.py "$work/layer" --pictures "$work/brand" >/dev/null

put() { install -D -m "$1" "$2" "$root/$3"; }
put 755 linux/dadsfam-browser usr/bin/dadsfam-browser
put 755 linux/update-engine usr/libexec/dadsfam-browser/update-engine
put 755 linux/check-engine usr/libexec/dadsfam-browser/check-engine
put 755 linux/install-update usr/libexec/dadsfam-browser/install-update
put 755 "$work/dfb-engine" usr/libexec/dadsfam-browser/dfb-engine
for unit in dadsfam-browser-update.service dadsfam-browser-update.timer dadsfam-browser-check@.service; do
  put 644 "linux/$unit" "usr/lib/systemd/system/$unit"
done
put 644 linux/dadsfam-browser.desktop usr/share/applications/dadsfam-browser.desktop
put 644 linux/za.co.dadsfam.browser.policy usr/share/polkit-1/actions/za.co.dadsfam.browser.policy
# the public half of DadsFam's release key, for install-update (DFB_RELEASE_KEY: a test key, for test builds)
put 644 "${DFB_RELEASE_KEY:-packaging/release-key.pem}" usr/share/dadsfam-browser/release-key.pem
# Mozilla's release key as it was when this version was made, for update-engine: it says which signing keys Mozilla withdrew
put 644 packaging/mozilla-key.asc usr/share/dadsfam-browser/mozilla-key.asc
put 644 linux/za.co.dadsfam.browser.metainfo.xml usr/share/metainfo/za.co.dadsfam.browser.metainfo.xml
cat NOTICE.txt <(echo; echo) LICENSE > "$work/LICENSE.txt"
put 644 "$work/LICENSE.txt" usr/share/dadsfam-browser/LICENSE.txt
for png in "$work"/brand/linux/[0-9]*.png; do
  px="$(basename "$png" .png)"
  put 644 "$png" "usr/share/icons/hicolor/${px}x${px}/apps/dadsfam-browser.png"
done
put 644 "$work/brand/linux/scalable.svg" usr/share/icons/hicolor/scalable/apps/dadsfam-browser.svg
mkdir -p "$root/usr/share/dadsfam-browser/engine-layer" "$root/opt/dadsfam-browser"
cp -r "$work/layer/." "$root/usr/share/dadsfam-browser/engine-layer/"
rm -f "${root:?}/usr/share/dadsfam-browser/engine-layer/icons/main-window.ico"     # only Windows needs it
find "$root" -type d -exec chmod 755 {} +
echo "$version is laid out in $root"
