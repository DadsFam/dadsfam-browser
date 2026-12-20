#!/bin/bash
# Source tarball, Fedora RPM and Arch package.
#   packaging/build-linux.sh OUTDIR
# Needs: gcc, python3, rsvg-convert, rpmbuild, zstd.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
version="$(cat "$here/VERSION")"
name="dadsfam-browser-$version"
tmp="$(mktemp -d)"; trap 'rm -rf "${tmp:?}"' EXIT
export PYTHONDONTWRITEBYTECODE=1

# the source, as it is here, without anything that was built
mkdir "$tmp/$name"
tar -C "$here" --exclude=__pycache__ --exclude='*.pyc' --exclude=./build --exclude=./stage --exclude=./.git -cf - . | tar -C "$tmp/$name" -xf -
tar -C "$tmp" --owner=0 --group=0 --numeric-owner --sort=name --mtime="$(date -u +%F)" -czf "$out/$name.tar.gz" "$name"

# RPM, from that source
top="$tmp/rpm"; mkdir -p "$top"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
cp "$out/$name.tar.gz" "$top/SOURCES/"
rpmbuild -bb --quiet --nodeps --define "_topdir $top" --define "dfb_version $version" "$tmp/$name/packaging/rpm/dadsfam-browser.spec"
cp "$top"/RPMS/x86_64/*.rpm "$out/"

# Arch package, from the same source
"$tmp/$name/packaging/stage.sh" "$tmp/stage" "$tmp/build" >/dev/null
python3 "$tmp/$name/packaging/arch/build_pkg.py" "$tmp/stage" "$out" "$version"
ls -l "$out"
