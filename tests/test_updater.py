#!/usr/bin/env python3
"""Tries the Linux updater on everything that can go wrong, against a web server of its own.

    tests/test_updater.py RELEASES LAYER TOOL

RELEASES holds Mozilla's untouched files in a folder for each of two versions (KEY, SHA512SUMS, SHA512SUMS.asc and
firefox-VERSION.tar.xz), so the real signature and checksums are checked. DFB_WITHDRAWN: a folder with Mozilla's untouched
KEY, SHA512SUMS and SHA512SUMS.asc of a release signed with a signing key that Mozilla has withdrawn since (Firefox 153.0,
signed with 5ECB6497C1A20256). DFB_REAL: more folders of Mozilla's untouched KEY, SHA512SUMS and SHA512SUMS.asc (a colon
between them), whose signature the check must accept too. Run it as root in a container: the updater wants to be root, but
it only ever writes to a throwaway folder here.
"""
import http.server
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

REL, LAYER, TOOL = (os.path.abspath(a) for a in sys.argv[1:4])
HERE = os.path.dirname(os.path.abspath(__file__))
UPDATER = os.path.join(os.path.dirname(HERE), "linux", "update-engine")
MOZKEY = os.path.join(os.path.dirname(HERE), "packaging", "mozilla-key.asc")
WITHDRAWN = os.environ.get("DFB_WITHDRAWN", "")
TMP = tempfile.mkdtemp(prefix="dfb-updater-")
OLD, NEW = sorted((d for d in os.listdir(REL) if re.fullmatch(r"[\d.]+", d)), key=lambda v: [int(x) for x in v.split(".")])[-2:]
failed, passed, seen = [], 0, []
def blank():
    return {"version": OLD, "swap": {}, "cut": 0, "cuts": 1, "offline": False, "steps": 0, "plain": False, "broken": (), "norange": False,
            "busy": 0, "nolength": False, "slow": {}}


serve = blank()


class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        seen.append((self.command, self.path, self.headers.get("Range"), self.server is plain))
        if serve["offline"]:
            self.close_connection = True
            return
        if any(self.path.endswith(b) for b in serve["broken"]):      # a server that answers with an error
            self.send_error(500)
            return
        # serve["steps"]: every answer is sent on that many times first (/via1/..., /via2/...), the way download.mozilla.org
        # sends a download on to its CDN; serve["plain"]: the last step goes to an address without a secure connection
        m = re.fullmatch(r"/via(\d+)(/.*)", self.path)
        step, path = (int(m[1]), m[2]) if m else (0, self.path)
        if step < serve["steps"]:
            where = (PLAIN if serve["plain"] and step + 1 == serve["steps"] else SITE) + f"/via{step + 1}{path}"
            words = b"Found\n" if serve["nolength"] else b""        # a step on may say a size of its own
            self.send_response(302)
            self.send_header("Location", where)
            self.send_header("Content-Length", str(len(words)))
            self.end_headers()
            if not head:
                self.wfile.write(words)
            return
        if path == "/versions.json":
            data, size = json.dumps({"LATEST_FIREFOX_VERSION": serve["version"]}).encode(), None
        else:
            m = re.fullmatch(r"/rel/([\d.]+)/(?:linux-x86_64/en-GB/)?([\w.-]+)", path)
            p = m and (serve["swap"].get(m[2]) or os.path.join(REL, m[1], m[2]))
            if not p or not os.path.exists(p):
                self.send_error(404)
                return
            data, size = None, os.path.getsize(p)
        if data is not None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if not head:
                self.wfile.write(data)
            return
        if p.endswith(".xz") and not head and serve["busy"] and self.headers.get("Range"):
            serve["busy"] -= 1
            self.send_error(503)
            return
        start = 0
        if (r := self.headers.get("Range")) and not serve["norange"]:
            start = int(re.match(r"bytes=(\d+)-", r)[1])
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
        else:
            self.send_response(200)
        if not (head and serve["nolength"]):
            self.send_header("Content-Length", str(size - start))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        if head:
            return
        rate = serve["slow"].get(os.path.basename(p))           # bytes a second, for a slow line
        with open(p, "rb") as f:
            f.seek(start)
            left = size - start
            if serve["cut"] and p.endswith(".xz"):              # the line breaks off after so many bytes, serve["cuts"] times
                left = min(left, serve["cut"])
                serve["cuts"] -= 1
                if serve["cuts"] <= 0:
                    serve["cut"] = 0
                self.close_connection = True
            try:
                while left:
                    b = f.read(min(left, rate or 1 << 20))
                    self.wfile.write(b)
                    left -= len(b)
                    if rate:
                        self.wfile.flush()
                        time.sleep(1)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True


