#!/usr/bin/env python3
"""DadsFam Browser's own updates, inside the browser, against a small stand-in for GitHub on this computer.

    tests/test_release_update.py ENGINE TEST_KEY OTHER_KEY

ENGINE has to carry a layer that was built with DFB_RELEASE_KEY=<public half of TEST_KEY> (both keys are throwaway
Ed25519 keys made for the test; OTHER_KEY plays somebody else's). Nothing is installed: a small script stands in for
pkexec and the installer, and writes down what it was given. What is checked:
  - the daily look happens by itself, finds a newer version, and says nothing to GitHub when it is switched off,
  - versions, checksum lists, signatures and the Windows installer's own version are judged right,
  - an update is only handed over when the signature, the checksum and the addresses are all right, and every wrong
    case stops before anything runs: a changed package, a changed list, another key, a detour to another address,
    a closed password window, a package manager that says no,
  - every download comes the way GitHub sends it: a 302 on to a signed address in its file store. Steps on are followed
    up to five, each one checked: another address, an address without a secure connection, or a sixth step is refused,
    and no cookie or password ever goes along,
  - GitHub answers that are wrong in other ways (older, odd tag, draft, too big, an error, files elsewhere, an address
    that has run out), and GitHub's rate limits, said in plain words, after which the daily look simply tries again later,
  - the card in Settings, the switch, and the line in the menu.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from marionette import Browser  # noqa: E402

ENGINE, KEY, OTHER = sys.argv[1:4]
# the "newer version" on the pretend GitHub: this one with its last number one up (3.0.0 -> 3.0.1)
_v = open(os.path.join(ROOT, "VERSION")).read().strip().split(".")
NEW = ".".join(_v[:-1] + [str(int(_v[-1]) + 1)])
U = 'const { updater, compare, sumFor, signedByUs, setupSays, keyId, assetName, refusal, VERSION } = ChromeUtils.importESModule("resource://dadsfam/ui/updater.sys.mjs");'
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("ok    " if ok else "WRONG ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def public(key, to):
    subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", to], check=True)
    return to


def utf16(text):
    return text.encode("utf-16le")


def make_release(folder, key, pub):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    with open(os.path.join(folder, f"dadsfam-browser-{NEW}-1.x86_64.rpm"), "wb") as f:
        f.write(b"not really an rpm " + os.urandom(4096))
    with open(os.path.join(folder, f"dadsfam-browser-{NEW}-1-x86_64.pkg.tar.zst"), "wb") as f:
        f.write(b"not really a pacman package " + os.urandom(4096))
    with open(os.path.join(folder, f"DadsFam-Browser-Setup-{NEW}.exe"), "wb") as f:
        f.write(b"MZ" + os.urandom(2000) + utf16("ProductName\0DadsFam Browser\0\0") + utf16("ProductVersion\0" + NEW + "\0") + os.urandom(999))
    subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "sign_release.py"), folder, key, "--public", pub], check=True,
                   capture_output=True)


def tls_server(tmp):
    """A server on this computer whose certificate nobody signed, as a stand-in for a connection that can't be checked."""
    import http.server
    import ssl
    import threading
    cert, key = os.path.join(tmp, "tls.crt"), os.path.join(tmp, "tls.key")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", key,
                    "-out", cert, "-days", "2", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)

    class Quiet(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(500)
            self.end_headers()

    class Server(http.server.ThreadingHTTPServer):
        def handle_error(self, request, address):
            pass                                        # the browser hangs up when it sees the certificate: that's the point

    srv = Server(("127.0.0.1", 0), Quiet)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1], srv


