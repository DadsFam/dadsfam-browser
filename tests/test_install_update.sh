#!/bin/bash
# The update helper (linux/install-update), as the administrator, on a computer where DadsFam Browser OLD is installed
# from a package that trusts KEY:
#   tests/test_install_update.sh PACKAGES KEY OTHER_KEY
# PACKAGES holds the packages of OLD and of a newer version NEW (rpm or pacman, whichever this computer uses), made with
# the public half of KEY (DFB_RELEASE_KEY=... when building). KEY and OTHER_KEY are private Ed25519 keys made only for
# tests. Every case gets its own folder; the last cases install NEW for real (on RPM systems also with rpm on its own,
# as when dnf can't, after putting OLD back each time).
set -uo pipefail
export LC_ALL=C
[ "$(id -u)" = 0 ] || { echo "run this as the administrator"; exit 2; }
[ $# = 3 ] || { echo "usage: $0 PACKAGES KEY OTHER_KEY"; exit 2; }
PKGS=$(cd "$1" && pwd) KEY=$2 OTHER=$3
HELPER=/usr/libexec/dadsfam-browser/install-update
if command -v pacman >/dev/null; then
  kind=pacman; glob='dadsfam-browser-*-1-x86_64.pkg.tar.zst'
  version_of() { sed -E 's/^dadsfam-browser-([0-9.]+)-1-x86_64\.pkg\.tar\.zst$/\1/' <<<"$1"; }
  installed() { pacman -Q dadsfam-browser 2>/dev/null | awk '{ sub(/-[0-9]+$/, "", $2); print $2 }'; }
else
  kind=rpm; glob='dadsfam-browser-*-1.x86_64.rpm'
  version_of() { sed -E 's/^dadsfam-browser-([0-9.]+)-1\.x86_64\.rpm$/\1/' <<<"$1"; }
  installed() { rpm -q --qf '%{VERSION}' dadsfam-browser 2>/dev/null; }
fi
mapfile -t found < <(cd "$PKGS" && ls $glob | sort -V)
[ ${#found[@]} -ge 2 ] || { echo "PACKAGES needs two versions of the $kind package"; exit 2; }
OLD_PKG=${found[0]} NEW_PKG=${found[-1]}
OLD=$(version_of "$OLD_PKG") NEW=$(version_of "$NEW_PKG")
[ "$(installed)" = "$OLD" ] || { echo "DadsFam Browser $OLD has to be installed first (it is: $(installed))"; exit 2; }
echo "helper: $kind, installed $OLD, update $NEW"

T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
chmod 755 "$T"
ok=0 bad=0
# sign FOLDER KEY: SHA256SUMS of its packages, and SHA256SUMS.sig the way tools/sign_release.py writes it
sign() {
  (cd "$1" && sha256sum -- dadsfam-browser-* > SHA256SUMS)
  sig_line "$1" "$2" > "$1/SHA256SUMS.sig"
}
sig_line() {
  local id
  id=$(openssl pkey -in "$2" -pubout -outform DER | tail -c 32 | sha256sum | cut -c1-16)
  printf 'ed25519 %s %s\n' "$id" "$(openssl pkeyutl -sign -inkey "$2" -rawin -in "$1/SHA256SUMS" | base64 -w0)"
}
# case NAME EXPECTED-EXIT [ENV...] -- ARGS...: runs the helper and compares
case_() {
  local name=$1 want=$2; shift 2
  local envs=()
  while [ "$1" != -- ]; do envs+=("$1"); shift; done; shift
  local out code
  out=$(env -i PATH=/usr/sbin:/usr/bin "${envs[@]}" timeout 600 "$HELPER" "$@" 2>&1); code=$?
  if [ "$code" = "$want" ]; then ok=$((ok + 1)); printf 'right  %-58s %s\n' "$name" "$(tail -n1 <<<"$out")"
  else bad=$((bad + 1)); printf 'WRONG  %-58s exit %s, wanted %s: %s\n' "$name" "$code" "$want" "$(tail -n3 <<<"$out" | tr '\n' ' ')"; fi
}
fresh() {  # fresh NAME: a folder with the new package, signed with KEY
  mkdir -p "$T/$1"; cp "$PKGS/$NEW_PKG" "$T/$1/"; sign "$T/$1" "$KEY"; echo "$T/$1"
}
args() { echo "$1/$2" "$1/SHA256SUMS" "$1/SHA256SUMS.sig"; }

d=$(fresh use)
case_ "three files are needed" 2 -- "$d/$NEW_PKG" "$d/SHA256SUMS"
case_ "a package with another name" 2 -- "$d/SHA256SUMS" "$d/SHA256SUMS" "$d/SHA256SUMS.sig"
cp "$d/SHA256SUMS" "$d/sums.txt"
case_ "a checksum list with another name" 2 -- "$d/$NEW_PKG" "$d/sums.txt" "$d/SHA256SUMS.sig"

d=$(fresh link); mkdir "$d/real"; mv "$d/$NEW_PKG" "$d/real/"; ln -s "real/$NEW_PKG" "$d/$NEW_PKG"
case_ "the package is a link" 2 -- $(args "$d" "$NEW_PKG")
d=$(fresh fifo); rm "$d/$NEW_PKG"; mkfifo "$d/$NEW_PKG"
case_ "the package is a pipe (no waiting for it)" 2 -- $(args "$d" "$NEW_PKG")
d=$(fresh bigsig); head -c 5000 /dev/zero | tr '\0' 'a' >> "$d/SHA256SUMS.sig"
case_ "a signature file that is too big" 2 -- $(args "$d" "$NEW_PKG")

d=$(fresh other); sig_line "$d" "$OTHER" > "$d/SHA256SUMS.sig"
case_ "signed with another key" 3 -- $(args "$d" "$NEW_PKG")
d=$(fresh foreignid); sed -E -i 's/^ed25519 [0-9a-f]{16} /ed25519 0123456789abcdef /' "$d/SHA256SUMS.sig"
case_ "a signature for another key's number" 3 -- $(args "$d" "$NEW_PKG")
d=$(fresh garbage); printf 'ed25519 %s %s\n' "$(cut -d' ' -f2 "$d/SHA256SUMS.sig")" "$(head -c 64 /dev/urandom | base64 -w0)" > "$d/SHA256SUMS.sig"
case_ "a signature that is made up" 3 -- $(args "$d" "$NEW_PKG")
d=$(fresh empty); : > "$d/SHA256SUMS.sig"
case_ "no signature at all" 3 -- $(args "$d" "$NEW_PKG")
d=$(fresh listchanged); echo "$(printf '0%.0s' {1..64})  extra-file" >> "$d/SHA256SUMS"
case_ "the list changed after it was signed" 3 -- $(args "$d" "$NEW_PKG")
d=$(fresh pkexec); sig_line "$d" "$OTHER" > "$d/SHA256SUMS.sig"; openssl pkey -in "$OTHER" -pubout -out "$T/other.pub.pem"
case_ "through pkexec, another key can't be slipped in" 3 DFB_RELEASE_KEY_FILE="$T/other.pub.pem" PKEXEC_UID=1000 -- $(args "$d" "$NEW_PKG")

d=$(fresh tampered); printf 'x' | dd of="$d/$NEW_PKG" bs=1 seek=4000 conv=notrunc status=none
case_ "the package changed after it was signed" 4 -- $(args "$d" "$NEW_PKG")
d=$(fresh oddline); echo "rm -rf /" >> "$d/SHA256SUMS"; sig_line "$d" "$KEY" > "$d/SHA256SUMS.sig"
case_ "a signed list with a line that isn't a checksum" 4 -- $(args "$d" "$NEW_PKG")
d=$(fresh unlisted); grep -v -- "$NEW_PKG" "$d/SHA256SUMS" > "$d/s" || :; mv "$d/s" "$d/SHA256SUMS"; sig_line "$d" "$KEY" > "$d/SHA256SUMS.sig"
case_ "the package isn't in the signed list" 4 -- $(args "$d" "$NEW_PKG")

# a correctly signed package that says it is another version than its name
IFS=. read -r a b c <<<"$NEW"; FAKE="$a.$b.$((c + 1))"
d="$T/renamed"; mkdir "$d"; cp "$PKGS/$NEW_PKG" "$d/${NEW_PKG/$NEW/$FAKE}"; sign "$d" "$KEY"
case_ "a package that isn't what its name says" 5 -- $(args "$d" "${NEW_PKG/$NEW/$FAKE}")
d="$T/notours"; mkdir "$d"; head -c 20000 /dev/urandom > "$d/$NEW_PKG"; sign "$d" "$KEY"
case_ "a signed file that isn't a package at all" 5 -- $(args "$d" "$NEW_PKG")
d="$T/same"; mkdir "$d"; cp "$PKGS/$OLD_PKG" "$d/"; sign "$d" "$KEY"
case_ "the version that is installed already" 6 -- $(args "$d" "$OLD_PKG")

d=$(fresh good)
case_ "the real update" 0 -- $(args "$d" "$NEW_PKG")
now=$(installed)
if [ "$now" = "$NEW" ]; then ok=$((ok + 1)); echo "right  the package manager says $NEW is installed"
else bad=$((bad + 1)); echo "WRONG  the package manager says $now is installed, wanted $NEW"; fi
left=$(find /var/tmp -maxdepth 1 -name 'dadsfam-update.*' | wc -l)
if [ "$left" = 0 ]; then ok=$((ok + 1)); echo "right  nothing left behind in /var/tmp"
else bad=$((bad + 1)); echo "WRONG  $left folders left behind in /var/tmp"; fi
d="$T/older"; mkdir "$d"; cp "$PKGS/$OLD_PKG" "$d/"; sign "$d" "$KEY"
case_ "going back to an older version" 6 -- $(args "$d" "$OLD_PKG")
case_ "the same update once more" 6 -- $(args "$(fresh again)" "$NEW_PKG")

# When dnf can't (it isn't there, or it fails, as without internet for its lists), rpm installs the update by itself.
# rpm 6 (Fedora 45) asks for an OpenPGP signature by default, which DadsFam's packages don't carry (DadsFam's own
# signature was checked instead), so the helper tells it not to ask for that; rpm still checks the package's digests.
if [ "$kind" = rpm ]; then
  dnf_at=$(command -v dnf || true)
  back() { rpm -U --oldpackage --nosignature --quiet "$PKGS/$OLD_PKG" >/dev/null 2>&1; [ "$(installed)" = "$OLD" ]; }
  ours() { if [ "$(installed)" = "$1" ]; then ok=$((ok + 1)); echo "right  the package manager says $1 is installed"
           else bad=$((bad + 1)); echo "WRONG  the package manager says $(installed) is installed, wanted $1"; fi; }
  echo "rpm on its own: $(rpm --version), signatures asked for: $(rpm --eval %_pkgverify_level)"
  if [ -n "$dnf_at" ] && back; then
    mv "$dnf_at" "$dnf_at.away"
    case_ "without dnf, rpm installs it by itself" 0 -- $(args "$(fresh nodnf)" "$NEW_PKG")
    mv "$dnf_at.away" "$dnf_at"
    ours "$NEW"
    back
    cp -P "$dnf_at" "$T/dnf.real"; rm -f "$dnf_at"; printf '#!/bin/sh\necho "Failed to download metadata (no internet)" >&2\nexit 1\n' > "$dnf_at"; chmod 755 "$dnf_at"
    case_ "when dnf fails, rpm installs it by itself" 0 -- $(args "$(fresh dnffails)" "$NEW_PKG")
    rm -f "$dnf_at"; cp -P "$T/dnf.real" "$dnf_at"
    ours "$NEW"
    back
    # a package that is damaged inside, with a checksum list made for it and signed: rpm's own digests still refuse it
    d="$T/damaged"; mkdir "$d"; cp "$PKGS/$NEW_PKG" "$d/"; size=$(stat -c %s "$d/$NEW_PKG")
    printf 'x' | dd of="$d/$NEW_PKG" bs=1 seek=$((size - 5000)) conv=notrunc status=none; sign "$d" "$KEY"
    mv "$dnf_at" "$dnf_at.away"
    case_ "a package damaged inside is still refused by rpm's own digests" 7 -- $(args "$d" "$NEW_PKG")
    mv "$dnf_at.away" "$dnf_at"
    ours "$OLD"
  else
    bad=$((bad + 1)); echo "WRONG  dnf isn't here, or $OLD couldn't be put back, so rpm on its own wasn't tried"
  fi
fi

echo "$ok right, $bad wrong"
[ "$bad" = 0 ]
