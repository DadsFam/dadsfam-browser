<p align="center"><img src="assets/logo.svg" alt="DadsFam Browser logo" width="128"></p>

# DadsFam Browser

A calm, private web browser for the whole family, for Linux and Windows. Adverts, trackers and scam sites are blocked from
the first click, the things you use every day sit on one rail beside the page, and there's no AI and no reports about you.
Free and open source.

It runs on Mozilla's open source browser engine, which it downloads from Mozilla and checks against Mozilla's own signature
before using it. Everything you see on top of that engine (the window, the menu, the start page, the settings and the look)
is DadsFam's. DadsFam is not part of, or endorsed by, Mozilla.

## What it does

- **A window of its own**: one deep navy frame holds the rail, the address bar and the tabs, and the page sits inside it as a
  rounded card. The selected tab is a bright gradient pill, the address bar floats as an island, and every menu, pop-up,
  Settings page and question has the same navy heading strip and big, rounded rows. Light and dark looks; high-contrast
  mode keeps your computer's own colours.
- **One rail beside the page** for Home, Bookmarks, History, Downloads, Passwords and Shield. Big, clearly labelled buttons,
  made to be easy for everyone, and they work with the keyboard too. The DadsFam logo at the top is the menu.
- **A live Shield**: the badge in the address bar counts what was stopped on the page you're on (green when there's nothing,
  blue when something was blocked, red for a scam or danger). Click it for the numbers by kind (this page, today, this week),
  a live list of every address that was stopped and who stopped it, a switch to turn Shield off for one site, and a full
  report with a chart. The numbers are real counts, kept only on your computer.
- **Adverts, trackers and scams blocked**: uBlock Origin is installed for you with the DadsFam lists, tracker blocking is on
  its strictest, and AdsOff Shield stops known scam and advert addresses before they even load.
- **No AI**: no chatbot, no AI summaries or link previews, no AI tab grouping, no "smart" window. They're switched off and locked.
- **Nothing sent about you**: no usage reports, no studies, no sponsored tiles or stories, no adverts for other products.
- **Safe connections**: HTTPS only, look-alike web addresses shown as they really are, and a clear warning on unsafe pages.
- **Passwords that just work**: saved encrypted on your computer, filled in for you, with an optional primary password.
- **Your own start page** with the sites you choose, light and dark looks that follow your computer, and menus that read like
  plain English.
- **Bring things over** from Chrome, Edge, Brave, Opera and others: bookmarks, passwords and history in one go.
- **Always up to date**: the engine's security updates come straight from Mozilla by themselves, and DadsFam Browser updates
  itself with one click on Fedora, Arch-based Linux and Windows.

## Install

