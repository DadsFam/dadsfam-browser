#!/usr/bin/env python3
"""The Linux launcher together with a real engine: links, an update while the browser is open, restarting into it, plain mode.

    tests/screen.sh 1440x900 tests/test_launcher.py ENGINE LAYER

ENGINE: an engine with the whole layer on it. LAYER: the layer as tools/build_layer.py makes it (for its VERSION).
Everything happens in a throwaway home; the engine is only shared with it (hard links).
"""
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = open(os.path.join(os.path.dirname(HERE), "VERSION")).read().strip()
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from marionette import Browser  # noqa: E402

ENGINE, LAYER = (os.path.abspath(a) for a in sys.argv[1:3])
LAUNCHER = os.path.join(os.path.dirname(HERE), "linux", "dadsfam-browser")
T = tempfile.mkdtemp(prefix="dfb-launch-", dir=os.path.dirname(os.path.dirname(ENGINE)))      # the same disk, for the hard links
good, wrong = 0, []


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more != "" and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


os.makedirs(T + "/app/engines")
for name in ("A", "B"):
    subprocess.run(["cp", "-al", ENGINE, f"{T}/app/engines/{name}"], check=True)
    for f in ("dadsfam-layer",):
        if os.path.exists(f"{T}/app/engines/{name}/{f}"):
            os.remove(f"{T}/app/engines/{name}/{f}")
        open(f"{T}/app/engines/{name}/{f}", "w").write("version=2.0.0\nlevel=full\nfrom=mozilla\nchecked=yes\ntries=0\n")
