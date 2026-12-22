#!/usr/bin/env python3
"""DadsFam Browser updating itself all the way, on a computer where it is installed from a package:

    tests/test_update_e2e.py RELEASE STANDIN

Run it as an ordinary user, on a test computer (a container) where DadsFam Browser was installed with the package manager
from a build that trusts a throwaway test key, and where its engine is in /opt/dadsfam-browser. RELEASE is a folder with
the newer version's files, SHA256SUMS and SHA256SUMS.sig (made with the test key). STANDIN is a small program that takes the
place of pkexec's password window, for instance one that runs `sudo -n "$@"` with a sudo rule for the update helper only.
The stand-in answers the way GitHub does (tests/fake_github.py): every download is a 302 on to its file store.
What happens is what a person sees: the browser finds the newer version by itself, the menu says so, Update now in
Settings is pressed with a real click, the helper checks it all once more as the administrator, the package manager
installs it, the engine gets the new layer, and the browser says to restart. Started again, it is the new version.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import Browser  # noqa: E402

RELEASE, STANDIN = sys.argv[1:3]
ENGINE = "/opt/dadsfam-browser/engine"
U = 'const { updater, VERSION } = ChromeUtils.importESModule("resource://dadsfam/ui/updater.sys.mjs");'
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("right  " if ok else "WRONG  ") + name + ("" if ok else f"   ({str(detail)[:400]})"), flush=True)


def installed():
    for cmd in (["rpm", "-q", "--qf", "%{VERSION}", "dadsfam-browser"], ["pacman", "-Q", "dadsfam-browser"]):
        if shutil.which(cmd[0]):
            out = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
            return out.split()[-1].rsplit("-", 1)[0] if cmd[0] == "pacman" else out
    return ""


def main():
    new = next(n for n in os.listdir(RELEASE) if n.endswith((".rpm", ".pkg.tar.zst"))).split("-")[2]
    before, engine_before = installed(), os.path.realpath(ENGINE)
    tmp = tempfile.mkdtemp()
    log = os.path.join(tmp, "requests.log")
    server = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "fake_github.py"), RELEASE, new], stdout=subprocess.PIPE, text=True,
                              env=dict(os.environ, FAKE_GITHUB_LOG=tmp))
    try:
        port, files = int(server.stdout.readline()), int(server.stdout.readline())
        run(tmp, log, port, files, new, before, engine_before)
    finally:
        server.terminate()
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{sum(results)} of {len(results)} right")
    sys.exit(0 if all(results) else 1)


def run(tmp, log, port, files, new, before, engine_before):
    env = dict(os.environ, DADSFAM_UPDATE_TEST=f"http://127.0.0.1:{port}", DADSFAM_UPDATE_TEST_FILES=f"http://127.0.0.1:{files}",
               DADSFAM_UPDATE_TEST_RUN=STANDIN, HOME=tmp)
    prefs = {"browser.shell.checkDefaultBrowser": False, "dadsfam.update.last": 0}
    print(f"installed {before}, offered {new}, engine {engine_before}", flush=True)
    b = Browser(ENGINE, os.path.join(tmp, "profile"), env=env, prefs=prefs, size=(1300, 860))
    try:
        b.chrome()
        r = b.js(U + "return [VERSION, Services.dirsvc.get('GreD', Ci.nsIFile).path]")
        check("the browser that runs is the installed one", r[0] == before and r[1].startswith("/opt/dadsfam-browser/"), r)
        found = b.wait(U + "return updater.state.phase == 'found' && updater.state.release?.version", timeout=60)
        check("it finds the newer version by itself", found == new, found)
        kind = b.ajs(U + "return await updater.installedBy();")
        check("it knows how it was installed", kind in ("rpm", "pacman"), kind)
        # Settings > About, the card's own button, with a real click
        r = b.ajs("""
          window.openPreferences('paneAbout');
          let card = null;
          for (let i = 0; i < 60 && !card; i++) {
            await new Promise(r => setTimeout(r, 250));
            const doc = gBrowser.selectedBrowser.contentDocument;
            card = [...(doc?.querySelectorAll('[data-dadsfam=updates]') || [])].find(c => c.getBoundingClientRect().height > 0);
          }
          const button = card && [...card.querySelectorAll('button')].find(x => x.textContent == 'Update now');
          if (!button) return { pressed: false, words: card?.innerText };
          button.scrollIntoView({ block: 'center' });
          await new Promise(r => setTimeout(r, 300));
          // a click on the screen where the button is: the page's place in the window, plus the button's place in the page
          const box = button.getBoundingClientRect(), page = gBrowser.selectedBrowser.getBoundingClientRect();
          const x = page.left + box.left + box.width / 2, y = page.top + box.top + box.height / 2;
          for (const t of ['mousedown', 'mouseup'])
            window.synthesizeMouseEvent(t, x, y, { button: 0, buttons: t == 'mousedown' ? 1 : 0, clickCount: 1 },
                                        { isDOMEventSynthesized: true, isWidgetEventSynthesized: false, isAsyncEnabled: false });
          return { pressed: true };
        """, timeout=30000)
        check("Update now is there in Settings, and pressed", r.get("pressed"), r)
        end = b.wait(U + "return ['restart', 'problem'].includes(updater.state.phase) || (updater.state.phase == 'found' && updater.state.message) ? [updater.state.phase, updater.state.message] : null", timeout=900)
        check("the update goes through and the browser says to restart", end and end[0] == "restart", end)
        after = installed()
        check(f"the package manager says {new} is installed", after == new, after)
        check("the engine got the new layer in a folder of its own", os.path.realpath(ENGINE) != engine_before, os.path.realpath(ENGINE))
        r = b.ajs("""
          await window.DadsFamMenu.open(false);
          await new Promise(r => setTimeout(r, 400));
          const t = [...window.DadsFamMenu.body.querySelectorAll('.df-notices button')].map(b => b.textContent);
          window.DadsFamMenu.close();
          return t;
        """)
        check("the menu says to restart", any("estart" in t for t in r), r)
        asked = open(log).read()
        check("only the release, its list, its signature and its package were fetched",
              all(x in asked for x in ("/releases/latest", "/SHA256SUMS", "/SHA256SUMS.sig")) and ".exe" not in asked, asked[-600:])
        check("each through GitHub's 302 to its file store, with no cookie or password",
              "/github-production-release-asset/" in asked and "\nCOOKIE" not in asked and "\nAUTH" not in asked, asked[-600:])
    finally:
        b.quit()
    b = Browser(ENGINE, os.path.join(tmp, "profile"), env=env, prefs=prefs, size=(1300, 860))
    try:
        b.chrome()
        r = b.js(U + "return VERSION")
        check(f"started again, it is DadsFam Browser {new}", r == new, r)
        time.sleep(3)
        phase = b.js(U + "return updater.state.phase")
        check("and it doesn't offer the same update again", phase in ("idle", "checking", "newest"), phase)
    finally:
        b.quit()


if __name__ == "__main__":
    main()