Download the file for your computer from the [newest release](https://github.com/DadsFam/dadsfam-browser/releases/latest).

**Fedora**

```
sudo dnf install ./dadsfam-browser-*-1.x86_64.rpm
```

**CachyOS, Arch, Manjaro, EndeavourOS**

```
sudo pacman -U dadsfam-browser-*-1-x86_64.pkg.tar.zst
```

Right after installing, your computer downloads the engine from Mozilla (about 100 MB; while it is unpacked it needs about
700 MB of free space). If you open the browser before that has finished, a small window shows how far it is, and the
browser opens by itself when it's ready.

**Windows 10 and 11**

Run `DadsFam-Browser-Setup-<version>.exe`. It installs for your Windows account only, with no administrator password, and
downloads the engine from Mozilla while it installs (Windows itself checks Mozilla's signature on it). The installer isn't
code-signed yet, so SmartScreen may ask: choose **More info**, then **Run anyway**.

**Checking a download** (if you like to be sure): every release has a `SHA256SUMS` file, signed by DadsFam in
`SHA256SUMS.sig`. With [`packaging/release-key.pem`](packaging/release-key.pem) from this page:

```
sha256sum -c SHA256SUMS --ignore-missing
cut -d' ' -f3 SHA256SUMS.sig | base64 -d > SHA256SUMS.sig.bin
openssl pkeyutl -verify -pubin -inkey release-key.pem -rawin -in SHA256SUMS -sigfile SHA256SUMS.sig.bin
```

The last line has to say `Signature Verified Successfully`.

## Updates

There are two kinds, and neither asks anything of you that you don't want to do.

**The engine** gets Mozilla's security updates by itself: it looks every four hours. On Linux a small service does it in the
background; on Windows the browser does it for your account. A new engine is only taken into use after it has passed
Mozilla's signature check and has started once on its own. An open browser is never disturbed: the menu and Settings say
"Restart to finish the update" when one is waiting.

**DadsFam Browser itself** (the window, menu, pages and settings) looks at this GitHub page once a day. When there's a new
version, the menu says so, and Settings > About DadsFam Browser has an **Update now** button. Press it, type your password
if your computer asks, and restart when it says so.

Before anything is installed, the browser makes sure that:

1. the files come from this exact project, over HTTPS, and only from GitHub's own servers (GitHub sends every download on
   from `github.com` to its file store, now `release-assets.githubusercontent.com`: each such step is checked, at most
   five, and may only go to `github.com`, `api.github.com` or a name under `githubusercontent.com`, so that GitHub moving
   its file store again can't stop updates);
2. the new version is newer than yours (never an older one);
3. `SHA256SUMS` carries DadsFam's signature, checked against the key that is built into the browser. Even someone who could
   change the files on this page couldn't make your browser install something else;
4. the file's SHA-256 matches `SHA256SUMS`;
5. the package (or Windows installer) says inside itself that it is DadsFam Browser at exactly that version.

On Linux your system's own installer (`dnf` or `pacman`) then installs it, behind your system's own password window, and a
small helper checks the signature and the version once more before it does. On Windows the DadsFam installer updates the
browser for your Windows account only. Nothing about you is sent along. You can switch the daily look off in Settings >
About DadsFam Browser.

**"The update didn't work: GitHub answered 302"** is what 2.1.0 and 3.0.0 say when they try to update: a fault in those two
versions (they read GitHub's first answer, not the file's). Nothing was changed. Install 3.0.1 once by hand: your
bookmarks, passwords, tabs, history and settings stay, and from 3.0.1 on updates come by themselves again. The lines below
use the update helper that came with your DadsFam Browser, which checks DadsFam's signature and the checksum before
anything is installed. The last one asks for your password.

**On 2.0 or older?** Those versions have no update helper, so install 3.0.1 as under [Install](#install) above instead;
it goes in over the version you have.

**Fedora**: paste these lines in a Terminal.

    mkdir -p ~/Downloads/dadsfam-browser-3.0.1 && cd ~/Downloads/dadsfam-browser-3.0.1
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/dadsfam-browser-3.0.1-1.x86_64.rpm
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/SHA256SUMS
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/SHA256SUMS.sig
    pkexec /usr/libexec/dadsfam-browser/install-update "$PWD/dadsfam-browser-3.0.1-1.x86_64.rpm" "$PWD/SHA256SUMS" "$PWD/SHA256SUMS.sig"

It ends with **DadsFam Browser 3.0.1 is installed.**

**If it ends with "The package manager couldn't install the update."** instead (on Fedora this happens when one of your
software sources can't be reached just then), type this line in the same Terminal. It checks the files once more, then
installs the package without asking your software sources (answer **y** when it asks):

    sha256sum -c SHA256SUMS --ignore-missing && sudo dnf install --disablerepo='*' ./dadsfam-browser-3.0.1-1.x86_64.rpm

**CachyOS, Arch, Manjaro, EndeavourOS**: paste these lines in a Terminal.

    mkdir -p ~/Downloads/dadsfam-browser-3.0.1 && cd ~/Downloads/dadsfam-browser-3.0.1
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/dadsfam-browser-3.0.1-1-x86_64.pkg.tar.zst
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/SHA256SUMS
    curl -fLO https://github.com/DadsFam/dadsfam-browser/releases/download/v3.0.1/SHA256SUMS.sig
    pkexec /usr/libexec/dadsfam-browser/install-update "$PWD/dadsfam-browser-3.0.1-1-x86_64.pkg.tar.zst" "$PWD/SHA256SUMS" "$PWD/SHA256SUMS.sig"

On Windows, run `DadsFam-Browser-Setup-3.0.1.exe` from the
[3.0.1 release](https://github.com/DadsFam/dadsfam-browser/releases/tag/v3.0.1).

## Your privacy and safety

- **No telemetry**: usage reports, studies, crash reports and "new profile" pings are switched off and locked.
- **What does leave your computer**, and why: web addresses are looked up through AdsOff Shield
  (`dns.dadsfam.co.za`, encrypted, with your normal DNS as a fallback); the engine's updates and its security lists come from
  Mozilla; uBlock Origin fetches its block lists; the browser asks this GitHub page once a day for the newest version. If you
  choose to sign in to Sync, your bookmarks and passwords are stored encrypted with Mozilla, so that only your own devices can
  read them. The browser's Help page (menu > Help and About > Help) lists all of it.
- **Sync is there if you want it**, off until you sign in (Settings > Account and sync), and nothing asks you to. It uses a
  free Mozilla account and works with Firefox on a phone, because there is no DadsFam phone browser.
- **Passwords** are encrypted on your computer. A primary password locks them with a password of your own.
- **Video calls** don't give away your home address, and web pages can't move or resize your window.
- **Downloads**: you're asked what to do with a new kind of file before anything opens it.
- **Shield's numbers stay with you**: what was stopped is counted in the browser itself and written to one small file in your
  profile (`dadsfam-shield.json`): the numbers of the last three months by day and kind, and the blocked addresses of about
  the last week (at most 300 a day, never the pages you visited). Clearing all your history clears the addresses; private
  windows are shown live and never written down. Nothing of it is sent anywhere.

Found a security problem? Please write to us through [dadsfam.co.za](https://www.dadsfam.co.za/) rather than opening an issue.

## Build it yourself

Fedora has everything that's needed:

    sudo dnf install gcc rpm-build python3 librsvg2-tools ImageMagick zstd openssl mingw64-gcc mingw64-nsis
    packaging/build-linux.sh OUT      # source tarball, RPM, Arch package
    packaging/build-windows.sh OUT    # DadsFam-Browser-Setup-VERSION.exe

Nothing is fetched while building. The engine isn't in this source or in the packages: it's downloaded and checked on each
computer. To make a release, `tools/sign_release.py OUT KEY` writes `SHA256SUMS` and signs it; the private key never goes
in this repository.

| Folder | What it is |
|---|---|
| `art/` | The icon set (one 24-unit grid), the pictures with Buddy the shield, the logo, written as Python data |
| `layer/ui/` | Our window: rail, menu, Shield and Passwords panels, the update card in Settings, start-up and self test |
| `layer/css/` | Colours and shapes for the window, menus, panels, other windows and built-in pages |
| `layer/start/` | Start page, welcome page, private window page, help page |
| `layer/brand/` | Names and words, and the maps that say which engine word, icon or picture becomes which of ours |
| `layer/dadsfam.cfg`, `policies.json` | Privacy, security and speed settings, each with the reason |
| `src/` | `dfb-engine`, the tool that puts names, pictures and icons into an engine, and the safe unpacker (C) |
| `linux/` | Launcher, engine updater, the update helper that runs behind the password window, service units |
| `windows/` | `DadsFam Browser.exe` (launcher, engine updater with its own OpenPGP check, progress window) and the installer |
| `packaging/` | Scripts for the source tarball, RPM, Arch package and Windows installer, and DadsFam's public release key |
| `tools/` | Building the layer, signing a release |
| `tests/` | Tests; they only ever use a copied engine and a throwaway profile |

### How an engine update works

1. The newest version number comes from Mozilla. An older version is never installed over a newer one.
2. `SHA512SUMS` has to be signed with Mozilla's release key, whose fingerprint is fixed in the updater, by a signing key
   that Mozilla hasn't withdrawn: the updater carries its own copy of Mozilla's key (`packaging/mozilla-key.asc`), and the
   key file that comes with a download can add Mozilla's newer signing keys but can't bring back a withdrawn one. The
   download has to match that list. Downloads go on where they stopped, also after a line that keeps breaking off.
3. The engine is unpacked into a folder of its own and gets the DadsFam layer.
4. It's started once, without a window and with an empty profile (on Linux also without internet, as a user that exists only
   for that moment). If our layer is what stops it, it's tried with less of the layer. If the engine itself doesn't start
   while the old one does, the old one stays.
5. The new folder is taken into use in one step: on Linux the link `engine`, on Windows the small file `current`. An open
   browser keeps its own folder until it's closed.

On Linux the service `dadsfam-browser-update` does this as root, in a sandbox (`journalctl -u dadsfam-browser-update`),
3 minutes after the computer starts and every 4 hours by the clock; a round missed while the computer was off or asleep is
made up when it's on again. On Windows `DadsFam Browser.exe` does it for the signed-in person
(`%LOCALAPPDATA%\DadsFam Browser\update.log`).

Every part of the layer looks for what it needs before it uses it, and gives way if something isn't there. `dadsfam.plain`
(in about:config) or Troubleshoot mode shows the engine's own window. After two crashed starts the layer stays off by itself
for one start.

### Tests

| Test | What it tries |
|---|---|
| `tests/test_rail.py ENGINE` | Every button on the rail with a real pointer and a real keyboard, as a person would |
| `tests/test_release_update.py ENGINE KEY OTHER_KEY` | Updating DadsFam Browser from a stand-in that answers like GitHub (`tests/fake_github.py`: every download a 302 on to a file store, cookies offered, rate limits): signatures, changed files, steps on to other addresses (look-alikes of GitHub's file store too), to `http://` or too many, a new file store of GitHub's, files that aren't there, addresses that ran out, rate limits, a daily look that fails after an update was found, older versions, the password window closed, the Settings card and the menu |
| `tests/test_install_update.sh PACKAGES KEY OTHER_KEY` | The update helper that runs behind the password window, as root: links, pipes, other keys, a changed list or package, a renamed or older version. Only a newer package that DadsFam signed goes in |
| `tests/test_update_e2e.py RELEASE STANDIN` | A whole update on a freshly installed Fedora or Arch, from the GitHub stand-in: the Update now button, the 302, the helper, the package manager, the new engine folder, the restart |
| `tests/audit_words.py ENGINE` | Reads every built-in page, Settings page, menu, panel and window, and lists any of the engine maker's names that isn't a plain fact |
| `tests/test_engine_tool.py ENGINE ARCHIVE BRAND` | Archives that want to write outside their folder, thousands of damaged files, under the memory checker |
| `tests/test_signature.py RELEASES [EXE]` | The Windows signature check against keys made with gpg: changed, foreign, expired, withdrawn, damaged, more than one signature (a withdrawn signing key's next to somebody else's good one is refused); with `DFB_WITHDRAWN` (Mozilla's files of Firefox 153.0), a signing key Mozilla has withdrawn stays withdrawn |
| `tests/test_updater.py RELEASES LAYER TOOL` | The Linux engine updater with its own little Mozilla server: bad signatures, a signing key Mozilla withdrew (`DFB_WITHDRAWN`), also next to somebody else's good signature, in either order, and the signature check itself with keys made there (one and the same signature has to be good and Mozilla's), broken downloads, a line that keeps breaking off, a busy server, one that won't go on, a slow line, downloads sent on (followed up to five steps, never to `http://`), errors, no internet, a certificate that can't be checked, a full disk, engines or layers that don't work |
| `tests/test_updater_windows.py RELEASES STAGE` | The same for Windows, in Wine, and a wrong clock (with libfaketime) |
| `tests/test_launcher.py ENGINE LAYER` | The Linux launcher with a real engine: links into an open browser, an update while it's open, restarting with the same tabs, crashes, `dadsfam.plain` |
| `tests/test_launcher_windows.py RELEASES STAGE` | The Windows launcher in Wine: the first start, restarting into a newer engine with the same tabs, addresses from other programs |
| `tests/test_start_page.py ENGINE` | The start page and the welcome page: adding, moving and removing sites, searching, light and dark, and that no other page can ask our helper for anything |
| `tests/test_start_check.py ENGINE [CHECK]` | The start check every new engine passes before anybody gets it (`linux/check-engine`), on copies of a real engine: only something missing from the window fails it; a layer that complains once still passes, and the complaint is shown |
| `tests/test_shield.py ENGINE` | The live Shield on a test site of its own with known advert, tracker, fingerprinter, cryptominer, social, DNS-blocked and scam addresses: exact counts and list, the badge, the panel, the switch for one site, private windows, the start page and report, and that the numbers survive a restart |

`RELEASES` holds Mozilla's untouched files in a folder for each of two versions. `tests/marionette.py` and `tests/screen.sh`
drive a real browser window on a private screen. `CHANGES.md` lists every setting and policy that changed, with the reason.

## Mozilla, Firefox and the licence

DadsFam Browser is built on Mozilla's open source browser engine, the same one that is inside Firefox. Firefox and Mozilla are
trademarks of the Mozilla Foundation; they're not used in DadsFam Browser's name or logo, and DadsFam is not part of, or
endorsed by, Mozilla. Mozilla's source code is at [github.com/mozilla-firefox/firefox](https://github.com/mozilla-firefox/firefox).
The changes DadsFam makes to it (the engine tool and the exact word and picture replacements) are all in this repository.

Both the engine and DadsFam's parts come under the [Mozilla Public License 2.0](LICENSE). See [NOTICE.txt](NOTICE.txt).