def main():
    tmp = tempfile.mkdtemp(prefix="dfb-update-")
    for k in (KEY, OTHER):
        os.chmod(k, 0o600)
    pub, other_pub = public(KEY, os.path.join(tmp, "test.pub")), public(OTHER, os.path.join(tmp, "other.pub"))
    rel = os.path.join(tmp, "release")
    make_release(rel, KEY, pub)
    log, seen = os.path.join(tmp, "requests.log"), os.path.join(tmp, "seen")
    server = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "fake_github.py"), rel, NEW], stdout=subprocess.PIPE, text=True)
    port, files = int(server.stdout.readline()), int(server.stdout.readline())
    # stands in for pkexec and the installer: writes down its arguments, keeps a copy of the files, answers with run-exit
    runner = os.path.join(tmp, "runner.sh")
    with open(runner, "w") as f:
        f.write(f"""#!/bin/bash
mkdir -p {seen}
printf '%s\\n' "$@" > {seen}/args
for a in "$@"; do [ -f "$a" ] && cp -- "$a" {seen}/; done
code=$(cat {tmp}/run-exit 2>/dev/null || echo 0)
[ "$code" = 7 ] && echo "The package manager couldn't install the update."
[ "$code" = 3 ] && echo "The update isn't signed with DadsFam's key. Nothing was installed."
exit $code
""")
    os.chmod(runner, 0o755)
    env = dict(os.environ, HOME=tmp, DADSFAM_UPDATE_TEST=f"http://127.0.0.1:{port}", DADSFAM_UPDATE_TEST_FILES=f"http://127.0.0.1:{files}",
               DADSFAM_UPDATE_TEST_KIND="rpm",
               DADSFAM_UPDATE_TEST_RUN=runner, XDG_CACHE_HOME=os.path.join(tmp, "cache"))
    # new-store.githubusercontent.com stands for a file store GitHub might move to: here it is this computer, where nothing answers
    prefs = {"browser.shell.checkDefaultBrowser": False, "browser.startup.homepage_override.mstone": "ignore",
             "network.dns.localDomains": "new-store.githubusercontent.com"}
    b = Browser(ENGINE, os.path.join(tmp, "profile"), env=env, prefs=prefs, size=(1300, 860))
    try:
        b.chrome()
        # ---- the daily look, by itself
        phase = b.wait(U + "return updater.state.phase == 'found' && updater.state.release?.version", timeout=40)
        check("the daily look finds the newer version by itself", phase == NEW, phase)
        st = b.js(U + "return { manual: updater.state.manual, asset: updater.state.release?.asset?.name, v: VERSION, last: updater.last }")
        check("it picks the file for this kind of system", st["asset"] == f"dadsfam-browser-{NEW}-1.x86_64.rpm" and st["manual"] is False, st)
        check("and remembers when it looked", st["last"] > time.time() - 600, st)
        version = st["v"]

        # ---- judging what comes
        r = b.js(U + """return [compare('2.1.1', '2.1.0'), compare('2.1.0', '2.1.0'), compare('2.0.9', '2.1.0'), compare('10.0.0', '9.9.9'),
                 compare('2.1', '2.1.0'), compare('2.1.0-rc1', '2.0.0'), assetName('pacman', '2.1.1'), assetName('exe', '2.1.1')]""")
        check("versions are compared as numbers", r[:6] == [1, 0, -1, 1, -1, -1], r)
        check("file names for Arch and Windows", r[6:] == ["dadsfam-browser-2.1.1-1-x86_64.pkg.tar.zst", "DadsFam-Browser-Setup-2.1.1.exe"], r)
        places = [("https://api.github.com/repos/x", False, True), ("https://github.com/x", False, True),
                  ("https://release-assets.githubusercontent.com/x", False, False),        # never the first address
                  ("https://release-assets.githubusercontent.com/x", True, True), ("https://objects.githubusercontent.com/x", True, True),
                  ("https://new-store.githubusercontent.com/x", True, True), ("https://a.b.githubusercontent.com/x", True, True),
                  ("https://github.com/x", True, True), ("https://api.github.com/x", True, True),
                  ("https://githubusercontent.com/x", True, False), ("https://githubusercontent.com.evil.example/x", True, False),
                  ("https://evilgithubusercontent.com/x", True, False), ("https://github.com.evil.example/x", True, False),
                  ("https://evil.example/x", True, False), ("http://release-assets.githubusercontent.com/x", True, False),
                  ("http://github.com/x", False, False), ("https://release-assets.githubusercontent.com:8443/x", True, False),
                  ("https://u:p@release-assets.githubusercontent.com/x", True, False), ("https://github.com:444/x", False, False)]
        r = b.js(U + "return arguments[0].map(([a, step]) => refusal(Services.io.newURI(a), step) == '')", [[a, st] for a, st, _ in places])
        check("first GitHub's API or github.com; on from there also any name under githubusercontent.com, over HTTPS, without "
              "a port or a name and password; never a look-alike", r == [w for _, _, w in places],
              [(a, st) for (a, st, w), g in zip(places, r) if g != w])
        sums = open(os.path.join(rel, "SHA256SUMS")).read()
        sig = open(os.path.join(rel, "SHA256SUMS.sig")).read()
        rpm = f"dadsfam-browser-{NEW}-1.x86_64.rpm"
        want = [ln.split()[0] for ln in sums.splitlines() if ln.endswith(rpm)][0]
        r = b.js(U + """const [sums, rpm] = arguments;
          return [sumFor(sums, rpm), sumFor(sums, 'nothing.rpm'), sumFor(sums + sums.split('\\n')[0] + '\\n', sums.split('\\n')[0].split('  ')[1]),
                  sumFor(sums + 'not a checksum line\\n', rpm)]""", sums, rpm)
        check("the checksum list gives the package's checksum", r[0] == want, r)
        check("a missing name, a name twice and a bad line give nothing", r[1:] == [None, None, None], r)
        other_raw = subprocess.run(["openssl", "pkey", "-pubin", "-in", other_pub, "-outform", "DER"], capture_output=True, check=True).stdout[-32:]
        import base64
        r = b.ajs(U + """const [sums, sig, other] = args; const bytes = new TextEncoder().encode(sums);
          const bad = new TextEncoder().encode(sums.replace(/^./, c => c == '0' ? '1' : '0'));
          return [await signedByUs(bytes, sig), await signedByUs(bad, sig), await signedByUs(bytes, sig, [other]),
                  await signedByUs(bytes, 'ed25519 0000000000000000 ' + sig.split(' ')[2]), await signedByUs(bytes, 'nonsense'),
                  await signedByUs(bytes, '')]""", sums, sig, base64.b64encode(other_raw).decode())
        check("DadsFam's signature is accepted", r[0] is True, r)
        check("a changed list, another key, a wrong key number and nonsense are refused", r[1:] == [False] * 5, r)
        exe = open(os.path.join(rel, f"DadsFam-Browser-Setup-{NEW}.exe"), "rb").read()
        r = b.js(U + "const [bytes, v] = arguments; const a = new Uint8Array(bytes); return [setupSays(a, v), setupSays(a, '2.1.2'), setupSays(new Uint8Array(4000), v)]",
                 list(exe), NEW)
        check("the Windows installer has to name itself and this version", r == [True, False, False], r)

        # ---- installing: the right case
        def install(expect_phase, words, ran, name):
            if os.path.exists(seen):
                shutil.rmtree(seen)
            r = b.ajs(U + "await updater.check(); const ok = await updater.install(); return { ok, phase: updater.state.phase, message: updater.state.message }", timeout=60000)
            did = os.path.exists(os.path.join(seen, "args"))
            check(name, r["phase"] == expect_phase and words in r["message"] and did == ran, f"{r} handed over: {did}")
            return r

        install("restart", "is installed", True, "a good update is handed to the package manager, and a restart is offered")
        args = open(os.path.join(seen, "args")).read().split("\n")
        check("with the helper and the three files", args[0] == "/usr/libexec/dadsfam-browser/install-update" and args[1].endswith(rpm)
              and args[2].endswith("/SHA256SUMS") and args[3].endswith("/SHA256SUMS.sig"), args)
        same = open(os.path.join(seen, rpm), "rb").read() == open(os.path.join(rel, rpm), "rb").read() and \
            open(os.path.join(seen, "SHA256SUMS")).read() == sums
        check("the files handed over are exactly the release's", same)
        check("the download folder is cleared afterwards", not os.path.exists(os.path.join(tmp, "cache", "dadsfam-browser", "updates")))
        asked = open(log).read().split("\n")
        check("each file came the way GitHub sends it: a 302 from github.com, then from the file store",
              any(ln.endswith(f"/releases/download/v{NEW}/{rpm}") for ln in asked)
              and any(ln.startswith("/github-production-release-asset/") and f"filename%3D{rpm}" in ln for ln in asked), asked[-8:])
        check("no cookie or password was ever sent", not any(ln.startswith(("COOKIE", "AUTH")) for ln in asked),
              [ln for ln in asked if ln.startswith(("COOKIE", "AUTH"))][:3])
        mode = None

        # ---- installing: every wrong case stops before anything runs
        good = open(os.path.join(rel, rpm), "rb").read()
        with open(os.path.join(rel, rpm), "wb") as f:
            f.write(good[:-1] + bytes([good[-1] ^ 1]))
        install("problem", "doesn't match its checksum", False, "a changed package is refused")
        h = __import__("hashlib").sha256(open(os.path.join(rel, rpm), "rb").read()).hexdigest()
        with open(os.path.join(rel, "SHA256SUMS"), "w") as f:
            f.write("\n".join(f"{h}  {rpm}" if ln.endswith(rpm) else ln for ln in sums.splitlines()) + "\n")
        install("problem", "isn't signed with DadsFam's key", False, "a checksum list that was changed to fit is refused")
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "sign_release.py"), rel, OTHER, "--public", other_pub], check=True, capture_output=True)
        install("problem", "isn't signed with DadsFam's key", False, "a release signed with another key is refused")
        make_release(rel, KEY, pub)
        with open(os.path.join(rel, "control.json"), "w") as f:
            json.dump({"redirect": "https://downloads.example.com/x"}, f)
        install("problem", "isn't GitHub's", False, "a download sent on to another address is refused")
        for control, phase, words, ran, name in [
            ({"second_hop": "https://downloads.example.com/x"}, "problem", "isn't GitHub's", False,
             "a second step on, from GitHub's file store to another address, is refused"),
            ({"downgrade": True}, "problem", "without a secure connection (http://release-assets.githubusercontent.com)", False,
             "a step on to GitHub's file store without a secure connection (http://) is refused"),
            ({"expired": True}, "problem", "GitHub answered 403", False, "an address from GitHub that has run out is said, not used"),
            ({"hops": 6}, "problem", "more than 5 times", False, "a sixth step on is refused"),
            ({"hops": 5}, "restart", "is installed", True, "five steps on are still followed"),
            ({"redirect": "https://githubusercontent.com.evil.example/x"}, "problem", "isn't GitHub's (githubusercontent.com.evil.example)",
             False, "a step on to a look-alike (githubusercontent.com.evil.example) is refused"),
            ({"redirect": "https://evilgithubusercontent.com/x"}, "problem", "isn't GitHub's (evilgithubusercontent.com)", False,
             "and to another (evilgithubusercontent.com)"),
            ({"redirect": "http://new-store.githubusercontent.com/x"}, "problem", "without a secure connection (http://new-store.githubusercontent.com)",
             False, "a new file store of GitHub's without a secure connection (http://) is refused"),
            ({"redirect": "https://new-store.githubusercontent.com/x"}, "problem", "The update didn't work: no answer from GitHub.", False,
             "a new file store of GitHub's (new-store.githubusercontent.com, here this computer, where nothing answers) is asked, not refused"),
            ({"missing": f"dadsfam-browser-{NEW}-1.x86_64.rpm"}, "problem",
             "The update didn't work: one of the update's files wasn't found on GitHub. Nothing was changed.", False,
             "a file of the release that isn't there is said as that, not as a missing release page"),
            ({"missing": "SHA256SUMS"}, "problem", "one of the update's files wasn't found on GitHub", False, "the same for the checksum list"),
        ]:
            with open(os.path.join(rel, "control.json"), "w") as f:
                json.dump(control, f)
            install(phase, words, ran, name)
        os.remove(os.path.join(rel, "control.json"))
        open(os.path.join(tmp, "run-exit"), "w").write("126")
        install("found", "password window was closed", True, "a closed password window changes nothing, and Update can be pressed again")
        open(os.path.join(tmp, "run-exit"), "w").write("127")
        r = install("problem", "didn't let the update be installed from here", True,
                    "no password window at all (pkexec 127) is said as it is, not as a closed window")
        line = r["message"].split("type this in a Terminal: ", 1)[-1]
        parts = line.split('"')
        given = [parts[i] for i in (1, 3, 5)] if len(parts) >= 7 else []
        check("with the line to type, which names the helper and the three files, still there",
              line.startswith("pkexec /usr/libexec/dadsfam-browser/install-update ") and len(given) == 3 and all(os.path.isfile(f) for f in given)
              and given[0].endswith("/" + rpm) and given[1].endswith("/SHA256SUMS") and given[2].endswith("/SHA256SUMS.sig"), line)
        open(os.path.join(tmp, "run-exit"), "w").write("7")
        r = install("problem", "package manager couldn't install", True, "what the helper says goes on to the card")
        check("in one clean sentence", r["message"] == "The update didn't work: The package manager couldn't install the update. Nothing was changed.", r["message"])
        open(os.path.join(tmp, "run-exit"), "w").write("3")
        r = install("problem", "signed with DadsFam's key", True, "the helper's own refusal goes on to the card too")
        check("without saying twice that nothing was changed",
              r["message"] == "The update didn't work: The update isn't signed with DadsFam's key. Nothing was installed.", r["message"])
        os.remove(os.path.join(tmp, "run-exit"))

        # ---- GitHub answers that are wrong in other ways
        for control, expect, words, name in [
            ({"tag": f"v{version}"}, "newest", "newest", "the same version: nothing to do"),
            ({"tag": "v2.0.0"}, "newest", "newest", "an older version: nothing to do"),
            ({"tag": "nightly"}, "problem", "doesn't look like", "an odd tag is refused"),
            ({"draft": True}, "problem", "doesn't look like", "a draft is refused"),
            ({"big": True}, "problem", "bigger than", "an answer that is too big is refused"),
            ({"status": 500}, "problem", "answered 500", "an error is reported"),
            ({"status": 404}, "problem", "Couldn't look for updates: DadsFam's release page wasn't found on GitHub. It looks again tomorrow.",
             "no release page on GitHub is said as it is, not as the newest version"),
            ({"url_prefix": "https://downloads.example.com/"}, "found", "aren't all there", "files that aren't on GitHub aren't used"),
            ({"ratelimit": "primary"}, "problem", "Couldn't look for updates: GitHub is busy: it has had too many questions from this internet "
             "address, and asks to wait about 25 minutes. It looks again by itself.", "GitHub's hourly limit, used up, is said in plain words, with when"),
            ({"ratelimit": "secondary"}, "problem", "asks to wait about 2 minutes. It looks again by itself.", "GitHub's other limit (429) too"),
        ]:
            with open(os.path.join(rel, "control.json"), "w") as f:
                json.dump(control, f)
            r = b.ajs(U + "await updater.check(); return { phase: updater.state.phase, message: updater.state.message, manual: updater.state.manual }")
            check(name, r["phase"] == expect and words in r["message"] and (expect != "found" or r["manual"]), r)
        # ---- a daily look that gets no good answer keeps an update that was found before
        if os.path.exists(os.path.join(rel, "control.json")):
            os.remove(os.path.join(rel, "control.json"))
        r = b.ajs(U + "await updater.check(); return { phase: updater.state.phase, message: updater.state.message }")
        found = r
        for control, name in [({"status": 500}, "an error"), ({"ratelimit": "primary"}, "GitHub busy")]:
            with open(os.path.join(rel, "control.json"), "w") as f:
                json.dump(control, f)
            r = b.ajs(U + """await updater.check({ quiet: true });
              return { phase: updater.state.phase, message: updater.state.message, v: updater.state.release?.version }""")
            check(f"a daily look that gets {name} keeps the update found before", found["phase"] == "found" and
                  r == {"phase": "found", "message": found["message"], "v": NEW}, (found, r))
        r = b.ajs("""
          await window.DadsFamMenu.open(false);
          await new Promise(r => setTimeout(r, 400));
          const t = [...window.DadsFamMenu.body.querySelectorAll('.df-notices button')].map(b => b.textContent);
          window.DadsFamMenu.close();
          return t;
        """)
        check("and the menu still says it is ready", any(f"DadsFam Browser {NEW} is ready" in t for t in r), r)
        with open(os.path.join(rel, "control.json"), "w") as f:
            json.dump({"status": 404}, f)
        r = b.ajs(U + "await updater.check({ quiet: true }); return { phase: updater.state.phase, release: updater.state.release }")
        check("but when GitHub no longer knows the release page, it isn't offered any more", r == {"phase": "idle", "release": None}, r)
        os.remove(os.path.join(rel, "control.json"))

        # ---- told to wait: the daily look waits as long as GitHub says, and longer each time in a row
        P = "const P = Services.prefs; "
        b.js(P + "P.clearUserPref('dadsfam.update.wait'); P.clearUserPref('dadsfam.update.busy');")
        with open(os.path.join(rel, "control.json"), "w") as f:
            json.dump({"ratelimit": "primary"}, f)
        r = b.ajs(U + P + """const before = updater.last; await updater.check({ quiet: true });
          return { phase: updater.state.phase, message: updater.state.message, same: updater.last == before,
                   wait: P.getIntPref('dadsfam.update.wait', 0) - Date.now() / 1000, busy: P.getIntPref('dadsfam.update.busy', 0) }""")
        check("the daily look, told to wait, says nothing", r["phase"] == "idle" and r["message"] == "" and r["same"], r)
        check("and waits an hour, the least it waits (GitHub said 25 minutes)", 3500 < r["wait"] <= 3600 and r["busy"] == 1, r)
        apis = lambda: sum(1 for ln in open(log).read().split("\n") if ln.startswith("/repos/"))
        def daily(prefs_js):
            n = apis()
            b.js(U + P + prefs_js + " updater.every = true;")
            time.sleep(2)
            b.wait(U + "return !updater.state.busy", timeout=20)
            return apis() - n
        check("while it waits, the daily look doesn't ask GitHub, even when a day has gone by", daily("P.setIntPref('dadsfam.update.last', 0);") == 0)
        r = b.ajs(U + P + """await updater.check({ quiet: true });
          return { wait: P.getIntPref('dadsfam.update.wait', 0) - Date.now() / 1000, busy: P.getIntPref('dadsfam.update.busy', 0) }""")
        check("told to wait again, it waits two hours", 7100 < r["wait"] <= 7200 and r["busy"] == 2, r)
        b.js(P + "P.setIntPref('dadsfam.update.busy', 8);")
        r = b.ajs(U + P + """await updater.check({ quiet: true });
          return { wait: P.getIntPref('dadsfam.update.wait', 0) - Date.now() / 1000, busy: P.getIntPref('dadsfam.update.busy', 0) }""")
        check("never longer than a day", 86300 < r["wait"] <= 86400 and r["busy"] == 9, r)
        with open(os.path.join(rel, "control.json"), "w") as f:
            json.dump({"ratelimit": "primary", "reset_in": 30000}, f)
        r = b.ajs(U + P + """P.setIntPref('dadsfam.update.busy', 0); await updater.check({ quiet: true });
          return { wait: P.getIntPref('dadsfam.update.wait', 0) - Date.now() / 1000, message: updater.state.message }""")
        check("and when GitHub says longer than that, as long as GitHub says", 29900 < r["wait"] <= 30000, r)
        os.remove(os.path.join(rel, "control.json"))
        check("once the wait is over, the daily look asks again",
              daily("P.setIntPref('dadsfam.update.last', 0); P.setIntPref('dadsfam.update.wait', Math.floor(Date.now() / 1000) - 5);") == 1)
        r = b.js(P + "return [P.prefHasUserValue('dadsfam.update.wait'), P.prefHasUserValue('dadsfam.update.busy')]")
        check("and GitHub's answer ends the waiting", r == [False, False], r)
        check("a last look or a wait in the future that can't be right (the clock was wrong then) doesn't stop the daily look",
              daily("P.setIntPref('dadsfam.update.last', Math.floor(Date.now() / 1000) + 10 * 86400); "
                    "P.setIntPref('dadsfam.update.wait', Math.floor(Date.now() / 1000) + 10 * 86400);") == 1)
        b.ajs(U + "await updater.check();")
        latest = sum(1 for ln in open(log).read().split("\n") if ln.startswith("/repos/"))
        check("all of this asked GitHub's API fewer than 60 times (its hourly limit)", latest < 60, latest)

        # ---- Settings and the menu
        r = b.ajs("""
          const tab = gBrowser.addTab("about:preferences", { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
          gBrowser.selectedTab = tab;
          let doc, cards = [];
          for (let i = 0; i < 80; i++) {
            await new Promise(r => setTimeout(r, 200));
            doc = tab.linkedBrowser.contentDocument;
            cards = doc ? [...doc.querySelectorAll('[data-dadsfam=updates]')] : [];
            if (cards.length >= 2) break;
          }
          const where = cards.map(c => c.closest('[data-category]')?.getAttribute('data-category'));
          const shown = cards.find(c => c.getBoundingClientRect().height > 0);
          const words = shown ? shown.innerText : '';
          const buttons = shown ? [...shown.querySelectorAll('button')].map(b => b.textContent) : [];
          const box = shown?.querySelector('input[type=checkbox]');
          box?.click();
          const off = Services.prefs.getBoolPref('dadsfam.update.check', true);
          box?.click();
          const on = Services.prefs.getBoolPref('dadsfam.update.check', true);
          const engineBox = [...doc.querySelectorAll('setting-group[groupid=updates]')].some(g => g.getBoundingClientRect().height > 0);
          return { where, words, buttons, off, on, engineBox };
        """, timeout=60000)
        check("Settings has the update card on its first page and on About", "paneAbout" in r["where"] and len(r["where"]) >= 2, r["where"])
        check("the card names the version and what is new", f"DadsFam Browser {version}" in r["words"] and f"Version {NEW}" in r["words"], r["words"][:300])
        check("and offers Update now", "Update now" in r["buttons"], r["buttons"])
        check("its switch turns the daily look off and on", r["off"] is False and r["on"] is True, r)
        check("the engine's own update box is out of the way", r["engineBox"] is False)
        r = b.ajs("""
          await window.DadsFamMenu.open(false);
          await new Promise(r => setTimeout(r, 400));
          const t = [...window.DadsFamMenu.body.querySelectorAll('.df-notices button')].map(b => b.textContent);
          window.DadsFamMenu.close();
          return t;
        """)
        check("the menu says an update is ready", any(f"DadsFam Browser {NEW} is ready" in t for t in r), r)
        errors = [e for e in b.errors() if "DadsFam" in e and "update" not in e.lower()]
        check("nothing else of ours complained", not errors, errors[:3])
        st = b.js("const { DadsFam } = ChromeUtils.importESModule('resource://dadsfam/ui/boot.sys.mjs'); return DadsFam.selfTest();")
        check("refused updates and GitHub's answers don't count as faults of the layer", st["ok"] and not st["problems"], st)
    finally:
        b.quit()

    # ---- a certificate that can't be trusted: the computer's clock is named, as the likeliest cause
    tls_port, tls = tls_server(tmp)
    b = Browser(ENGINE, os.path.join(tmp, "profile-tls"), env=dict(env, DADSFAM_UPDATE_TEST=f"https://127.0.0.1:{tls_port}", DADSFAM_UPDATE_TEST_FILES=""),
                prefs=dict(prefs, **{"dadsfam.update.check": False}), size=(1300, 860))
    try:
        b.chrome()
        r = b.ajs(U + "await updater.check(); return { phase: updater.state.phase, message: updater.state.message }")
        check("a secure connection that can't be checked says to look at the date and time",
              r == {"phase": "problem", "message": "Couldn't look for updates: the secure connection to GitHub couldn't be checked. "
                                                   "Check that this computer's date and time are right."}, r)
    finally:
        b.quit()
        tls.shutdown()

    # ---- switched off: not a word to GitHub, even when a day has gone by
    open(log, "w").close()
    prefs.update({"dadsfam.update.check": False, "dadsfam.update.last": 0})
    b = Browser(ENGINE, os.path.join(tmp, "profile"), env=env, prefs=prefs, size=(1300, 860))
    try:
        b.chrome()
        time.sleep(6)
        asked = [ln for ln in open(log).read().split("\n") if "/releases/latest" in ln]
        check("with the daily look off, GitHub isn't asked", not asked, asked)
        b.js(U + "updater.every = true;")
        time.sleep(3)
        asked = [ln for ln in open(log).read().split("\n") if "/releases/latest" in ln]
        check("switched on again, it looks at once", len(asked) == 1, asked)
    finally:
        b.quit()
        server.terminate()
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{sum(results)} of {len(results)} right")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