def ok(what, good, more=""):
    global passed
    print(("  ok    " if good else "  WRONG ") + what + (f"   [{more}]" if more and not good else ""))
    if good:
        passed += 1
    else:
        failed.append(what)


cert = os.path.join(TMP, "cert.pem")
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", TMP + "/key.pem", "-out", cert, "-days", "2",
                "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, stderr=subprocess.DEVNULL)
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(cert, TMP + "/key.pem")
server.socket = ctx.wrap_socket(server.socket, server_side=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
SITE = f"https://localhost:{server.server_address[1]}"
plain = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)          # the same files, without a secure connection
threading.Thread(target=plain.serve_forever, daemon=True).start()
PLAIN = f"http://localhost:{plain.server_address[1]}"

prefix = ""
checker = os.path.join(TMP, "checker")           # stands in for the start check; says what the file "answers" tells it
with open(checker, "w") as f:
    f.write('#!/bin/bash\nl=$(sed -n "s/^level=//p" "$1/dadsfam-layer"); v=$(sed -n "s/^Version=//p" "$1/application.ini" | head -1)\n'
            f'echo "$v $l" >> {TMP}/asked\nwhile read -r pv pl code; do [[ "$v" == $pv && "$l" == $pl ]] && exit "$code"; done < {TMP}/answers\nexit 0\n')
os.chmod(checker, 0o755)


def answers(*lines):
    open(TMP + "/answers", "w").write("".join(l + "\n" for l in lines))
    open(TMP + "/asked", "w").close()


def asked():
    return open(TMP + "/asked").read().split("\n")[:-1]


def fresh(name):
    global prefix
    prefix = os.path.join(TMP, name)
    os.makedirs(prefix)
    serve.update(blank())
    answers()
    print(name)


