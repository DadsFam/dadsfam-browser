#!/usr/bin/env python3
"""Tries the Windows updater (in "DadsFam Browser.exe") on everything that can go wrong. Runs on Linux, in Wine.

    tests/test_updater_windows.py RELEASES STAGE

RELEASES: a folder for each of two versions with Mozilla's untouched KEY, SHA512SUMS, SHA512SUMS.asc and
"Firefox Setup VERSION.exe", so the real signatures are checked. STAGE: what packaging/build-windows.sh made in WORK/stage.
WINEPREFIX should name a throwaway Windows folder. For the test with a full disk it has to be allowed to mount a small one.
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote

REL, STAGE = (os.path.abspath(a) for a in sys.argv[1:3])
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="dfbw-")
OLD, NEW = sorted((d for d in os.listdir(REL) if re.fullmatch(r"[\d.]+", d)), key=lambda v: [int(x) for x in v.split(".")])[-2:]
good, wrong, seen = 0, [], []
serve = {"version": OLD, "swap": {}, "cut": 0, "offline": False}
Z = lambda p: "Z:" + p.replace("/", "\\")


class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        seen.append((self.path, self.headers.get("Range")))
        if serve["offline"]:
            self.close_connection = True
            return
        if self.path == "/versions.json":
            data = json.dumps({"LATEST_FIREFOX_VERSION": serve["version"]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        m = re.fullmatch(r"/rel/([\d.]+)/(?:win64/en-GB/)?([\w. -]+)", unquote(self.path))
        p = m and (serve["swap"].get(m[2]) or os.path.join(REL, m[1], m[2]))
        if not p or not os.path.exists(p):
            self.send_error(404)
            return
        size, start = os.path.getsize(p), 0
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
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start)
            left = size - start
            if serve["cut"] and p.endswith(".exe"):
                left, serve["cut"] = min(left, serve["cut"]), 0
                self.close_connection = True
            while left:
                b = f.read(min(left, 1 << 20))
                self.wfile.write(b)
                left -= len(b)


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
threading.Thread(target=server.serve_forever, daemon=True).start()
SITE = f"http://127.0.0.1:{server.server_address[1]}"
checker = os.path.join(TMP, "checker.exe")
subprocess.run(["x86_64-w64-mingw32-gcc", "-O1", "-static", "-o", checker, os.path.join(HERE, "checker.c")], check=True)
app = data = ""


def answers(*lines):
    open(TMP + "/answers", "w").write("".join(x + "\n" for x in lines))
    if os.path.exists(TMP + "/answers.asked"):
        os.remove(TMP + "/answers.asked")


def asked():
    try:
        return open(TMP + "/answers.asked").read().split("\n")[:-1]
    except OSError:
        return []


def fresh(name, mount=False):
    global app, data
    base = os.path.join(TMP, re.sub(r"\W+", "-", name))
    app, data = base + "/Dads Fam", base + "/data"
    if mount:
        os.makedirs(base)
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=300M", "tmpfs", base], check=True)
    shutil.copytree(STAGE, app)
    os.makedirs(data)
    serve.update(version=OLD, swap={}, cut=0, offline=False)
    answers()
    print(name, flush=True)


def run(how="--look", **env):
    seen.clear()
    if how == "--look" and os.path.exists(app + "/status"):
        os.remove(app + "/status")                        # or it would say that it looked only a moment ago
    if os.path.exists(data + "/update.log"):
        os.remove(data + "/update.log")
    e = dict(os.environ, DFB_APP=Z(app), DFB_DATA=Z(data), DFB_CHECK=Z(checker), CHECKER_ANSWERS=Z(TMP + "/answers"), DFB_RELEASES=SITE + "/rel",
             DFB_VERSIONS=SITE + "/versions.json", WINEDEBUG="-all", **env)
    r = subprocess.run(["wine", app + "/DadsFam Browser.exe", *how.split()], env=e, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=300)
    r.log = open(data + "/update.log", encoding="utf-8", errors="replace").read() if os.path.exists(data + "/update.log") else ""
    return r


def current():
    try:
        return open(app + "/current").read().strip()
    except OSError:
        return None


def engine():
    return f"{app}/engines/{current()}"


def value(path, key):
    try:
        m = re.search(rf"^{key}=(.*?)\r?$", open(path).read(), re.M)
        return m and m[1]
    except OSError:
        return None


version = lambda: value(engine() + "/application.ini", "Version")
note = lambda key: value(engine() + "/dadsfam-layer", key)
status = lambda key: value(app + "/status", key)
fetched = lambda: [s for s in seen if ".exe" in s[0]]
spare = lambda: sorted(n for n in os.listdir(app + "/engines") if n != current())

try:
    fresh("a first install")
    r = run("--setup --quiet")
    ok("the engine is in place", r.returncode == 0 and version() == OLD, r.log[-600:])
    ok("with the whole layer, checked", (note("level"), note("checked"), note("from")) == ("full", "yes", "mozilla"))
    ok("our name is in the engine", b"DadsFam Browser" in open(engine() + "/browser/omni.ja", "rb").read())
    ok("the agent for the main browser is off, and the protection rules are there", json.load(open(engine() + "/distribution/policies.json"))["policies"]["DisableDefaultBrowserAgent"])
    ok("the status says so", (status("state"), status("engine"), status("percent")) == ("ok", OLD, "100"))
    ok("nothing was left lying around", not spare() and not [n for n in os.listdir(app) if n.endswith(".df-new")], spare())
    was = current()
    r = run()
    ok("a second look changes nothing and downloads nothing", r.returncode == 0 and not fetched() and current() == was, r.log)
    seen.clear()
    e = dict(os.environ, DFB_APP=Z(app), DFB_DATA=Z(data), DFB_VERSIONS=SITE + "/versions.json", WINEDEBUG="-all")
    subprocess.run(["wine", app + "/DadsFam Browser.exe", "--look"], env=e, stderr=subprocess.DEVNULL)
    ok("and a look a moment later doesn't even ask", not seen, seen)
    serve["version"] = "100.0"
    ok("an older version is never put over a newer one", run().returncode == 0 and version() == OLD and not fetched())
    serve["version"] = "162.0; calc.exe"
    ok("a strange version number is refused", run().returncode != 0 and version() == OLD and not fetched())

    print("an update")
    serve["version"] = NEW
    r = run()
    ok("the new engine is in place", r.returncode == 0 and version() == NEW, r.log[-600:])
    ok("the old one is gone", not spare(), spare())

    fresh("what isn't Mozilla's is refused")
    run("--setup --quiet")
    serve["version"] = NEW
    was = current()
    bad = TMP + "/sums"
    open(bad, "w").write(open(f"{REL}/{NEW}/SHA512SUMS").read().replace("a", "b", 1))
    serve["swap"] = {"SHA512SUMS": bad}
    r = run()
    ok("a changed checksum list", r.returncode != 0 and "signature check FAILED" in r.log and not fetched() and current() == was, r.log)
    ok("the status explains it", status("state") == "problem" and "signed" in status("message"), status("message"))
    d = bytearray(open(f"{REL}/{NEW}/Firefox Setup {NEW}.exe", "rb").read())
    d[len(d) // 2] ^= 1
    open(TMP + "/broken.exe", "wb").write(d)
    serve["swap"] = {f"Firefox Setup {NEW}.exe": TMP + "/broken.exe"}
    r = run()
    ok("an engine with one changed bit", r.returncode != 0 and "checksum FAILED" in r.log and current() == was, r.log)
    ok("which isn't kept", not [n for n in os.listdir(data + "/download") if NEW in n], os.listdir(data + "/download"))
    serve["swap"] = {}
    r = run()
    ok("and the next look gets the real one", r.returncode == 0 and version() == NEW, r.log[-400:])

    fresh("a bad connection")
    serve["cut"] = 30_000_000
    r = run("--setup --quiet")
    ok("a download that breaks off goes on where it stopped", r.returncode == 0 and version() == OLD and any(s[1] and s[1] != "bytes=0-" for s in fetched()), (fetched(), r.log[-300:]))
    serve["version"] = NEW
    open(f"{data}/download/engine-{NEW}.exe.part", "wb").write(open(f"{REL}/{NEW}/Firefox Setup {NEW}.exe", "rb").read()[:50_000_000])
    r = run()
    ok("also with a part from another day", r.returncode == 0 and version() == NEW and fetched()[0][1] == "bytes=50000000-", (fetched(), r.log[-300:]))
    serve["offline"] = True
    was = current()
    r = run()
    ok("no internet: nothing changes, and the status says why", r.returncode != 0 and current() == was and "internet" in status("message"), r.log)
    r = run("--setup --quiet")
    ok("the layer can be put on again without internet", r.returncode == 0 and version() == NEW and note("from") == "mozilla" and current() != was, r.log[-400:])
    os.remove(f"{data}/download/engine-{NEW}.exe")
    r = run("--setup --quiet")
    ok("also when the download wasn't kept", r.returncode == 0 and version() == NEW and note("level") == "full", r.log[-400:])

    fresh("our layer doesn't work with an engine")
    run("--setup --quiet")
    serve["version"] = NEW
    answers(f"{NEW} full 1")
    r = run()
    ok("the engine still goes in, without the names and icons", r.returncode == 0 and version() == NEW and note("level") == "nobrand", r.log[-600:])
    ok("after trying the whole one twice before and once after", asked() == [f"{NEW} full", f"{NEW} full", f"{NEW} nobrand", f"{NEW} full"], asked())
    answers()
    r = run()
    ok("the same day it isn't tried again", not asked() and note("level") == "nobrand", asked())
    answers("* full 1")
    for day in (2, 3):
        os.utime(engine() + "/dadsfam-layer", (time.time() - 90000,) * 2)
        run()
        ok(f"it is on day {day}", note("level") == "nobrand" and note("tries") == str(day) and not fetched(), note("tries"))
    answers()
    os.utime(engine() + "/dadsfam-layer", (time.time() - 90000,) * 2)
    run()
    ok("and then no more", not asked() and note("level") == "nobrand", asked())
    open(engine() + "/dadsfam-layer", "w").write(open(engine() + "/dadsfam-layer").read().replace("tries=3", "tries=2"))
    os.utime(engine() + "/dadsfam-layer", (time.time() - 90000,) * 2)
    run()
    ok("when the bad moment is over, everything is back", (note("level"), note("tries"), version()) == ("full", "0", NEW), note("level"))
    answers("* full 1", "* nobrand 1")
    run("--setup --quiet")
    ok("or with the engine's own window", note("level") == "plain" and not os.path.exists(engine() + "/dadsfam/ui"))
    answers("* full 1", "* nobrand 1", "* plain 1")
    run("--setup --quiet")
    ok("or with the protection rules only", note("level") == "bare" and not os.path.exists(engine() + "/dadsfam.cfg") and os.path.exists(engine() + "/distribution/policies.json"))

    fresh("an engine that doesn't start here")
    run("--setup --quiet")
    was = current()
    serve["version"] = NEW
    answers(f"{NEW} * 1")
    r = run()
    ok("the old one stays", r.returncode != 0 and current() == was and version() == OLD and "start" in status("message"), r.log[-600:])
    answers("* * 1")
    r = run()
    ok("but a check that says no to everything is not believed", r.returncode == 0 and version() == NEW and (note("level"), note("checked")) == ("full", "no"), r.log[-600:])
    answers("* * 2")
    r = run("--setup --quiet")
    ok("and one that can't be run doesn't stop an update", r.returncode == 0 and (note("level"), note("checked")) == ("full", "no"), r.log[-400:])

    fresh("a computer with version 1")
    run("--setup --quiet")
    os.rename(engine(), app + "/engine")
    os.remove(app + "/current")
    os.remove(app + "/engine/dadsfam-layer")
    os.mkdir(app + "/engine/dadsfam-start")
    shutil.rmtree(data + "/download")
    serve["offline"] = True
    r = run("--setup --quiet")
    ok("its engine becomes one of ours, without internet", r.returncode == 0 and version() == OLD and note("from") == "older", r.log[-500:])
    ok("without the old start page, and the old folder is gone", not os.path.exists(engine() + "/dadsfam-start") and not os.path.exists(app + "/engine"))
    serve["offline"] = False
    r = run()
    ok("the next look gets a clean engine once, also when the version is the same", r.returncode == 0 and note("from") == "mozilla" and fetched(), r.log[-300:])
    r = run()
    ok("and only once", not fetched(), r.log)

    print("cut off at the worst moment")
    was = current()
    os.remove(app + "/current")
    os.makedirs(app + "/engines/.new/browser")
    os.makedirs(app + "/engines/.unpacked/core")
    serve["version"] = NEW
    r = run()
    ok("an update still finds its way", r.returncode == 0 and version() == NEW and not spare(), (r.log[-400:], spare()))
    open(app + "/current", "w").write("..\\..\\Windows")
    r = run("--version")
    ok("a name that leads out of the folder is not followed", NEW.encode() in r.stdout, r.stdout)

    if os.geteuid() == 0 and not subprocess.run(["sh", "-c", f"mkdir -p {TMP}/m && mount -t tmpfs -o size=1M tmpfs {TMP}/m && umount {TMP}/m"], stderr=subprocess.DEVNULL).returncode:
        fresh("a full disk", mount=True)
        r = run("--setup --quiet")
        ok("is noticed before the download", r.returncode != 0 and "disk space" in r.log and current() is None and "space" in (status("message") or ""), r.log)
        subprocess.run(["umount", os.path.dirname(app)])
    else:
        print("a full disk: not tried, no right to mount a small one here")
finally:
    server.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong" + "".join(f"\n  - {w}" for w in wrong))
sys.exit(bool(wrong))