os.makedirs(T + "/share")
os.symlink(LAYER, T + "/share/engine-layer")
PROFILE = T + "/data/dadsfam-browser/profile"
ENV = dict(os.environ, HOME=T + "/home", XDG_DATA_HOME=T + "/data", XDG_CACHE_HOME=T + "/cache", DFB_ENGINE=T + "/app/engine", DFB_SHARE=T + "/share",
           DFB_UPDATER="/bin/false", MOZ_MARIONETTE="1", MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1", MOZ_APP_LAUNCHER=LAUNCHER)
os.makedirs(T + "/home")


class Pages(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<!doctype html><title>{self.path}</title><p>Page {self.path}".encode())


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
threading.Thread(target=web.serve_forever, daemon=True).start()
SITE = f"http://127.0.0.1:{web.server_address[1]}"


def use(name):
    if os.path.lexists(T + "/app/engine"):
        os.remove(T + "/app/engine")
    os.symlink("engines/" + name, T + "/app/engine")
    open(T + "/app/status", "w").write(f"state=ok\nstep=\npercent=100\nengine=162\nlayer=2.0.0\nlevel=full\nwhen={int(time.time())}\nmessage=\n")


def prefs(**more):
    os.makedirs(PROFILE, exist_ok=True)
    values = {"marionette.port": PORT, "remote.prefs.recommended": False, **{k.replace("__", "."): v for k, v in more.items()}}
    open(PROFILE + "/user.js", "w").write("".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in values.items()))


def open_it(*args):
    return subprocess.Popen([LAUNCHER, *args], env=ENV, stdout=open(T + "/log", "a"), stderr=subprocess.STDOUT)


def ready(b):
    b.wait("return typeof gBrowserInit != 'undefined' && gBrowserInit.delayedStartupFinished", 60)
    time.sleep(1.5)
    return b


def browsers():
    """{process: engine folder} of the browsers in this throwaway home"""
    out = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                c = open(f"/proc/{d}/cmdline", "rb").read().split(b"\0")
                if c[0].startswith((T + "/app/").encode()) and b"-profile" in c and b"-contentproc" not in c:
                    out[int(d)] = os.path.basename(os.path.dirname(os.readlink(f"/proc/{d}/exe")))
            except (OSError, IndexError):
                pass
    return out


def has_tab(b, url, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if url in b.js(TABS):
            return True
        time.sleep(.2)
    return False


def gone(seconds=20):
    end = time.time() + seconds
    while browsers() and time.time() < end:
        time.sleep(.2)
    return not browsers()


Ci_ACTIVE = 1          # nsIEnterprisePolicies.ACTIVE
TABS = "return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)"
OFF = "const { DadsFam } = ChromeUtils.importESModule('resource://dadsfam/ui/boot.sys.mjs'); return [DadsFam.off, document.documentElement.hasAttribute('dadsfam'), !!document.getElementById('dadsfam-rail')]"
try:
    PORT = Browser._free_port()
    print("the first start")
    use("A")
    r = subprocess.run([LAUNCHER, "--version"], env=ENV, stdout=subprocess.PIPE, text=True)
    ok("--version says what it is", r.stdout.startswith(f"DadsFam Browser {VERSION}, engine 1"), r.stdout)
    prefs()
    p = open_it()
    b = ready(Browser.attach(PORT, p))
    ok("it runs from its own folder, not from the name that points to it", list(browsers().values()) == ["A"], browsers())
    ok("the welcome page is there", any("welcome.html" in u for u in b.js(TABS)), b.js(TABS))
    ok("no crash reports go to Mozilla", b.js("return Services.env.get('MOZ_CRASHREPORTER_DISABLE')") == "1")

    print("links while it is open")
    q = open_it(SITE + "/one")
    ok("the second launcher hands over and ends", q.wait(20) == 0)
    ok("as a tab in the same browser", has_tab(b, SITE + "/one") and len(browsers()) == 1, (browsers(), b.js(TABS)))

    print("an update while it is open")
    use("B")
    q = open_it(SITE + "/two")
    ok("a link still opens in the browser that is open", q.wait(20) == 0 and has_tab(b, SITE + "/two") and list(browsers().values()) == ["A"], (browsers(), b.js(TABS)))
    UP = "const { updates } = ChromeUtils.importESModule('resource://dadsfam/ui/updates.sys.mjs'); "
    b.ajs(UP + "await updates.look();")
    ok("it notices the newer one", b.js(UP + "return updates.state.ready") is True and b.js("return document.documentElement.hasAttribute('dadsfam-update')"))
    ok("and says so", "newer" in b.js(UP + "return updates.line().text"), b.js(UP + "return updates.line()"))
    b.js("PanelUI.toggle({type: 'mousedown', button: 0})")
    b.wait("return window.DadsFamMenu?.panel.state == 'open'", 8)
    ok("the menu has a row for it", "Restart to finish the update" in b.js("return window.DadsFamMenu.panel.textContent"))
    b.js("window.DadsFamMenu.panel.hidePopup()")
    tabs, old = b.js(TABS), list(browsers())
    b.js(UP + "setTimeout(() => updates.restart(), 300)")
    b.sock.close()
    ok("the old one closes", p.wait(30) == 0, p.returncode)
    b = ready(Browser.attach(PORT))
    time.sleep(2)
    ok("the new one opens by itself", list(browsers().values()) == ["B"] and not set(old) & set(browsers()), browsers())
    ok("the engine's store of prepared pages is made again for it", "/app/engines/B" in open(PROFILE + "/compatibility.ini").read(), open(PROFILE + "/compatibility.ini").read())
    ok("with the same tabs", sorted(b.js(TABS)) == sorted(tabs), (tabs, b.js(TABS)))
    b.ajs(UP + "await updates.look();")
    ok("and has nothing left to say", b.js(UP + "return updates.state.ready") is False)

    print("without our window")
    pid = list(browsers())[0]
    b.quit() if b.proc else b.cmd("Marionette:Quit", {"flags": ["eForceQuit"]})
    ok("it closes", gone())
    prefs(dadsfam__plain=True)
    p = open_it()
    b = ready(Browser.attach(PORT, p))
    ok("dadsfam.plain shows the engine's own window", b.js(OFF) == ["plain", False, False], b.js(OFF))
    ok("with its menu button in the usual place", b.js("return !!document.getElementById('PanelUI-menu-button').closest('#nav-bar')"))
    SAFE = "return [Services.policies.status, Services.prefs.getIntPref('network.trr.mode', 0), Services.prefs.getStringPref('network.trr.uri', ''), Services.prefs.prefIsLocked('toolkit.telemetry.enabled'), Services.prefs.getBoolPref('dom.security.https_only_mode')]"
    plain = b.js(SAFE)
    b.quit()
    gone()
    prefs()
    subprocess.run(["sed", "-i", "/dadsfam.plain/d", PROFILE + "/prefs.js"])
    p = open_it()
    b = ready(Browser.attach(PORT, p))
    ok("and back again", b.js(OFF) == ["", True, True], b.js(OFF))
    ok("the protection is the same in both", b.js(SAFE) == plain and plain[0] == Ci_ACTIVE and "dadsfam" in plain[2] and plain[3:] == [True, True], (plain, b.js(SAFE)))

    print("after crashes")
    for _ in range(3):
        main = [k for k in browsers()]
        b.sock.close()
        for k in main:
            os.kill(k, signal.SIGSEGV)
        p.wait(30)
        gone()
        p = open_it()
        # dies while it starts
        end = time.time() + 20
        while not browsers() and time.time() < end:
            time.sleep(.02)
        time.sleep(.35)
        for k in browsers():
            os.kill(k, signal.SIGSEGV)
        p.wait(30)
        gone()
        p = open_it()
        b = ready(Browser.attach(PORT, p))
        print("       ", b.js(OFF), "crashes counted:", b.js("return Services.prefs.getIntPref('toolkit.startup.recent_crashes', 0)"), "tabs:", len(b.js(TABS)))
    ok("it always opens again", True)
    b.quit()
    gone()
    # what the engine writes down after two starts that ended in a crash
    open(PROFILE + "/prefs.js", "a").write('user_pref("toolkit.startup.recent_crashes", 2);\n')
    p = open_it()
    b = ready(Browser.attach(PORT, p))
    ok("after two crashed starts our window stays away once", b.js(OFF) == ["crashes", False, False], b.js(OFF))
    b.wait("return Services.prefs.getIntPref('toolkit.startup.recent_crashes', 0) == 0", 45)
    b.quit()
    gone()
    p = open_it()
    b = ready(Browser.attach(PORT, p))
    ok("and is back the next time", b.js(OFF) == ["", True, True], b.js(OFF))
    b.quit()

    print("what it tells the engine")
    stub = T + "/stub/engine"
    os.makedirs(stub + "/browser")
    open(stub + "/firefox", "w").write('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    os.chmod(stub + "/firefox", 0o755)
    open(stub + "/browser/omni.ja", "w").close()
    open(stub + "/application.ini", "w").write("Version=1.0\nBuildID=1\n")
    e = dict(ENV, DFB_ENGINE=stub, XDG_DATA_HOME=T + "/data 2")
    said = subprocess.run([LAUNCHER, "https://example.org/a b"], env=e, stdout=subprocess.PIPE, text=True).stdout.split("\n")[:-1]
    new = T + "/data 2/dadsfam-browser/profile"
    ok("the profile and the address, each in one piece", said == ["--name", "dadsfam-browser", "--class", "dadsfam-browser", "-profile", new, "https://example.org/a b"], said)
    ok("nobody else can read the profile", os.stat(new).st_mode & 0o77 == 0, oct(os.stat(new).st_mode))
    os.makedirs(new + "/chrome")
    os.symlink("/usr/share/dadsfam-browser/chrome/userChrome.css", new + "/chrome/userChrome.css")
    open(new + "/chrome/userContent.css", "w").write("/* somebody's own */")
    subprocess.run([LAUNCHER], env=e, stdout=subprocess.DEVNULL)
    ok("version 1's style sheet goes, somebody's own stays", os.listdir(new + "/chrome") == ["userContent.css"], os.listdir(new + "/chrome"))

    print("the first start, while the engine is still on its way")
    late = T + "/late"
    tools = T + "/stubs"
    os.makedirs(late)
    os.makedirs(tools)
    for tool in ("dirname", "sed", "head", "readlink", "bash", "cat", "seq", "sleep", "mkdir", "rm", "rmdir", "touch", "chmod", "cp"):
        os.symlink(shutil.which(tool), f"{tools}/{tool}")

    def stubs(**programs):
        for name in ("zenity", "systemctl", "pkexec"):
            if os.path.exists(f"{tools}/{name}"):
                os.remove(f"{tools}/{name}")
        for name, body in programs.items():
            open(f"{tools}/{name}", "w").write("#!/bin/bash\n" + body + "\n")
            os.chmod(f"{tools}/{name}", 0o755)
        for f in os.listdir(late):
            shutil.rmtree(f"{late}/{f}") if os.path.isdir(f"{late}/{f}") else os.remove(f"{late}/{f}")

    ARRIVES = f"""mkdir -p {late}/engine/browser; touch {late}/engine/browser/omni.ja
        echo "state=working
step=downloading
percent=42" > {late}/status; sleep 2.5
        echo "state=working
step=checking
percent=97" > {late}/status; sleep 1.5; cp {stub}/application.ini {late}/engine/; cp {stub}/firefox {late}/engine/"""
    WINDOW = f'echo "$*" > {late}/window; cat > {late}/told'
    BUSY = f'if [ -x {late}/engine/firefox ]; then echo dead; else echo start; fi'
    e = dict(ENV, DFB_ENGINE=late + "/engine", XDG_DATA_HOME=T + "/data 3", PATH=tools, DFB_UPDATER="the-updater")

    stubs(zenity=WINDOW, systemctl=BUSY)                     # right after the installation: the service is at work
    threading.Thread(target=lambda: subprocess.run(["bash", "-c", ARRIVES])).start()
    r = subprocess.run([LAUNCHER, "https://example.org/"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    told = open(late + "/told").read()
    ok("a window shows how far it is, in plain words", "--progress" in open(late + "/window").read() and "\n42\n" in "\n" + told and "Getting the secure engine from Mozilla" in told and "Nearly there" in told, told)
    ok("then the browser opens with what was asked for", r.returncode == 0 and "https://example.org/" in r.stdout, r.stdout)

    stubs(zenity=WINDOW, systemctl="echo dead", pkexec=f'echo "$*" > {late}/asked; {ARRIVES}')   # nothing is at work: ask for the password and fetch it
    r = subprocess.run([LAUNCHER, "https://example.org/"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    ok("if nothing is on its way, it fetches the engine itself, with permission", open(late + "/asked").read() == "the-updater\n" and r.returncode == 0 and "https://example.org/" in r.stdout, r.stdout)

    stubs(zenity=WINDOW, systemctl="echo dead", pkexec="exit 126")                              # they said no to the password question
    r = subprocess.run([LAUNCHER], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    ok("and says so kindly if that isn't allowed", r.returncode == 1 and "isn't ready yet" in open(late + "/window").read(), (r.stdout, open(late + "/window").read()))

    print("no engine")
    gone()
    os.remove(T + "/app/engine")
    open(T + "/app/status", "w").write("state=problem\nmessage=There isn't enough free space for the new engine.\n")
    e = dict(ENV, PATH=T + "/bin")
    os.makedirs(T + "/bin")
    for tool in ("dirname", "sed", "head", "readlink", "bash", "systemctl", "cat", "seq", "sleep"):
        if shutil.which(tool):
            os.symlink(shutil.which(tool), f"{T}/bin/{tool}")
    r = subprocess.run([LAUNCHER], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    ok("says why in plain words", r.returncode == 1 and "enough free space" in r.stdout, r.stdout)
finally:
    for k in browsers():
        os.kill(k, signal.SIGKILL)
    time.sleep(.5)
    if wrong and os.path.exists(T + "/log"):
        print(open(T + "/log", errors="replace").read()[-1500:])
    shutil.rmtree(T, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong" + "".join(f"\n  - {w}" for w in wrong))
sys.exit(bool(wrong))
