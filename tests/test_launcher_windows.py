#!/usr/bin/env python3
"""The Windows launcher ("DadsFam Browser.exe") in Wine: what it tells the engine, which addresses from other programs it
refuses, and with a real engine the first start, an update while the browser is open, restarting into it, and closing.

Two things can't be tried here with a real engine: handing a link to a browser that is open, and closing it. In Wine the engine
doesn't hear messages from other programs, Mozilla's untouched one neither. A stand-in shows that our half is right.

    tests/screen.sh 1280x860 tests/test_launcher_windows.py RELEASES STAGE

RELEASES and STAGE as in test_updater_windows.py. WINEPREFIX should name a throwaway Windows folder.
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

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = open(os.path.join(os.path.dirname(HERE), "VERSION")).read().strip()
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from marionette import Browser, BrowserError  # noqa: E402

REL, STAGE = (os.path.abspath(a) for a in sys.argv[1:3])
NEW = max((d for d in os.listdir(REL) if re.fullmatch(r"[\d.]+", d)), key=lambda v: [int(x) for x in v.split(".")])
TMP = tempfile.mkdtemp(prefix="dfbl-")
APP, DATA = TMP + "/Dads Fam", TMP + "/data"
good, wrong = 0, []
Z = lambda p: "Z:" + p.replace("/", "\\")


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more != "" and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = unquote(self.path)
        m = re.fullmatch(r"/rel/([\d.]+)/(?:win64/en-GB/)?([\w. -]+)", path)
        data = None
        if path == "/versions.json":
            data = json.dumps({"LATEST_FIREFOX_VERSION": NEW}).encode()
        elif not m:
            data = f"<!doctype html><title>{path}</title><p>Page {path}".encode()
        elif not os.path.exists(os.path.join(REL, m[1], m[2])):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data) if data is not None else os.path.getsize(os.path.join(REL, m[1], m[2]))))
        self.end_headers()
        try:
            if data is not None:
                self.wfile.write(data)
            else:
                with open(os.path.join(REL, m[1], m[2]), "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1 << 20)
        except OSError:
            pass


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
threading.Thread(target=web.serve_forever, daemon=True).start()
SITE = f"http://127.0.0.1:{web.server_address[1]}"
PORT = Browser._free_port()
ENV = dict(os.environ, DFB_APP=Z(APP), DFB_DATA=Z(DATA), DFB_CHECK="none", DFB_RELEASES=SITE + "/rel", DFB_VERSIONS=SITE + "/versions.json", WINEDEBUG="-all",
           MOZ_MARIONETTE="1", MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1")


def start(*args):
    return subprocess.Popen(["wine", APP + "/DadsFam Browser.exe", *args], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def warm(name):
    """Only Wine needs this: the engine's very first start from a new folder falls over there, Mozilla's untouched one too."""
    subprocess.run(["timeout", "40", "wine", f"{APP}/engines/{name}/firefox.exe", "--headless", "--no-remote", "-profile", Z(TMP + "/first"),
                    "--screenshot", Z(TMP + "/first.png"), "about:blank"], env=dict(os.environ, WINEDEBUG="-all"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def log():
    try:
        return open(DATA + "/update.log", encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def attach():
    b = None
    for _ in range(3):
        try:
            b = Browser.attach(PORT)
            break
        except (BrowserError, OSError):
            time.sleep(2)
    b.wait("return typeof gBrowserInit != 'undefined' && gBrowserInit.delayedStartupFinished", 60)
    time.sleep(2)
    return b


TABS = "return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)"
WHERE = "return [Services.dirsvc.get('GreD', Ci.nsIFile).leafName, Services.dirsvc.get('ProfD', Ci.nsIFile).path, Services.env.get('MOZ_CRASHREPORTER_DISABLE'), Services.appinfo.processID]"


def has_tab(b, url, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        if url in b.js(TABS):
            return True
        time.sleep(.3)
    return False


ECHO = r"""
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
static int deaf;
static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM x, LPARAM y) {
  if (m == WM_CLOSE && deaf) return 0;
  if (m == WM_DESTROY) { PostQuitMessage(0); return 0; }
  return DefWindowProcW(w, m, x, y);
}
static void window(HINSTANCE us) {
  WNDCLASSW c = { .lpfnWndProc = proc, .hInstance = us, .lpszClassName = L"MozillaWindowClass" }; MSG m;
  RegisterClassW(&c);
  CreateWindowW(c.lpszClassName, L"stand-in", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 50, 50, 300, 200, NULL, NULL, us, NULL);
  while (GetMessageW(&m, NULL, 0, 0) > 0) DispatchMessageW(&m);
}
int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, LPWSTR c, int d) {
  int n = 0; wchar_t **v = CommandLineToArgvW(GetCommandLineW(), &n); char u[8192]; FILE *f = _wfopen(_wgetenv(L"ECHO_TO"), L"wb");
  (void)a; (void)b; (void)c; (void)d;
  for (int i = 1; f && i < n; i++) { WideCharToMultiByte(CP_UTF8, 0, v[i], -1, u, sizeof u, NULL, NULL); fprintf(f, "%s\n", u); }
  if (f) { fprintf(f, "(end)\n"); fclose(f); }
  if (_wgetenv(L"ECHO_WINDOW")) { deaf = !wcscmp(_wgetenv(L"ECHO_WINDOW"), L"deaf"); window(a); }
  return 0;
}"""


def what_the_engine_hears():
    """The launcher with a stand-in for the engine, which only writes down what it was told."""
    app = TMP + "/Stand In"
    shutil.copytree(STAGE, app)
    os.makedirs(app + "/engines/stand-in")
    open(TMP + "/echo.c", "w").write(ECHO)
    subprocess.run(["x86_64-w64-mingw32-gcc", "-O1", "-static", "-municode", "-mwindows", "-o", app + "/engines/stand-in/firefox.exe", TMP + "/echo.c"], check=True)
    os.makedirs(app + "/engines/stand-in/browser")
    for f in ("xul.dll", "mozglue.dll", "omni.ja", "browser/omni.ja"):
        open(f"{app}/engines/stand-in/{f}", "w").close()
    open(app + "/engines/stand-in/application.ini", "w").write(f"Version={NEW}\nBuildID=1\n")
    open(app + "/engines/stand-in/dadsfam-layer", "w").write("version=" + open(STAGE + "/layer/VERSION").read().strip() + "\nlevel=full\nfrom=mozilla\nchecked=yes\ntries=0\n")
    open(app + "/current", "w").write("stand-in\n")
    open(app + "/status", "w").write(f"state=ok\nstep=\npercent=100\nengine={NEW}\nlayer=2.0.0\nlevel=full\nwhen={int(time.time())}\nmessage=\n")
    heard = TMP + "/heard"

    def tell(*args):
        if os.path.exists(heard):
            os.remove(heard)
        subprocess.run(["wine", app + "/DadsFam Browser.exe", *args], env=dict(ENV, DFB_APP=Z(app), DFB_DATA=Z(TMP + "/data 2"), ECHO_TO=Z(heard)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        return open(heard, encoding="utf-8").read().split("\n")[:-2] if os.path.exists(heard) else None

    print("what it tells the engine")
    mine = ["-profile", Z(TMP + "/data 2/Profile")]
    got = tell()
    ok("only where the profile is", got == mine, got)
    got = tell("https://example.org/a b", "C:\\some folder\\", 'say "hi"', "caf\u00e9")
    ok("addresses and files, each in one piece", got == mine + ["https://example.org/a b", "C:\\some folder\\", 'say "hi"', "caf\u00e9"], got)
    got = tell("-osint", "-url", SITE + "/one?a=1&b=2")
    ok("an address from another program", got == mine + ["-url", SITE + "/one?a=1&b=2"], got)
    for bad in (["-osint", "-url", "-private-window"], ["-osint", "-url", SITE + "/x", "-private-window"], ["-osint", "-url", "javascript:alert(1)"], ["-osint", "-new-tab", SITE + "/x"],
                ["-osint", "-url", SITE + '/" -no-remote "'], ["-osint", "-url", "chrome://browser/content/browser.xhtml"], ["-osint"]):
        got = tell(*bad)
        ok("refused: " + " ".join(bad).replace(SITE, "http://..."), got == mine, got)

    print("closing")
    e = dict(ENV, DFB_APP=Z(app), DFB_DATA=Z(TMP + "/data 2"), ECHO_TO=Z(heard))
    close = lambda: subprocess.run(["wine", app + "/DadsFam Browser.exe", "--close"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode
    ok("nothing is open: that is fine", close() == 0)
    for kind, answer, words in (("listens", 0, "a window that is open gets closed, and then it says so"), ("deaf", 1, "one that stays open is not called closed")):
        p = subprocess.Popen(["wine", app + "/engines/stand-in/firefox.exe"], env=dict(e, ECHO_WINDOW=kind), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(4)
        got = close()
        ok(words, got == answer and (p.poll() is not None) == (answer == 0), (got, p.poll()))


try:
    what_the_engine_hears()
    shutil.copytree(STAGE, APP)
    os.makedirs(DATA + "/Profile")
    prefs = {"marionette.port": PORT, "remote.prefs.recommended": False, "gfx.webrender.software": True, "gfx.webrender.compositor": False,
             "gfx.webrender.dcomp-win.enabled": False, "layers.acceleration.disabled": True, "layers.gpu-process.enabled": False,
             "browser.shell.checkDefaultBrowser": False, "dom.security.https_only_mode": False}
    open(DATA + "/Profile/user.js", "w").write("".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in prefs.items()))
    p = start("--setup", "--quiet")
    ok("the engine is fetched, checked and gets the layer", p.wait(300) == 0 and os.path.exists(APP + "/current"), log()[-600:])
    A = open(APP + "/current").read().strip()
    B = NEW + "-20990101-000000"
    subprocess.run(["cp", "-al", f"{APP}/engines/{A}", f"{APP}/engines/{B}"], check=True)      # the "newer" one for later
    warm(A)
    warm(B)

    print("the first start")
    v = start("--version")
    out = v.communicate(timeout=60)[0]
    ok("--version says what it is", f"DadsFam Browser {VERSION}," in out and "engine " + NEW in out, out)
    start()
    b = attach()
    at = b.js(WHERE)
    ok("the engine runs from its own folder", at[0] == A, at)
    ok("with the profile in the usual place", at[1].lower() == Z(DATA + "/Profile").lower(), at)
    ok("no crash reports go to Mozilla", at[2] == "1", at)
    ok("our window is there", b.js("return document.documentElement.hasAttribute('dadsfam')"))

    print("an update while it is open")
    open(APP + "/current", "w").write(B + "\n")
    open(APP + "/status", "w").write(f"state=ok\nstep=\npercent=100\nengine={NEW}\nlayer=2.0.0\nlevel=full\nwhen={int(time.time())}\nmessage=\n")
    b.js("gBrowser.addTrustedTab(arguments[0])", SITE + "/one")
    ok("the open one goes on", has_tab(b, SITE + "/one") and b.js(WHERE)[0] == A, (b.js(WHERE), b.js(TABS)))
    UP = "const { updates } = ChromeUtils.importESModule('resource://dadsfam/ui/updates.sys.mjs'); "
    b.ajs(UP + "await updates.look();")
    ok("it notices the newer one", b.js(UP + "return updates.state.ready") is True)
    tabs, old = b.js(TABS), b.js(WHERE)[3]
    b.js(UP + "setTimeout(() => updates.restart(), 300)")
    b.sock.close()
    time.sleep(6)
    b = attach()
    at = b.js(WHERE)
    ok("after the restart the newer one is open", at[0] == B and at[3] != old, at)
    ok("with the same tabs", sorted(b.js(TABS)) == sorted(tabs), (tabs, b.js(TABS)))

    b.ajs(UP + "await updates.look();")
    ok("and has nothing left to say", b.js(UP + "return updates.state.ready") is False)

    print("looking for updates while it is open")
    facts = lambda: dict(l.split("=", 1) for l in open(APP + "/status").read().split("\n") if "=" in l)
    long_ago = int(time.time()) - 5 * 3600
    open(APP + "/status", "w").write(f"state=ok\nstep=\npercent=100\nengine={NEW}\nlayer=2.0.0\nlevel=full\nwhen={long_ago}\nmessage=\n")
    b.ajs(UP + "await updates.look();")
    end = time.time() + 60
    while time.time() < end and (int(facts().get("when", 0)) == long_ago or facts().get("state") != "ok"):
        time.sleep(1)
    ok("the browser asks our program to look, and it does", int(facts().get("when", 0)) > long_ago + 4 * 3600 and facts()["state"] == "ok", (facts(), log()[-400:]))
    ok("the engine in use stays, it is the newest", open(APP + "/current").read().strip() == B)

    b.sock.close()
finally:
    subprocess.run(["wineserver", "-k"])
    if wrong:
        print(log()[-1500:])
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong" + "".join(f"\n  - {w}" for w in wrong))
sys.exit(bool(wrong))
