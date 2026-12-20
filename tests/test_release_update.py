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
  - GitHub answers that are wrong in other ways (older, odd tag, draft, too big, an error, files elsewhere),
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
U = 'const { updater, compare, sumFor, signedByUs, setupSays, keyId, assetName, VERSION } = ChromeUtils.importESModule("resource://dadsfam/ui/updater.sys.mjs");'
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


def main():
    tmp = tempfile.mkdtemp(prefix="dfb-update-")
    for k in (KEY, OTHER):
        os.chmod(k, 0o600)
    pub, other_pub = public(KEY, os.path.join(tmp, "test.pub")), public(OTHER, os.path.join(tmp, "other.pub"))
    rel = os.path.join(tmp, "release")
    make_release(rel, KEY, pub)
    log, seen = os.path.join(tmp, "requests.log"), os.path.join(tmp, "seen")
    server = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "fake_github.py"), rel, NEW], stdout=subprocess.PIPE, text=True)
    port = int(server.stdout.readline())
    # stands in for pkexec and the installer: writes down its arguments, keeps a copy of the files, answers with run-exit
    runner = os.path.join(tmp, "runner.sh")
    with open(runner, "w") as f:
        f.write(f"""#!/bin/bash
mkdir -p {seen}
printf '%s\\n' "$@" > {seen}/args
for a in "$@"; do [ -f "$a" ] && cp -- "$a" {seen}/; done
code=$(cat {tmp}/run-exit 2>/dev/null || echo 0)
[ "$code" = 7 ] && echo "The package manager couldn't install the update."
exit $code
""")
    os.chmod(runner, 0o755)
    env = dict(os.environ, HOME=tmp, DADSFAM_UPDATE_TEST=f"http://127.0.0.1:{port}", DADSFAM_UPDATE_TEST_KIND="rpm",
               DADSFAM_UPDATE_TEST_RUN=runner, XDG_CACHE_HOME=os.path.join(tmp, "cache"))
    prefs = {"browser.shell.checkDefaultBrowser": False, "browser.startup.homepage_override.mstone": "ignore"}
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
        os.remove(os.path.join(rel, "control.json"))
        open(os.path.join(tmp, "run-exit"), "w").write("126")
        install("found", "password window was closed", True, "a closed password window changes nothing, and Update can be pressed again")
        open(os.path.join(tmp, "run-exit"), "w").write("7")
        install("problem", "package manager couldn't install", True, "what the helper says goes on to the card")
        os.remove(os.path.join(tmp, "run-exit"))

        # ---- GitHub answers that are wrong in other ways
        for control, expect, words, name in [
            ({"tag": f"v{version}"}, "newest", "newest", "the same version: nothing to do"),
            ({"tag": "v2.0.0"}, "newest", "newest", "an older version: nothing to do"),
            ({"tag": "nightly"}, "problem", "doesn't look like", "an odd tag is refused"),
            ({"draft": True}, "problem", "doesn't look like", "a draft is refused"),
            ({"big": True}, "problem", "bigger than", "an answer that is too big is refused"),
            ({"status": 500}, "problem", "answered 500", "an error is reported"),
            ({"status": 404}, "newest", "newest", "no release on the page yet: nothing to do, and no fault"),
            ({"url_prefix": "https://downloads.example.com/"}, "found", "aren't all there", "files that aren't on GitHub aren't used"),
        ]:
            with open(os.path.join(rel, "control.json"), "w") as f:
                json.dump(control, f)
            r = b.ajs(U + "await updater.check(); return { phase: updater.state.phase, message: updater.state.message, manual: updater.state.manual }")
            check(name, r["phase"] == expect and words in r["message"] and (expect != "found" or r["manual"]), r)
        os.remove(os.path.join(rel, "control.json"))
        b.ajs(U + "await updater.check();")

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
