#!/usr/bin/env python3
"""The start check every engine passes before anybody gets it (linux/check-engine; windows/update.c reads the same answer):
only something missing from the window makes it fail. A complaint is written down and shown, but doesn't decide anything.
One complaint must never cost an engine its layer: at the "plain" level the updater is left out as well, and then no fixed
DadsFam release could come by itself.

    tests/screen.sh 1440x900 tests/test_start_check.py ENGINE [CHECK]

ENGINE: an engine with the whole layer on it (level=full in ENGINE/dadsfam-layer). CHECK: the start check to run, by
default linux/check-engine of this source. First the check's own judgement in a running browser, then CHECK itself on
throwaway copies of ENGINE (hard links, but for the one file changed in each, so ENGINE stays as it is): as it is, with a
layer that complains once at the start, and with one that also hides the address bar.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from marionette import Browser  # noqa: E402

ENGINE = os.path.abspath(sys.argv[1])
CHECK = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(os.path.dirname(HERE), "linux", "check-engine")
T = tempfile.mkdtemp(prefix="dfb-startcheck-")
good, wrong = 0, []


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{str(more)[:900]}]" if more != "" and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


BOOT = "const { DadsFam } = ChromeUtils.importESModule('resource://dadsfam/ui/boot.sys.mjs');"
UTIL = "const { note } = ChromeUtils.importESModule('resource://dadsfam/ui/util.sys.mjs');"

print("the start check's judgement, in a running browser")
b = Browser(ENGINE, T + "/profile", env={"HOME": T, "XDG_DATA_HOME": T + "/data", "XDG_CACHE_HOME": T + "/cache"}, log=T + "/log")
try:
    b.wait("return document.documentElement.hasAttribute('dadsfam-ready')", 60)
    st = b.js(BOOT + "return DadsFam.selfTest();")
    ok("as it starts: nothing missing, nothing complained", st == {"ok": True, "missing": [], "problems": []}, st)
    st = b.js(BOOT + UTIL + "note('start check test', 'one small complaint'); return DadsFam.selfTest();")
    ok("one complaint, nothing missing: it passes, and the complaint comes along in its answer",
       st["ok"] is True and st["missing"] == [] and any("one small complaint" in p for p in st["problems"]), st)
    st = b.js(BOOT + """const bar = document.getElementById('urlbar'); bar.style.display = 'none';
                        try { return DadsFam.selfTest(); } finally { bar.style.display = ''; }""")
    ok("the address bar missing: it fails, and names what is missing", st["ok"] is False and st["missing"] == ["urlbar"], st)
    st = b.js(BOOT + "return DadsFam.selfTest();")
    ok("the address bar back: it passes again, the complaint still written down",
       st["ok"] is True and st["missing"] == [] and len(st["problems"]) == 1, st)
finally:
    b.quit()


# the copies sit next to ENGINE, where hard links can be made (or, where they can't, they are whole copies here)
try:
    NEAR = tempfile.mkdtemp(prefix=".dfb-startcheck-", dir=os.path.dirname(ENGINE))
except OSError:
    NEAR = None


def copy_of(name):
    if NEAR:
        d = os.path.join(NEAR, name)
        if subprocess.run(["cp", "-al", ENGINE, d], capture_output=True).returncode == 0:
            return d
        shutil.rmtree(d, ignore_errors=True)
    d = os.path.join(T, name)
    subprocess.run(["cp", "-a", ENGINE, d], check=True)
    return d


def copy_with(name, extra):
    """ENGINE, but for util.sys.mjs of the layer, which gets extra at its end, in a file of its own."""
    d = copy_of(name)
    f = os.path.join(d, "dadsfam", "ui", "util.sys.mjs")
    text = open(f, encoding="utf-8").read()
    os.remove(f)                    # only the link goes: ENGINE's own file stays as it is
    with open(f, "w", encoding="utf-8") as out:
        out.write(text + extra)
    return d


COMPLAIN = '\nproblems.push("DadsFam start check test: one small complaint, nothing missing");\n'
HIDE = """
{
  const sss = Cc["@mozilla.org/content/style-sheet-service;1"].getService(Ci.nsIStyleSheetService);
  sss.loadAndRegisterSheet(Services.io.newURI("data:text/css," + encodeURIComponent("#urlbar { display: none !important; }")), sss.USER_SHEET);
}
"""
print(f"the start check itself ({CHECK}), on copies of the engine")
for name, extra, code, words, what in [
    ("as-it-is", "", 0, "window, menu and pages work", "the engine as it is passes"),
    ("complains", COMPLAIN, 0, "small complaints, which don't matter for starting it:",
     "a layer that complains once at the start, with nothing missing, passes, and the complaint is shown"),
    ("missing", COMPLAIN + HIDE, 1, '"missing":["urlbar"]', "a layer that also hides the address bar fails, and says so"),
]:
    d = copy_with(name, extra) if extra else copy_of(name)
    r = subprocess.run([CHECK, d], capture_output=True, text=True, timeout=300)
    said = (r.stdout + r.stderr).strip()
    ok(what, r.returncode == code and words in said and (not extra or "one small complaint, nothing missing" in said),
       f"exit {r.returncode}: {said[-900:]}")
shutil.rmtree(T, ignore_errors=True)
if NEAR:
    shutil.rmtree(NEAR, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong")
sys.exit(1 if wrong else 0)
