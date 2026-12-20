#!/usr/bin/env python3
"""dfb-engine on broken and hostile files, under the memory checker.

    tests/test_engine_tool.py ENGINE ARCHIVE BRAND

ENGINE: an untouched engine folder. ARCHIVE: the firefox-VERSION.tar.xz it came from. BRAND: the layer's brand folder, as
tools/build_layer.py makes it. Nothing in them is changed. Needs: gcc with libasan and libubsan, tar, xz.
"""
import filecmp
import io
import os
import random
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib

ENGINE, ARCHIVE, BRAND = (os.path.abspath(a) for a in sys.argv[1:4])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="dfb-tool-")
TOOL = T + "/tool"
os.environ["ASAN_OPTIONS"] = "exitcode=99"
os.environ["UBSAN_OPTIONS"] = "exitcode=99"
random.seed(7)
good, wrong = 0, []


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


def tool(*a, **k):
    return subprocess.run([TOOL, *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **k)


def entry(name, data=b"", **more):
    i = tarfile.TarInfo(name)
    i.size = len(data)
    i.mode = 0o644
    for k, v in more.items():
        setattr(i, k, v)
    return i, data


def tar(*entries, form=tarfile.GNU_FORMAT):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w", format=form) as t:
        for i, d in entries:
            t.addfile(i, io.BytesIO(d))
    return b.getvalue()


def resum(h):
    h = bytearray(h)
    h[148:156] = b" " * 8
    h[148:156] = b"%06o\0 " % sum(h)
    return bytes(h)


def unpack(data):
    """(exit code, everything that is now in the folder or beside it)"""
    base = tempfile.mkdtemp(dir=T)
    os.mkdir(base + "/in")
    r = tool("untar", base + "/in", input=data)
    found = sorted(os.path.relpath(os.path.join(d, n), base) for d, ds, fs in os.walk(base) for n in ds + fs)
    r.found = [f for f in found if f != "in"]
    r.base = base
    return r


def omni(files, comment=b"", front=True):
    """A small archive in the engine's own order: the list first, then a spare end record, then the files."""
    list_size = sum(46 + len(n) for n, _ in files)
    at, where = 4 + list_size + 22, []
    for n, d in files:
        where.append(at)
        at += 30 + len(n) + len(d)
    lst = b"".join(struct.pack("<I6H3I5H2I", 0x02014b50, 20, 20, 0, 0, 0, 0x21, zlib.crc32(d), len(d), len(d), len(n), 0, 0, 0, 0, 0, w) + n for (n, d), w in zip(files, where))
    end = struct.pack("<I4H2IH", 0x06054b50, 0, 0, len(files), len(files), list_size, 4, len(comment)) + comment
    body = b"".join(struct.pack("<I5H3I2H", 0x04034b50, 20, 0, 0, 0, 0x21, zlib.crc32(d), len(d), len(d), len(n), 0) + n + d for n, d in files)
    return struct.pack("<I", at if front else 0) + lst + end[:22] + body + end


try:
    subprocess.run(["gcc", "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", '-DDFB_VERSION="test"',
                    "-o", TOOL, *(f"{ROOT}/src/{n}.c" for n in ("engine-tool", "brand", "omni", "os", "untar")), "-lm"], check=True)

    print("the real archive")
    os.makedirs(T + "/ours")
    os.makedirs(T + "/tars")
    x = subprocess.Popen(["xz", "-dc", ARCHIVE], stdout=subprocess.PIPE)
    r = tool("untar", T + "/ours", stdin=x.stdout)
    ok("is unpacked", r.returncode == 0 and x.wait() == 0, r.stdout[-400:])
    subprocess.run(["tar", "-xJf", ARCHIVE, "-C", T + "/tars", "--no-same-owner"], check=True)
    names = lambda top: sorted(os.path.relpath(os.path.join(d, n), top) for d, ds, fs in os.walk(top) for n in ds + fs)
    a, b = names(T + "/ours"), names(T + "/tars")
    ok("the same files as tar makes", a == b and all(os.path.isdir(f"{T}/ours/{n}") or filecmp.cmp(f"{T}/ours/{n}", f"{T}/tars/{n}", False) for n in a))
    ok("the same ones can be run", all((os.stat(f"{T}/ours/{n}").st_mode & 0o111) == (os.stat(f"{T}/tars/{n}").st_mode & 0o111) for n in a if os.path.isfile(f"{T}/ours/{n}")))
    shutil.rmtree(T + "/tars")

    print("archives that want to do harm")
    fine = tar(entry("a/b", b"hello"), entry("a/c", b"x" * 700))
    r = unpack(fine)
    ok("(a good small one works)", r.returncode == 0 and r.found == ["in/a", "in/a/b", "in/a/c"], (r.returncode, r.found))
    for what, data in {
        "a name that leads out": tar(entry("../out", b"x")),
        "a name that leads out in the middle": tar(entry("a/../../out", b"x")),
        "a name from the root": tar(entry(T + "/out", b"x")),
        "a link, and a file through it": tar(entry("l", type=tarfile.SYMTYPE, linkname="/" + T), entry("l/out", b"x")),
        "a hard link": tar(entry("a", b"x"), entry("h", type=tarfile.LNKTYPE, linkname="../../tool")),
        "a device": tar(entry("d", type=tarfile.CHRTYPE, devmajor=1, devminor=3)),
        "a pipe": tar(entry("p", type=tarfile.FIFOTYPE)),
        "the same name twice": tar(entry("a", b"x"), entry("a", b"y")),
        "a file where a folder is": tar(entry("a/b", b"x"), entry("a", b"y")),
        "a folder where a file is": tar(entry("a", b"x"), entry("a/b", b"y")),
        "extra headers of another kind": tar(entry("ö" * 120, b"x"), form=tarfile.PAX_FORMAT),
        "an empty name": tar(entry("a", b"x")).replace(b"a" + b"\0" * 99, b"\0" * 100, 1),
        "two dots as the name": tar(entry("..", b"x")),
    }.items():
        r = unpack(data)
        ok(what + " is refused", r.returncode == 1 and not [f for f in r.found if not f.startswith("in/")] and not os.path.exists(T + "/out") and not [f for f in r.found if os.path.islink(f"{r.base}/{f}")],
           (r.returncode, r.found, r.stdout[-200:]))
    for what, field in {"a size below zero": b"-0000000001\0", "a size in another notation": b"\x80" + b"\0" * 10 + b"\x05", "a size of 8 GB": b"77777777777\0", "a size that isn't a number": b"9z\0\0\0\0\0\0\0\0\0\0"}.items():
        h = bytearray(fine)
        h[124:136] = field
        r = unpack(resum(h[:512]) + bytes(h[512:]))
        ok(what + " is refused", r.returncode == 1, (r.returncode, r.stdout[-200:]))
    long = tar(entry("d/" + "n" * 200, b"x"))
    r = unpack(long)
    ok("a long name works", r.returncode == 0 and "in/d/" + "n" * 200 in r.found, r.stdout)
    h = bytearray(long)
    h[124:136] = b"00000020000\0"
    ok("a name of 8 KB is refused", unpack(resum(h[:512]) + bytes(h[512:])).returncode == 1)
    r = unpack(tar(entry("run", b"x", mode=0o6777)))
    ok("no file gets somebody else's rights", r.returncode == 0 and os.stat(r.base + "/in/run").st_mode & 0o7777 == 0o755)
    ok("a cut-off one is noticed", all(unpack(fine[:n]).returncode == 1 for n in (0, 100, 512, 600, 1024, 1536, 2048, 2600, 3000)))
    ok("so is one changed bit in a header", all(unpack(fine[:i] + bytes([fine[i] ^ 4]) + fine[i + 1:]).returncode == 1 for i in random.sample(range(0, 512), 25)))
    codes = {}
    for _ in range(1500):
        d = bytearray(fine)
        for _ in range(random.randint(1, 4)):
            d[random.randrange(2560)] = random.randrange(256)
        for at in (0, 1024):
            if random.random() < .8:
                d[at:at + 512] = resum(d[at:at + 512])
        r = unpack(bytes(d))
        codes[r.returncode] = codes.get(r.returncode, 0) + 1
        if [f for f in r.found if not f.startswith("in/")]:
            codes["out"] = 1
        shutil.rmtree(r.base)
    ok("1500 damaged ones: nothing falls over, nothing gets out", set(codes) <= {0, 1}, codes)

    print("omni.ja")
    sizes = {n: os.path.getsize(f"{ENGINE}/{n}") for n in ("omni.ja", "browser/omni.ja")}

    def engine(one=None, two=None):
        e = tempfile.mkdtemp(dir=T)
        os.mkdir(e + "/browser")
        for n, d in (("omni.ja", one), ("browser/omni.ja", two)):
            if d is None:
                shutil.copyfile(f"{ENGINE}/{n}", f"{e}/{n}")
            else:
                open(f"{e}/{n}", "wb").write(d)
        return e

    read = lambda e: [open(f"{e}/{n}", "rb").read() for n in sizes]
    real = engine()
    r = tool("brand", real, BRAND)
    ok("the real ones are changed", r.returncode == 0 and b"changed" in r.stdout, (r.returncode, r.stdout[-400:]))
    r = tool("check", real)
    ok("and can be read back", r.returncode == 0 and r.stdout.count(b"quick start") == 2, r.stdout)
    once = read(real)
    r = tool("brand", real, BRAND)
    ok("doing it twice changes nothing more", r.returncode == 0 and read(real) == once, r.stdout[-300:])
    cut = engine(one=read(ENGINE)[0][:-100_000])
    was = read(cut)
    r = tool("brand", cut, BRAND)
    ok("a cut-off one is refused, and neither file is touched", r.returncode == 1 and read(cut) == was and sorted(os.listdir(cut)) == ["browser", "omni.ja"], r.stdout[-300:])
    d = bytearray(read(ENGINE)[1])
    d[len(d) // 2] ^= 1
    flip = engine(two=bytes(d))
    was = read(flip)
    r = tool("brand", flip, BRAND)
    ok("so is one with a changed bit", r.returncode == 1 and read(flip) == was and b"damaged" in r.stdout, r.stdout[-300:])
    ok("a folder without them is refused", tool("brand", T + "/ours/nothing", BRAND).returncode == 1)
    for e in (real, cut, flip):
        shutil.rmtree(e)
    # a small one with names our tables know, so that replacing and drawing is tried as well
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="context-fill"><path d="M1 1h9v9z"/></svg>'
    small = [(b"chrome/en-US/locale/branding/brand.ftl", b"-brand-short-name = Nightly\n"), (b"chrome/toolkit/skin/classic/global/icons/close.svg", svg),
             (b"chrome/browser/skin/classic/browser/bookmark.svg", svg.replace(b"16", b"24")), (b"chrome/browser/content/branding/icon64.png", b"\x89PNG old"), (b"modules/empty.mjs", b""),
             (b"chrome/browser/content/browser/built_in_addons/x.svg", b"<svg"), (b"defaults/preferences/other.js", b"pref('a', 1);\n" * 40)]
    for what, data in {"an ordinary zip's order": omni(small, front=False), "with a comment": omni(small, b"hello")}.items():
        e = engine(data, data)
        r = tool("brand", e, BRAND)
        ok(f"{what} works too", r.returncode == 0 and tool("check", e).returncode == 0, r.stdout[-300:])
        shutil.rmtree(e)
    base = omni(small)
    codes = {}
    for k in range(2500):
        d = bytearray(base)
        for _ in range(random.randint(1, 5)):
            at = random.choice((0, 4, len(d) - 22)) + random.randrange(22) if random.random() < .6 else random.randrange(len(d))
            d[min(at, len(d) - 1)] = random.choice((0, 1, 0x7f, 0x80, 0xff, random.randrange(256)))
        if random.random() < .1:
            d = d[:random.randrange(len(d))]
        e = engine(bytes(d), base)
        was = read(e)
        r = tool("brand", e, BRAND)
        key = r.returncode
        if key == 1 and read(e) != was:
            key = "refused but changed"
        if key == 0 and tool("check", e).returncode:
            key = "done but broken"
        codes[key] = codes.get(key, 0) + 1
        if r.returncode not in (0, 1):
            print(r.stdout.decode(errors="replace")[:1500])
            break
        shutil.rmtree(e)
    ok("2500 damaged ones: done properly or refused and untouched", set(codes) <= {0, 1}, codes)

    print("damaged tables of ours")
    tables = {n: open(f"{BRAND}/{n}", "rb").read() for n in ("files.map", "icons.map", "text.map")}
    codes = {}
    for k in range(400):
        b = tempfile.mkdtemp(dir=T)
        for n in os.listdir(BRAND):
            if n not in tables:
                os.symlink(f"{BRAND}/{n}", f"{b}/{n}")
        for n, d in tables.items():
            d = bytearray(d[:random.randrange(len(d))] if random.random() < .2 else d)
            for _ in range(random.randint(0, 30)):
                if d:
                    d[random.randrange(len(d))] = random.choice(b"\t\n*?/.-\0\xff" + bytes([random.randrange(256)]))
            open(f"{b}/{n}", "wb").write(d)
        e = engine(base, base)
        r = tool("brand", e, b)
        key = r.returncode if r.returncode or not tool("check", e).returncode else "broken"
        codes[key] = codes.get(key, 0) + 1
        shutil.rmtree(e)
        shutil.rmtree(b)
    ok("400 damaged sets: nothing falls over", set(codes) <= {0, 1}, codes)

    print("swapping")
    for n in "ab":
        os.mkdir(f"{T}/{n}")
        open(f"{T}/{n}/{n}", "w").close()
    ok("two folders swap places", tool("exchange", T + "/a", T + "/b").returncode == 0 and os.listdir(T + "/a") == ["b"] and os.listdir(T + "/b") == ["a"])
    ok("a missing one is refused, and the other stays", tool("exchange", T + "/a", T + "/none").returncode == 1 and os.listdir(T + "/a") == ["b"])
    ok("a wrong command is refused", tool("bran", "x").returncode == 2)
finally:
    shutil.rmtree(T, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong" + "".join(f"\n  - {w}" for w in wrong))
sys.exit(bool(wrong))
