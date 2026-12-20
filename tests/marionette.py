"""A tiny client for the engine's own remote control (Marionette), used only by the tests."""
import base64
import json
import os
import socket
import subprocess
import time


class BrowserError(Exception):
    pass


class Browser:
    """Starts one browser with a throwaway profile and talks to it."""

    def __init__(self, engine, profile, args=(), port=None, env=None, size=(1400, 880), log=None, binary=None,
                 prefs=None):
        self.engine, self.profile = str(engine), str(profile)
        self.port = port or self._free_port()
        os.makedirs(self.profile, exist_ok=True)
        with open(os.path.join(self.profile, "user.js"), "a") as f:
            f.write(f'user_pref("marionette.port", {self.port});\n')
            f.write('user_pref("remote.prefs.recommended", false);\n')   # the browser as people get it
            for k, v in (prefs or {}).items():
                f.write(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n")
        # The second one lets the tests look inside the browser's own window; a normal start never sets it.
        e = dict(os.environ, MOZ_CRASHREPORTER_DISABLE="1", MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1", **(env or {}))
        cmd = [binary or os.path.join(self.engine, "firefox"), "--marionette", "--name", "dadsfam-browser",
               "--class", "dadsfam-browser", "-profile", self.profile, "-width", str(size[0]), "-height", str(size[1]),
               *args]
        self.t0 = time.time()
        self.logfile = open(log, "ab") if log else subprocess.DEVNULL
        self.proc = subprocess.Popen(cmd, env=e, stdout=self.logfile, stderr=self.logfile)
        self.sock, self.buf, self.n = None, b"", 0
        self._connect()
        self.cmd("WebDriver:NewSession", {"acceptInsecureCerts": False, "unhandledPromptBehavior": "ignore"})
        self.chrome()

    @staticmethod
    def _free_port():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        return p

    @classmethod
    def attach(cls, port, proc=None):
        """Talks to a browser that something else has started (with MOZ_MARIONETTE=1 and marionette.port in its profile)."""
        b = cls.__new__(cls)
        b.port, b.proc, b.logfile = port, proc, subprocess.DEVNULL
        b.sock, b.buf, b.n = None, b"", 0
        b._connect()
        b.cmd("WebDriver:NewSession", {"acceptInsecureCerts": False, "unhandledPromptBehavior": "ignore"})
        b.chrome()
        return b

    def _connect(self):
        end = time.time() + 60
        while time.time() < end:
            if self.proc and self.proc.poll() is not None:
                raise BrowserError(f"the browser stopped by itself (exit {self.proc.returncode})")
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=90)
                self._read()                       # its hello
                return
            except OSError:
                time.sleep(0.1)
        raise BrowserError("the browser never answered")

    def _read(self):
        while b":" not in self.buf:
            d = self.sock.recv(65536)
            if not d:
                raise BrowserError("the browser hung up")
            self.buf += d
        n, rest = self.buf.split(b":", 1)
        n = int(n)
        while len(rest) < n:
            d = self.sock.recv(1 << 20)
            if not d:
                raise BrowserError("the browser hung up")
            rest += d
        self.buf = rest[n:]
        return json.loads(rest[:n])

    def cmd(self, name, params=None):
        self.n += 1
        msg = json.dumps([0, self.n, name, params or {}]).encode()
        self.sock.sendall(str(len(msg)).encode() + b":" + msg)
        while True:
            kind, n, err, res = self._read()
            if n == self.n:
                break
        if err:
            raise BrowserError(f"{name}: {err.get('error')}: {err.get('message')}\n{err.get('stacktrace', '')[:800]}")
        return res.get("value") if isinstance(res, dict) and "value" in res else res

    def chrome(self):
        self.cmd("Marionette:SetContext", {"value": "chrome"})

    def content(self):
        self.cmd("Marionette:SetContext", {"value": "content"})

    def js(self, script, *args):
        """Run script in the browser window (chrome), return its value."""
        return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args), "sandbox": "system",
                                                    "newSandbox": False})

    def ajs(self, script, *args, timeout=30000):
        """The same for code that uses await; the script's return value comes back."""
        self.cmd("WebDriver:SetTimeouts", {"script": timeout})
        body = ("const done = arguments[arguments.length - 1]; const args = [...arguments].slice(0, -1);"
                "(async function() {" + script + "}).apply(this, args).then(v => done({ok: v === undefined ? null : v}),"
                " e => done({err: String(e) + '\\n' + (e && e.stack || '')}));")
        r = self.cmd("WebDriver:ExecuteAsyncScript", {"script": body, "args": list(args), "sandbox": "system",
                                                      "newSandbox": False})
        if r and "err" in r:
            raise BrowserError(r["err"])
        return r and r["ok"]

    def go(self, url, wait=None):
        """Open a page in the current tab."""
        self.ajs("""
            const [url, limit] = arguments;
            const b = gBrowser.selectedBrowser;
            const done = new Promise(res => {
              const l = { onStateChange(br, wp, req, flags) {
                if (br === b && wp.isTopLevel && (flags & Ci.nsIWebProgressListener.STATE_STOP) &&
                    (flags & Ci.nsIWebProgressListener.STATE_IS_WINDOW)) { gBrowser.removeTabsProgressListener(l); res(); } } };
              gBrowser.addTabsProgressListener(l);
              setTimeout(() => { try { gBrowser.removeTabsProgressListener(l); } catch (e) {} res(); }, limit);
            });
            b.fixupAndLoadURIString(url, { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
            await done;""", url, int((wait or 12) * 1000))

    def wait(self, script, timeout=15, every=0.1):
        end = time.time() + timeout
        while time.time() < end:
            v = self.js(script)
            if v:
                return v
            time.sleep(every)
        raise BrowserError(f"waited too long for: {script[:120]}")

    def picture(self, path):
        """The browser window as the engine draws it (pop-ups aren't in it: use a screen picture for those)."""
        data = self.cmd("WebDriver:TakeScreenshot", {"full": True, "hash": False})
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))

    def errors(self):
        """What the browser console holds about our own files."""
        return self.js("""
            const out = [];
            for (const m of Services.console.getMessageArray()) {
              const t = String(m.message || m);
              if (/dadsfam|DadsFam/.test(t)) out.push(t.slice(0, 600));
            }
            return out;""")

    def quit(self):
        try:
            self.cmd("Marionette:Quit", {"flags": ["eForceQuit"]})
        except (BrowserError, OSError):
            pass
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if self.logfile is not subprocess.DEVNULL:
            self.logfile.close()
