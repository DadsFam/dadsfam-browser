#!/usr/bin/env python3
"""Tries the Linux updater on everything that can go wrong, against a web server of its own.

    tests/test_updater.py RELEASES LAYER TOOL

RELEASES holds Mozilla's untouched files in a folder for each of two versions (KEY, SHA512SUMS, SHA512SUMS.asc and
firefox-VERSION.tar.xz), so the real signature and checksums are checked. Run it as root in a container: the updater wants
to be root, but it only ever writes to a throwaway folder here.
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
TMP = tempfile.mkdtemp(prefix="dfb-updater-")
OLD, NEW = sorted((d for d in os.listdir(REL) if re.fullmatch(r"[\d.]+", d)), key=lambda v: [int(x) for x in v.split(".")])[-2:]
failed, passed, seen = [], 0, []
serve = {"version": OLD, "swap": {}, "cut": 0, "offline": False}


class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        seen.append((self.command, self.path, self.headers.get("Range")))
        if serve["offline"]:
            self.close_connection = True
            return
        if self.path == "/versions.json":
            data, size = json.dumps({"LATEST_FIREFOX_VERSION": serve["version"]}).encode(), None
        else:
            m = re.fullmatch(r"/rel/([\d.]+)/(?:linux-x86_64/en-GB/)?([\w.-]+)", self.path)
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
        start = 0
        if r := self.headers.get("Range"):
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
        self.send_header("Content-Length", str(size - start))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        if head:
            return
        with open(p, "rb") as f:
            f.seek(start)
            left = size - start
            if serve["cut"] and p.endswith(".xz"):
                left, serve["cut"] = min(left, serve["cut"]), 0
                self.close_connection = True
            while left:
                b = f.read(min(left, 1 << 20))
                self.wfile.write(b)
                left -= len(b)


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
    serve.update(version=OLD, swap={}, cut=0, offline=False)
    answers()
    print(name)


def run(*args, **env):
    seen.clear()
    e = dict(os.environ, DFB_PREFIX=prefix, DFB_LAYER=LAYER, DFB_TOOL=TOOL, DFB_CHECK=checker, DFB_RELEASES=SITE + "/rel",
             DFB_VERSIONS=SITE + "/versions.json", CURL_CA_BUNDLE=cert, **env)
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
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed} fine, {len(failed)} wrong" + "".join(f"\n  - {f}" for f in failed))
sys.exit(bool(failed))
