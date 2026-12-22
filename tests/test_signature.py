#!/usr/bin/env python3
"""The Windows updater's own check of Mozilla's signature, against gpg's answers and against everything an attacker might try.

    tests/test_signature.py RELEASES [WINE-EXE]

RELEASES: a folder for every version with Mozilla's untouched KEY, SHA512SUMS and SHA512SUMS.asc.
DFB_WITHDRAWN: the same for a release signed with a signing key that Mozilla has withdrawn since (Firefox 153.0, signed
with 5ECB6497C1A20256), to try that our own copy of Mozilla's key (packaging/mozilla-key.asc) keeps it withdrawn.
WINE-EXE: the same program built for Windows; then the real files are checked with Windows' cryptography (in Wine) as well.
Needs: gcc, openssl-devel, gpg.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

REL = os.path.abspath(sys.argv[1])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIN = "14F26682D0916CDD81E37B6D61B7B526D98F0353"
T = tempfile.mkdtemp(prefix="dfb-sig-")
os.environ["GNUPGHOME"] = T + "/gnupg"
os.environ["ASAN_OPTIONS"] = "exitcode=99"                             # so that a memory fault never looks like a plain "no"
os.environ["UBSAN_OPTIONS"] = "exitcode=99"
os.mkdir(T + "/gnupg", 0o700)
NOW = int(time.time())
good = bad = 0


def sh(*a, **k):
    return subprocess.run([str(x) for x in a], check=k.pop("check", True), stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)


def gpg(*a, at=None, **k):
    faked = ["--faked-system-time", f"{at}!"] if at else []
    return sh("gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", "", *faked, *a, **k)


def put(name, data):
    p = os.path.join(T, name)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    return p


def ask(key, sig, data, pin=PIN, now=NOW, prog=None):
    r = subprocess.run([*(prog or [T + "/signature"]), key, sig, data, pin, str(now)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.returncode, r.stdout.strip()


def expect(what, want, *a, **k):
    global good, bad
    code, words = ask(*a, **k)
    ok = code == (0 if want else 1)
    good, bad = good + ok, bad + (not ok)
    print(("  ok    " if ok else "  WRONG ") + what + f"   [{words.splitlines()[-1] if words else code}]")


def flip(path, name, at):
    d = bytearray(open(path, "rb").read())
    d[at] ^= 1
    return put(name, bytes(d))


def packets(data):
    """(tag, whole packet) of every packet in a key file."""
    i = 0
    while i < len(data):
        start, c = i, data[i]
        i += 1
        if c & 0x40:
            tag, a = c & 63, data[i]
            i += 1
            if a < 192: n = a
            elif a < 224: n = ((a - 192) << 8) + data[i] + 192; i += 1
            else: n = int.from_bytes(data[i:i + 4], "big"); i += 4
        else:
            tag, w = c >> 2 & 15, 1 << (c & 3)
            n = int.from_bytes(data[i:i + w], "big")
            i += w
        i += n
        yield tag, data[start:i]


def new_key(name, at=None, kind="rsa3072", use="sign", expire="never"):
    gpg("--quick-gen-key", f"{name} <{name.lower().replace(' ', '.')}@example.org>", kind, use, expire, at=at)
    out = sh("gpg", "--batch", "--with-colons", "--list-keys", "=" + f"{name} <{name.lower().replace(' ', '.')}@example.org>").stdout.decode()
    return re.findall(r"^fpr:+([0-9A-F]{40}):", out, re.M)


def export(fpr, name):
    return put(name, gpg("--armor", "--export", fpr).stdout)


def sign(fpr, data, name, *more, at=None):
    p = os.path.join(T, name)
    gpg("--armor", "--detach-sign", "--local-user", fpr + "!", *more, "-o", p, data, at=at)
    return p


try:
    sh("gcc", "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Wno-unused-function", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-o", T + "/signature",
       ROOT + "/tests/signature.c", ROOT + "/windows/pgp.c", ROOT + "/src/os.c", "-lcrypto")
    for v in sorted(os.listdir(REL)):
        k, s, d = (os.path.join(REL, v, n) for n in ("KEY", "SHA512SUMS.asc", "SHA512SUMS"))
        print("Mozilla", v)
        expect("the real list", True, k, s, d)
        expect("one bit of the list changed", False, k, s, flip(d, "d1", 1000))
        expect("the last bit of the list changed", False, k, s, flip(d, "d1", -1))
        expect("one byte added to the list", False, k, s, put("d2", open(d, "rb").read() + b"\n"))
        expect("another list", False, k, s, put("d3", b"0" * 128 + b"  win64/en-GB/Firefox Setup 1.0.exe\n"))
        expect("another pinned key", False, k, s, d, pin="0" * 40)
        expect("in the year 2100, when the key is long past its date", False, k, s, d, now=4102444800)
        expect("in the year 2001, before there was a key", False, k, s, d, now=1_000_000_000)
        expect("no signature", False, k, put("empty", b""), d)
        expect("no key", False, put("empty", b""), s, d)
        expect("the key file as signature", False, k, k, d)

    print("a signing key that Mozilla has withdrawn")
    ours = ROOT + "/packaging/mozilla-key.asc"
    cat = lambda name, *files: put(name, b"\n".join(open(f, "rb").read() for f in files))
    expect("our own copy of Mozilla's key is the pinned key, and the newest list is signed with it", True, ours, s, d)
    if os.environ.get("DFB_WITHDRAWN"):
        wk, ws, wd = (os.path.join(os.environ["DFB_WITHDRAWN"], n) for n in ("KEY", "SHA512SUMS.asc", "SHA512SUMS"))
        expect("(Firefox 153's list with the key file of its day, which doesn't say yet that its signing key was withdrawn)", True, wk, ws, wd)
        expect("the same with our copy of Mozilla's key in front: withdrawn", False, cat("w1", ours, wk), ws, wd)
        expect("and with our copy after it", False, cat("w2", wk, ours), ws, wd)
        expect("no copy can take the withdrawal back", False, cat("w3", ours, wk, wk), ws, wd)
        expect("the newest list, with our copy in front of the key file that came with it", True, cat("w4", ours, k), s, d)
        expect("a signing key newer than our copy still counts, from the key file that came with the list", True, cat("w5", wk, k), s, d)
    else:
        bad += 1
        print("  WRONG no release signed with a withdrawn key was given (DFB_WITHDRAWN)")

    print("more than one signature on the list")
    # A good signature of somebody else's next to a withdrawn signing key's must never make the list Mozilla's (the Linux
    # updater had that hole: tests/test_updater.py). Each signature is judged on its own here: made by a key of the pinned
    # main key that still counts, or it doesn't count at all. Mozilla's lists carry one block; of more blocks the first is read.
    mal = new_key("Mallory")[0]
    mk = export(mal, "m.key")
    if os.environ.get("DFB_WITHDRAWN"):
        msig = sign(mal, wd, "m-w.sig")
        for where, both in (("after it", (ws, msig)), ("in front of it", (msig, ws))):
            for day, key in (("the key file of its day", wk), ("today's key file", k)):
                expect(f"Firefox 153's list with somebody else's good signature {where}, their key added to {day}", False,
                       cat("x.key", ours, key, mk), cat("x.sig", *both), wd)
    # made here: P signs with A (withdrawn afterwards as stolen: our copy of P's key says so, the key file of A's day
    # doesn't), with B, and with C, newer than our copy, which only the newest key file has
    p = new_key("Test Releases", use="cert")[0]
    for _ in "AB":
        gpg("--quick-add-key", p, "rsa3072", "sign", "never")
    fp = lambda: re.findall(r"^fpr:+([0-9A-F]{40}):", sh("gpg", "--batch", "--with-colons", "--list-keys", p).stdout.decode(), re.M)
    sa, sb = fp()[1:3]
    lst = put("list", open(d, "rb").read())
    sA, sB, sM = sign(sa, lst, "sA.sig"), sign(sb, lst, "sB.sig"), sign(mal, lst, "sM.sig")
    sAB = sign(sa, lst, "sAB.sig", "--local-user", sb + "!")
    sAM = sign(sa, lst, "sAM.sig", "--local-user", mal + "!")
    old = export(p, "p-old.key")
    sh("gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", "", "--command-fd", "0", "--no-tty", "--edit-key", p,
       input=b"key 1\nrevkey\ny\n1\nstolen\n\ny\nsave\n", check=False)
    mine = export(p, "p-ours.key")
    sMB = sign(mal, lst, "sMB.sig", "--local-user", sb + "!")
    gpg("--quick-add-key", p, "rsa3072", "sign", "never")
    sC = sign(fp()[3], lst, "sC.sig")
    new = export(p, "p-new.key")
    expect("(A's signature is good where nobody knows that A was withdrawn)", True, cat("y0", old, old), sA, lst, pin=p)
    for what, want, sg, files in [
        ("the withdrawn A alone, with the key file of its day", False, sA, (old,)),
        ("A, then somebody else's good signature, with the key file of A's day and their key", False, cat("y1", sA, sM), (old, mk)),
        ("the same with the newest key file", False, cat("y1", sA, sM), (new, mk)),
        ("somebody else's good signature, then A, with the key file of A's day", False, cat("y2", sM, sA), (old, mk)),
        ("the same with the newest key file", False, cat("y2", sM, sA), (new, mk)),
        ("A and somebody else's in one signature block", False, sAM, (new, mk)),
        ("somebody else's good signature alone", False, sM, (new, mk)),
        ("B, a signing key that still counts", True, sB, (old,)),
        ("C, newer than our copy, from the newest key file", True, sC, (new,)),
        ("C without the key file that has it", False, sC, (old,)),
        ("B, then A", True, cat("y3", sB, sA), (new,)),
        ("A and B in one signature block", True, sAB, (new,)),
        ("somebody else's and B in one signature block", True, sMB, (new, mk)),
    ]:
        expect(what, want, cat("y.key", mine, *files), sg, lst, pin=p)

    print("somebody else")
    moz_raw = sh("gpg", "--dearmor", input=open(k, "rb").read()).stdout
    evil, evil_sub = new_key("Mozilla Software Releases")[0], None
    gpg("--quick-add-key", evil, "rsa3072", "sign", "never")
    evil_sub = re.findall(r"^fpr:+([0-9A-F]{40}):", sh("gpg", "--batch", "--with-colons", "--list-keys", evil).stdout.decode(), re.M)[1]
    fake = put("fake", b"not from Mozilla\n")
    ek = export(evil, "evil.key")
    es, ess = sign(evil, fake, "evil.sig"), sign(evil_sub, fake, "evil-sub.sig")
    expect("a key with Mozilla's name", False, ek, es, fake)
    expect("Mozilla's own key next to it", False, put("both1", open(k, "rb").read() + open(ek, "rb").read()), es, fake)
    expect("and the other way round", False, put("both2", open(ek, "rb").read() + open(k, "rb").read()), es, fake)
    expect("but Mozilla's own signature still counts then", True, put("both2", open(ek, "rb").read() + open(k, "rb").read()), s, d)
    parts = list(packets(gpg("--export", evil).stdout))
    at = next(i for i, (t, _) in enumerate(parts) if t == 14)
    stolen = b"".join(p for _, p in parts[at:])                        # their signing key and the signature that vouches for it
    expect("their signing key put inside Mozilla's key", False, put("graft", sh("gpg", "--enarmor", input=moz_raw + stolen).stdout.replace(b"ARMORED FILE", b"PUBLIC KEY BLOCK")), ess, fake)
    first = next(p for t, p in packets(moz_raw) if t == 6)
    expect("Mozilla's key packet with their signatures", False, put("graft2", sh("gpg", "--enarmor", input=first + b"".join(p for _, p in parts[1:])).stdout.replace(b"ARMORED FILE", b"PUBLIC KEY BLOCK")), es, fake)
    print("   (the same two with their own pin, to be sure that the files are right)")
    expect("their key with their pin", True, ek, es, fake, pin=evil)
    expect("their signing key with their pin", True, ek, ess, fake, pin=evil)

    print("keys that don't count any more")
    year = 365 * 86400
    past = NOW - 3 * year
    a = new_key("Expiring Subkey", at=past)[0]
    gpg("--quick-add-key", a, "rsa3072", "sign", "1y", at=past)
    sub = re.findall(r"^fpr:+([0-9A-F]{40}):", sh("gpg", "--batch", "--with-colons", "--list-keys", a).stdout.decode(), re.M)[1]
    ak, asg = export(a, "a.key"), sign(sub, fake, "a.sig", at=past + 86400)
    expect("a signing key past its date", False, ak, asg, fake, pin=a)
    expect("the same on a day when it was fine", True, ak, asg, fake, pin=a, now=past + 2 * 86400)
    b = new_key("Expiring Primary", at=past, expire="1y")[0]
    bk, bs = export(b, "b.key"), sign(b, fake, "b.sig", at=past + 86400)
    expect("a main key past its date", False, bk, bs, fake, pin=b)
    expect("the same on a day when it was fine", True, bk, bs, fake, pin=b, now=past + 2 * 86400)
    c = new_key("Revoked")[0]
    cs = sign(c, fake, "c.sig")
    rev = open(f"{T}/gnupg/openpgp-revocs.d/{c}.rev").read().replace(":-----BEGIN", "-----BEGIN")
    sh("gpg", "--batch", "--yes", "--import", input=rev.encode())
    expect("a main key that was withdrawn", False, export(c, "c.key"), cs, fake, pin=c)
    e = new_key("Revoked Subkey")[0]
    gpg("--quick-add-key", e, "rsa3072", "sign", "never")
    esub = re.findall(r"^fpr:+([0-9A-F]{40}):", sh("gpg", "--batch", "--with-colons", "--list-keys", e).stdout.decode(), re.M)[1]
    ess2 = sign(esub, fake, "e.sig")
    expect("a signing key", True, export(e, "e.key"), ess2, fake, pin=e)
    sh("gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", "", "--command-fd", "0", "--no-tty", "--edit-key", e,
       input=b"key 1\nrevkey\ny\n0\n\ny\nsave\n", check=False)
    expect("the same one after it was withdrawn", False, export(e, "e2.key"), ess2, fake, pin=e)
    f = new_key("Old Hash")[0]
    fk = export(f, "f.key")
    weak = sign(f, fake, "f.sig", "--digest-algo", "SHA1", "--allow-weak-digest-algos")
    expect("a signature with SHA-1", False, fk, weak, fake, pin=f)
    for h in ("SHA256", "SHA384", "SHA512"):
        expect("a signature with " + h, True, fk, sign(f, fake, "f2.sig", "--digest-algo", h), fake, pin=f)
    expect("a signature that has run out", False, fk, sign(f, fake, "f3.sig", "--default-sig-expire", "1d", at=int(time.time()) + 5), fake, pin=f, now=NOW + 3 * 86400)
    g = new_key("Curve", kind="ed25519")[0]
    expect("a kind of key that isn't RSA", False, export(g, "g.key"), sign(g, fake, "g.sig"), fake, pin=g)

    print("damaged files")
    for key, sig, pin, n in ((k, s, PIN, 4000), (ek, ess, evil, 6000), (export(e, "e3.key"), ess2, e, 6000)):
        r = subprocess.run([T + "/signature", key, sig, fake, pin, str(NOW), "fuzz", str(n)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        ok = r.returncode == 0
        good, bad = good + ok, bad + (not ok)
        print(("  ok    " if ok else "  WRONG ") + f"{n} damaged copies: nothing fell over ({r.stdout.strip()[-300:]} still counted as signed)")
    if len(sys.argv) > 2:
        print("with Windows' own cryptography (Wine)")
        wine = ["wine", sys.argv[2]]
        z = lambda p: "Z:" + p.replace("/", "\\")
        withdrawn = [("a signing key Mozilla has withdrawn", False, cat("w1", ours, wk), ws, wd, PIN),
                     ("the newest list with our copy in front", True, cat("w4", ours, k), s, d, PIN),
                     ("Firefox 153's list with somebody else's good signature after it", False, cat("x.key", ours, wk, mk), cat("x.sig", ws, msig), wd, PIN)
                     ] if os.environ.get("DFB_WITHDRAWN") else []
        withdrawn += [("a withdrawn signing key's signature, then somebody else's good one", False, cat("y.key", mine, new, mk), cat("y1", sA, sM), lst, p),
                      ("a withdrawn signing key's and a good one's in one signature block", True, cat("y.key", mine, new), sAB, lst, p)]
        for what, want, kk, ss, dd, pin in (("the real list", True, k, s, d, PIN), ("one bit changed", False, k, s, flip(d, "d1", 1000), PIN), ("somebody else's", False, ek, es, fake, PIN),
                                            ("their signing key with their pin", True, ek, ess, fake, evil), ("a signing key past its date", False, ak, asg, fake, a), ("SHA-1", False, fk, weak, fake, f),
                                            *withdrawn):
            expect(what, want, z(kk), z(ss), z(dd), pin=pin, prog=wine)
finally:
    subprocess.run(["gpgconf", "--kill", "all"], stderr=subprocess.DEVNULL)
    shutil.rmtree(T, ignore_errors=True)
print(f"\n{good} fine, {bad} wrong")
sys.exit(bool(bad))