def run(*args, **env):
    seen.clear()
    e = dict(os.environ, DFB_PREFIX=prefix, DFB_LAYER=LAYER, DFB_TOOL=TOOL, DFB_CHECK=checker, DFB_RELEASES=SITE + "/rel",
             DFB_VERSIONS=SITE + "/versions.json", CURL_CA_BUNDLE=cert, DFB_MOZKEY=MOZKEY)
    e.update(env)
    r = subprocess.run([UPDATER, *args], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    r.log = r.stdout
    return r


def version():
    try:
        return re.search(r"^Version=(.*)$", open(prefix + "/engine/application.ini").read(), re.M)[1]
    except OSError:
        return None


def note(key, file="engine/dadsfam-layer"):
    m = re.search(rf"^{key}=(.*)$", open(os.path.join(prefix, file)).read(), re.M)
    return m and m[1]


def fetched(part):
    return [s for s in seen if part in s[1] and s[0] == "GET"]


def clean():
    left = [n for n in os.listdir(prefix) if n not in ("engine", "engines", "download", "status", ".update.lock")]
    hidden = [n for n in os.listdir(prefix + "/engines") if n.startswith(".")]
    return not left and not hidden


try:
    fresh("a first install")
    r = run()
    ok("the engine is in place", r.returncode == 0 and version() == OLD, r.log[-600:])
    ok("with the whole layer, checked", (note("level"), note("checked"), note("from")) == ("full", "yes", "mozilla"))
    ok("our name is in the engine", subprocess.run([TOOL, "check", prefix + "/engine"], stdout=subprocess.DEVNULL).returncode == 0
       and b"DadsFam Browser" in open(prefix + "/engine/browser/omni.ja", "rb").read())
    ok("the status says so", (note("state", "status"), note("engine", "status"), note("percent", "status")) == ("ok", OLD, "100"))
    ok("nothing was left lying around", clean(), os.listdir(prefix))
    ok("nobody else can write to it", not subprocess.run(["find", "-L", prefix + "/engine", "-perm", "/022", "!", "-type", "l"], stdout=subprocess.PIPE).stdout)
    r = run()
    ok("a second look changes nothing and downloads nothing", r.returncode == 0 and not fetched(".tar.xz") and "is the newest" in r.log, r.log)
    serve["version"] = "100.0"
    r = run()
    ok("an older version is never put over a newer one", r.returncode == 0 and version() == OLD and not fetched(".tar.xz"), r.log)
    serve["version"] = "162.0; rm -rf"
    ok("a strange version number is refused", run().returncode != 0 and version() == OLD)
    ok("and the status says Mozilla's answer couldn't be read", note("message", "status") == "Mozilla's answer couldn't be read. It is tried again by itself.",
       note("message", "status"))
    serve.update(version=OLD, broken=("/versions.json",))
    r = run()
    ok("Mozilla answering with an error is said as it is, not as no internet", r.returncode != 0 and version() == OLD
       and note("message", "status") == "Mozilla's server answered with an error. It is tried again by itself.", (note("message", "status"), r.log[-300:]))
    serve["broken"] = ()
    other = os.path.join(TMP, "other.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", TMP + "/other-key.pem", "-out", other, "-days", "2",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, stderr=subprocess.DEVNULL)
    r = run(CURL_CA_BUNDLE=other)
    ok("a secure connection that can't be checked says to look at the date and time", r.returncode != 0 and version() == OLD
       and "date and time" in note("message", "status"), (note("message", "status"), r.log[-300:]))

    print("an update")
    serve["version"] = NEW
    before = os.readlink(prefix + "/engine")
    stay = subprocess.Popen(["bash", "-c", f'exec -a "{prefix}/{before}/firefox" sleep 600'])
    time.sleep(0.3)
    r = run()
    ok("the new engine is in place", r.returncode == 0 and version() == NEW, r.log[-600:])
    ok("the folder of an open browser is still there", os.path.exists(os.path.join(prefix, before, "omni.ja")))
    stay.kill()
    stay.wait()
    run()
    ok("and goes away once it is closed", not os.path.exists(os.path.join(prefix, before)) and version() == NEW)

    fresh("what isn't Mozilla's is refused")
    run()
    serve["version"] = NEW
    was = os.readlink(prefix + "/engine")
    bad = os.path.join(TMP, "sums")
    open(bad, "w").write(open(f"{REL}/{NEW}/SHA512SUMS").read().replace("a", "b", 1))
    serve["swap"] = {"SHA512SUMS": bad}
    r = run()
    ok("a changed checksum list", r.returncode != 0 and "signature check FAILED" in r.log and not fetched(".tar.xz") and os.readlink(prefix + "/engine") == was, r.log)
    ok("the status explains it", note("state", "status") == "problem" and "signed" in note("message", "status"))
    gpg = dict(os.environ, GNUPGHOME=TMP + "/mallory")
    os.mkdir(TMP + "/mallory", 0o700)
    q = {"env": gpg, "check": True, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-gen-key", "Mozilla Software Releases <release@mozilla.com>", "rsa2048", "sign"], **q)
    open(TMP + "/mkey", "wb").write(subprocess.run(["gpg", "--armor", "--export"], **q).stdout)
    subprocess.run(["gpg", "--batch", "--yes", "--armor", "--detach-sign", "-o", TMP + "/msig", bad], **q)
    serve["swap"] = {"SHA512SUMS": bad, "SHA512SUMS.asc": TMP + "/msig", "KEY": TMP + "/mkey"}
    r = run()
    ok("a list signed by somebody else with Mozilla's name on the key", r.returncode != 0 and "signature check FAILED" in r.log and os.readlink(prefix + "/engine") == was, r.log)
    both = TMP + "/both"
    open(both, "wb").write(open(f"{REL}/{NEW}/KEY", "rb").read() + open(TMP + "/mkey", "rb").read())
    serve["swap"]["KEY"] = both
    r = run()
    ok("the same with Mozilla's own key next to it", r.returncode != 0 and "signature check FAILED" in r.log and os.readlink(prefix + "/engine") == was, r.log)
    if WITHDRAWN:
        w = {n: os.path.join(WITHDRAWN, n) for n in ("KEY", "SHA512SUMS", "SHA512SUMS.asc")}
        serve.update(version="163.0", swap=dict(w))
        r = run()
        ok("a list signed with a signing key Mozilla has withdrawn is refused, also with the key file of its day, which doesn't say so yet",
           r.returncode != 0 and "signature check FAILED" in r.log and not fetched(".tar.xz") and os.readlink(prefix + "/engine") == was, r.log[-400:])
        # The same list with one more signature next to the withdrawn key's: a good one, by a key that comes along in the
        # key file. gpg then says GOODSIG for that one and VALIDSIG with Mozilla's main key for the other; only both for one
        # and the same signature may count.
        subprocess.run(["gpg", "--batch", "--yes", "--armor", "--detach-sign", "-o", TMP + "/wsig", w["SHA512SUMS"]], **q)
        for where, parts in (("after it", (w["SHA512SUMS.asc"], TMP + "/wsig")), ("in front of it", (TMP + "/wsig", w["SHA512SUMS.asc"]))):
            for day, key in (("the key file of its day", w["KEY"]), ("today's key file", f"{REL}/{NEW}/KEY")):
                open(TMP + "/wasc", "wb").write(b"".join(open(p, "rb").read() for p in parts))
                open(TMP + "/wkey", "wb").write(open(key, "rb").read() + open(TMP + "/mkey", "rb").read())
                serve.update(version="163.0", swap={"KEY": TMP + "/wkey", "SHA512SUMS": w["SHA512SUMS"], "SHA512SUMS.asc": TMP + "/wasc"})
                r = run()
                ok(f"and with somebody else's good signature {where}, their key added to {day}",
                   r.returncode != 0 and "signature check FAILED" in r.log and not fetched(".tar.xz") and os.readlink(prefix + "/engine") == was,
                   r.log[-400:])
    else:
        ok("a release signed with a withdrawn key was given to try (DFB_WITHDRAWN)", False)
    serve.update(version=NEW, swap={})
    broken = TMP + "/broken.xz"
    d = bytearray(open(f"{REL}/{NEW}/firefox-{NEW}.tar.xz", "rb").read())
    d[len(d) // 2] ^= 1
    open(broken, "wb").write(d)
    serve["swap"] = {f"firefox-{NEW}.tar.xz": broken}
    r = run()
    ok("an engine with one changed bit", r.returncode != 0 and "checksum FAILED" in r.log and os.readlink(prefix + "/engine") == was, r.log)
    ok("which isn't kept", not [n for n in os.listdir(prefix + "/download") if NEW in n])
    serve["swap"] = {}
    ok("and the next look gets the real one", run().returncode == 0 and version() == NEW)
    if WITHDRAWN:
        r = run("--force", DFB_MOZKEY=os.path.join(WITHDRAWN, "KEY"))
        ok("a signing key newer than our copy of Mozilla's key counts, from the key file that came with the list", r.returncode == 0 and version() == NEW, r.log[-400:])
    was = os.readlink(prefix + "/engine")
    r = run("--force", DFB_MOZKEY=os.path.join(TMP, "nowhere"))
    ok("without our copy of Mozilla's key nothing is installed", r.returncode != 0 and "signature check FAILED" in r.log and os.readlink(prefix + "/engine") == was, r.log[-400:])

    print("the signature check itself, with keys made here")
    # check_signature exactly as update-engine has it, with a main key made here (P) pinned in Mozilla's place. P signs with
    # A, which it withdraws afterwards as stolen ("our copy" of P's key says so, the key file of A's day doesn't), with B,
    # and with C, a signing key newer than our copy that only the newest key file has. M is somebody else.
    check_sig = re.search(r"^check_signature\(\) \{.*?^\}\n", open(UPDATER).read(), re.M | re.S)[0]
    keys = dict(os.environ, GNUPGHOME=TMP + "/k")
    os.mkdir(TMP + "/k", 0o700)
    k = {"env": keys, "check": True, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    gk = lambda *a, **x: subprocess.run(["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", "", *a], **{**k, **x}).stdout
    fprs = lambda who: re.findall(r"^fpr:+([0-9A-F]{40}):", gk("--with-colons", "--list-keys", who).decode(), re.M)
    gk("--quick-gen-key", "Test Releases <releases@example.org>", "rsa2048", "cert", "never")
    P = fprs("=Test Releases <releases@example.org>")[0]
    for _ in "AB":
        gk("--quick-add-key", P, "rsa2048", "sign", "never")
    A, B = fprs(P)[1:3]
    gk("--quick-gen-key", "Mallory <m@example.org>", "rsa2048", "sign", "never")
    M = fprs("=Mallory <m@example.org>")[0]
    lst = TMP + "/list"
    open(lst, "w").write(open(f"{REL}/{NEW}/SHA512SUMS").read())

    def sig(name, *by):
        gk("--armor", "--detach-sign", *[x for b in by for x in ("--local-user", b + "!")], "-o", f"{TMP}/s-{name}", lst)
        return f"{TMP}/s-{name}"
    sA, sB, sM, sAB, sAM = sig("A", A), sig("B", B), sig("M", M), sig("AB", A, B), sig("AM", A, M)     # AB, AM: both in one block
    old = TMP + "/old.key"
    open(old, "wb").write(gk("--armor", "--export", P))
    gk("--command-fd", "0", "--no-tty", "--edit-key", P, input=b"key 1\nrevkey\ny\n1\nstolen\n\ny\nsave\n", check=False)
    ours = TMP + "/ours.key"
    open(ours, "wb").write(gk("--armor", "--export", P))
    gk("--quick-add-key", P, "rsa2048", "sign", "never")
    C = fprs(P)[3]
    sC = sig("C", C)
    new = TMP + "/new.key"
    open(new, "wb").write(gk("--armor", "--export", P))
    mkey = TMP + "/m.key"
    open(mkey, "wb").write(gk("--armor", "--export", M))

    def verdict(asc, *key_files, pin=P, mozkey=ours, lst=lst):
        d = tempfile.mkdtemp(dir=TMP, prefix="v")
        open(d + "/KEY", "wb").write(b"".join(open(f, "rb").read() for f in key_files))
        open(d + "/SHA512SUMS.asc", "wb").write(b"".join(open(f, "rb").read() for f in (asc if isinstance(asc, tuple) else (asc,))))
        shutil.copy(lst, d + "/SHA512SUMS")
        r = subprocess.run(["bash", "-c", 'work=$1 PIN=$2 MOZKEY=$3\n' + check_sig + 'check_signature "$4"', "check", d, pin, mozkey, d],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["gpgconf", "--kill", "all"], env=dict(os.environ, GNUPGHOME=d + "/gnupg"), stderr=subprocess.DEVNULL)
        return "accepted" if r.returncode == 0 else "refused"

    ok("(the keys are made, and A's signature is good where nobody knows that A was withdrawn)",
       len({P, A, B, C, M}) == 5 and verdict(sA, old, mozkey=old) == "accepted" and verdict(sA, old) == "refused")
    for what, want, asc, files in [
        ("the withdrawn A alone, with the key file of its day", "refused", sA, (old,)),
        ("A, then M's good signature, with the key file of A's day and M's key", "refused", (sA, sM), (old, mkey)),
        ("the same with the newest key file", "refused", (sA, sM), (new, mkey)),
        ("M's good signature, then A, with the key file of A's day", "refused", (sM, sA), (old, mkey)),
        ("the same with the newest key file", "refused", (sM, sA), (new, mkey)),
        ("A and M in one signature block", "refused", sAM, (new, mkey)),
        ("M's good signature alone", "refused", sM, (new, mkey)),
        ("B, a signing key that still counts", "accepted", sB, (old,)),
        ("C, a signing key newer than our copy, from the newest key file", "accepted", sC, (new,)),
        ("C without the key file that has it", "refused", sC, (old,)),
        ("A, then B", "accepted", (sA, sB), (new,)),
        ("B, then A", "accepted", (sB, sA), (new,)),
        ("A and B in one signature block", "accepted", sAB, (new,)),
        ("M's good signature, then B", "accepted", (sM, sB), (new, mkey)),
    ]:
        got = verdict(asc, *files)
        ok(f"{what}: {want}", got == want, got)
    for d in [f"{REL}/{OLD}", f"{REL}/{NEW}"] + [x for x in os.environ.get("DFB_REAL", "").split(":") if x]:
        got = verdict(f"{d}/SHA512SUMS.asc", f"{d}/KEY", pin="14F26682D0916CDD81E37B6D61B7B526D98F0353", mozkey=MOZKEY, lst=f"{d}/SHA512SUMS")
        ok(f"Mozilla's real {os.path.basename(d.rstrip('/'))}, with our copy of Mozilla's key and the real pin: accepted", got == "accepted", got)

    fresh("a bad connection")
    serve["cut"] = 30_000_000
    r = run()
    ranges = [s[2] for s in fetched(".tar.xz")]
    ok("a download that breaks off goes on where it stopped", r.returncode == 0 and version() == OLD and any(x and x != "bytes=0-" for x in ranges), (ranges, r.log[-300:]))
    serve["version"] = NEW
    part = f"{prefix}/download/firefox-{NEW}.tar.xz.part"
    open(part, "wb").write(open(f"{REL}/{NEW}/firefox-{NEW}.tar.xz", "rb").read()[:50_000_000])
    r = run()
    ok("also with a part from another day", r.returncode == 0 and version() == NEW and fetched(".tar.xz")[0][2] == "bytes=50000000-", fetched(".tar.xz"))
    serve["offline"] = True
    r = run()
    ok("no internet: nothing changes, and the status says why", r.returncode != 0 and version() == NEW and "internet" in note("message", "status"), r.log)
    r = run("--relayer")
    ok("the layer can be put on again without internet", r.returncode == 0 and version() == NEW and note("from") == "mozilla", r.log[-400:])
    os.remove(f"{prefix}/download/firefox-{NEW}.tar.xz")
    r = run("--relayer")
    ok("also when the archive wasn't kept", r.returncode == 0 and version() == NEW and note("level") == "full", r.log[-400:])

    fresh("a line that keeps breaking off")
    serve.update(cut=20_000_000, cuts=5)
    r = run()
    ranges = [s[2] for s in fetched(".tar.xz")]
    ok("a download that breaks off five times still comes, each try going on where the last one stopped", r.returncode == 0 and version() == OLD
       and ranges == [None] + [f"bytes={n * 20_000_000}-" for n in range(1, 5)], (ranges, r.log[-300:]))
    serve.update(version=NEW, cut=30_000_000, cuts=1, busy=1)
    r = run()
    ranges = [s[2] for s in fetched(".tar.xz")]
    ok("a server that is busy for a moment doesn't cost what came", r.returncode == 0 and version() == NEW
       and ranges == [None, "bytes=30000000-", "bytes=30000000-"], (ranges, r.log[-300:]))
    fresh("a server that doesn't go on")
    serve.update(cut=30_000_000, cuts=1, norange=True)
    r = run()
    ranges = [s[2] for s in fetched(".tar.xz")]
    ok("a server that sends the whole file again instead of the rest: it starts again", r.returncode == 0 and version() == OLD
       and ranges == [None, "bytes=30000000-", None], (ranges, r.log[-300:]))
    fresh("sized")
    serve.update(steps=1, nolength=True, cut=30_000_000, cuts=1)
    r = run()
    last = [s[2] for s in fetched(".tar.xz") if "/via1/" in s[1]]
    ok("the size of a step on isn't taken for the size of the engine", r.returncode == 0 and version() == OLD and last == [None, "bytes=30000000-"],
       (last, r.log[-300:]))
    fresh("a slow line")
    serve["slow"] = {"SHA512SUMS": 2600}
    t = time.time()
    r = run()
    took = time.time() - t
    ok(f"a checksum list that takes more than five minutes to come still comes ({took:.0f} s)", r.returncode == 0 and version() == OLD and took > 300,
       (took, r.log[-300:]))

    fresh("sent on")   # a short name: gpg's sockets live in this folder, and their paths may be 107 letters at most
    serve["steps"] = 1
    r = run()
    ok("one step on, as download.mozilla.org does to its CDN, is followed", r.returncode == 0 and version() == OLD and fetched("/via1/rel/"), r.log[-400:])
    serve.update(version=NEW, steps=5)
    r = run()
    ok("five steps on are still followed", r.returncode == 0 and version() == NEW and fetched("/via5/rel/"), r.log[-400:])
    was = os.readlink(prefix + "/engine")
    serve.update(steps=6, swap={})
    r = run("--force")
    ok("a sixth step on is refused, and nothing changes", r.returncode != 0 and not fetched("/via6/") and os.readlink(prefix + "/engine") == was, r.log[-400:])
    serve.update(steps=1, plain=True)
    r = run("--force")
    ok("a step on to an address without a secure connection (http://) is refused", r.returncode != 0 and not [x for x in seen if x[3]]
       and os.readlink(prefix + "/engine") == was, (r.log[-400:], [x for x in seen if x[3]][:3]))

    fresh("our layer doesn't work with an engine")
    run()
    serve["version"] = NEW
    answers(f"{NEW} full 1")
    r = run()
    ok("the engine still goes in, without the names and icons", r.returncode == 0 and version() == NEW and note("level") == "nobrand", r.log[-600:])
    ok("the protection rules are there", os.path.exists(prefix + "/engine/distribution/policies.json") and os.path.exists(prefix + "/engine/dadsfam.cfg"))
    ok("after trying the whole one twice before and once after", asked() == [f"{NEW} full", f"{NEW} full", f"{NEW} nobrand", f"{NEW} full"], asked())
    answers()
    run()
    ok("the same day it isn't tried again", not asked() and note("level") == "nobrand", asked())
    answers("* full 1")
    for day in (2, 3):
        os.utime(prefix + "/engine/dadsfam-layer", (time.time() - 90000,) * 2)
        run()
        ok(f"it is on day {day}", note("level") == "nobrand" and note("tries") == str(day) and not fetched(".tar.xz"), note("tries"))
    answers()
    os.utime(prefix + "/engine/dadsfam-layer", (time.time() - 90000,) * 2)
    run()
    ok("and then no more", not asked() and note("level") == "nobrand", asked())
    subprocess.run(["sed", "-i", "s/tries=3/tries=2/", prefix + "/engine/dadsfam-layer"], check=True)
    os.utime(prefix + "/engine/dadsfam-layer", (time.time() - 90000,) * 2)
    run()
    ok("when the bad moment is over, everything is back", (note("level"), note("tries"), version()) == ("full", "0", NEW), note("level"))
    answers("* full 1", "* nobrand 1")
    r = run("--force")
    ok("or with the engine's own window", r.returncode == 0 and note("level") == "plain" and not os.path.exists(prefix + "/engine/dadsfam/ui"), r.log[-400:])
    answers("* full 1", "* nobrand 1", "* plain 1")
    r = run("--force")
    ok("or with the protection rules only", r.returncode == 0 and note("level") == "bare" and not os.path.exists(prefix + "/engine/dadsfam.cfg")
       and os.path.exists(prefix + "/engine/distribution/policies.json"), r.log[-400:])

    fresh("an engine that doesn't start here")
    run()
    was = os.readlink(prefix + "/engine")
    serve["version"] = NEW
    answers(f"{NEW} * 1")
    r = run()
    ok("the old one stays", r.returncode != 0 and os.readlink(prefix + "/engine") == was and version() == OLD and "start" in note("message", "status"), r.log[-600:])
    answers("* * 1")
    r = run()
    ok("but a check that says no to everything is not believed", r.returncode == 0 and version() == NEW and (note("level"), note("checked")) == ("full", "no"), r.log[-600:])
    answers("* * 2")
    r = run("--force")
    ok("and one that can't be run doesn't stop an update", r.returncode == 0 and (note("level"), note("checked")) == ("full", "no"), r.log[-400:])

    fresh("a computer with version 1")
    run()
    real = os.path.realpath(prefix + "/engine")
    os.remove(prefix + "/engine")
    os.rename(real, prefix + "/engine")
    os.remove(prefix + "/engine/dadsfam-layer")
    os.mkdir(prefix + "/engine/dadsfam-start")
    shutil.rmtree(prefix + "/download")
    r = run("--relayer")
    ok("its engine folder becomes one of ours", r.returncode == 0 and os.path.islink(prefix + "/engine") and version() == OLD and note("from") == "older", r.log[-500:])
    ok("without the old start page", not os.path.exists(prefix + "/engine/dadsfam-start"))
    r = run()
    ok("the next look gets a clean engine once, also when the version is the same", r.returncode == 0 and note("from") == "mozilla" and fetched(".tar.xz"), r.log[-300:])
    r = run()
    ok("and only once", not fetched(".tar.xz"))

    print("cut off at the worst moment")
    real = os.path.realpath(prefix + "/engine")
    os.remove(prefix + "/engine")
    serve["offline"] = True
    run()
    ok("the name is put back", version() == OLD)
    real = os.path.realpath(prefix + "/engine")
    os.remove(prefix + "/engine")
    os.rename(real, prefix + "/engine.old")
    run()
    ok("also from the old version's spare folder", version() == OLD)

    if subprocess.run(["sh", "-c", f"mkdir -p {TMP}/m && mount -t tmpfs -o size=1M tmpfs {TMP}/m && umount {TMP}/m"], stderr=subprocess.DEVNULL).returncode:
        print("a full disk: not tried, no right to mount a small one here")
    else:
        fresh("a full disk")
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=300M", "tmpfs", prefix], check=True)
        r = run()
        ok("is noticed before the download", r.returncode != 0 and "disk space" in r.log and not fetched(".tar.xz") and "space" in note("message", "status"), r.log)
        subprocess.run(["umount", prefix])
finally:
    server.shutdown()
    plain.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed} fine, {len(failed)} wrong" + "".join(f"\n  - {f}" for f in failed))
sys.exit(bool(failed))
