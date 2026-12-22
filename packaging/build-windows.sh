#!/bin/bash
# Builds the Windows installer:  packaging/build-windows.sh OUTDIR [WORK]
# Needs: mingw-w64 (x86_64), makensis, python3, rsvg-convert, ImageMagick.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
work="${2:-$here/build/windows}"; mkdir -p "$work"; work="$(cd "$work" && pwd)"
version="$(cat "$here/VERSION")"
export PYTHONDONTWRITEBYTECODE=1
stage="$work/stage"; rm -rf "${stage:?}"; mkdir -p "$stage"
CC=x86_64-w64-mingw32-gcc RC=x86_64-w64-mingw32-windres

cd "$here"
python3 tools/make_brand.py "$work/brand" >/dev/null
python3 tools/build_layer.py "$stage/layer" --pictures "$work/brand" >/dev/null
# only what Windows needs
find "$stage/layer/icons" -name '*.png' -delete
mkdir -p "$stage/layer/tiles"
cp "$work"/brand/windows/tiles/*.png "$stage/layer/tiles/"
for kind in engine private; do
  png="VisualElements"; [ "$kind" = engine ] || png="PrivateBrowsing"
  cat > "$stage/layer/tiles/$kind.xml" <<X
<Application xmlns:xsi='http://www.w3.org/2001/XMLSchema-instance'>
  <VisualElements ShowNameOnSquare150x150Logo='on' Square150x150Logo='browser\\VisualElements\\${png}_150.png'
      Square70x70Logo='browser\\VisualElements\\${png}_70.png' ForegroundText='light' BackgroundColor='#0d1c40'/>
</Application>
X
done
# the engine's own "is it the main browser?" reporter doesn't run
python3 - "$stage/layer/policies.json" <<'P'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
d["policies"]["DisableDefaultBrowserAgent"] = True
json.dump(d, open(p, "w", encoding="utf-8", newline="\n"), indent=2, ensure_ascii=False)
P
cat NOTICE.txt <(echo; echo) LICENSE | sed 's/$/\r/' > "$stage/LICENSE.txt"

mkdir -p "$work/obj"
cp "$work/brand/windows/app.ico" "$work/brand/windows/document.ico" packaging/mozilla-key.asc "$work/obj/"
sed "s/@VERSION@/$version/" windows/app.manifest > "$work/obj/app.manifest"
"$RC" -O coff -I "$work/obj" "-DDFB_NUMBERS=${version//./,}" "-DDFB_TEXT=\\\"$version\\\"" windows/app.rc "$work/obj/app.o"
flags=(-std=gnu11 -O2 -Wall -Wextra -municode -mwindows -static -s "-DDFB_VERSION=\"$version\""
       -Wl,--dynamicbase -Wl,--nxcompat -Wl,--high-entropy-va)
libs=(-lwinhttp -lbcrypt -lwintrust -lcrypt32 -lshlwapi -lcomctl32 -ldwmapi -lole32 -luuid -lshell32 -lgdi32 -ladvapi32)
"$CC" "${flags[@]}" -o "$stage/DadsFam Browser.exe" windows/{launcher,window,shell,update,net,pgp,win}.c src/{brand,omni,os}.c "$work/obj/app.o" "${libs[@]}"
makensis -V2 "-DVERSION=$version" "-DSTAGE=$stage" "-DPICTURES=$work/brand/windows" "-DOUTFILE=$out/DadsFam-Browser-Setup-$version.exe" windows/dadsfam-browser.nsi
ls -l "$out/DadsFam-Browser-Setup-$version.exe"
