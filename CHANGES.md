# 3.0.0, compared with 2.1.0

## What people notice

- **A window that's DadsFam's own, from edge to edge.** One deep navy frame now holds the buttons on the left, the address
  bar and the tabs, in the light look as well as the dark one, and the page sits inside it as a rounded card. The tab you're
  on is a bright blue-to-violet pill, every site's icon sits on a small white tile, and back, forward and reload share one
  rounded button. The DadsFam logo at the top left is the menu.
- **The address bar floats.** It's a rounded island: the site's name in bold, a small green **Secure** (or a red **Not
  secure**) and the Shield badge at the start. Click in it for the full address and a big card of suggestions.
- **Shield shows what it stops, live.** The badge in the address bar counts what was stopped on the page you're on: green
  when there's nothing to stop, blue with a number when something was blocked, red when a scam or dangerous site was
  stopped. Click it for
  - how many adverts, trackers, social trackers, fingerprinters, cryptominers and scam sites were stopped on this page,
    today and this week,
  - a live list of every address that was stopped, what it was, and who stopped it (uBlock Origin, AdsOff Shield, tracker
    blocking or scam protection),
  - a switch to turn Shield off for one site, and on again, for a site that doesn't work properly,
  - the full report, with a chart of the last 30 days.

  The start page shows how many things were stopped today. These are real counts of what was actually blocked, each thing
  counted once, and they stay on your computer.
- **The same style everywhere.** The menu, the pop-ups (site details, "Allow this site to...?", "Save this password?",
  downloads, extensions, bookmarks), the questions a page or the browser asks, Settings, add-ons, downloads and passwords all
  have the same navy heading strip, rounded corners and larger rows. Settings has big on/off switches instead of tick boxes,
  and questions show our own signs instead of the computer's.
- **Fixes**
  - Hiding the buttons on the left (Settings > Appearance) no longer hides the menu: the logo moves to the top row.
  - The page that stops a scam or a dangerous site offers **Go back to safety** (it said "Go backwards").
  - Settings no longer shows the engine's "0 trackers blocked over the last month". That count only knew one of the three
    blockers and stayed at 0. Shield's report has the real numbers.

It starts just as quickly as 2.1.0 and uses about the same memory (measured on the same computer, 2.1.0 and 3.0.0
started by turns, twelve times each: the window is there in about 0.77 seconds, the first page in about 1 second, and
about 577 MB with the advert blocker running, against 567 MB). The menu is on the screen in 0.09 seconds, as before.

## The window and everything in it

| Part | 2.1.0 | 3.0.0 |
|---|---|---|
| Frame | a light top row in the light look, a navy rail | one navy frame (`#0e1838`, `#0a1029` in the dark look, violet in private windows) around a rounded page card (16 px corners, 8 px gap) |
| Tabs | flat, the selected one tinted | 38 px pills; the selected one a gradient pill with white words, the others see-through with light words; site icons on white round tiles |
| Address bar | the engine's shape, a "DadsFam" box at the start | a pill-shaped island (white, or lighter navy in the dark look) with a soft shadow, 15 px text; when not focused the site's name in bold, the Shield badge and a Secure / Not secure chip |
| Toolbar | separate square buttons | back, forward and reload in one segmented pill with 20 px signs; other buttons on round tiles |
| Menu button | the logo on the rail; gone when the rail was hidden | always the logo; with the rail hidden it moves to the start of the top row |
| Our menu | a list | a navy head with the logo, the name and today's Shield count; grouped rows of 38 px, 14 px text |
| Pop-ups | the engine's headers | navy heading strips (extensions, bookmarks, downloads, site details, sub-pages of the menu); the question of a site ("Allow... ?", "Save this password?") on a navy strip |
| Questions | the engine's look and the computer's signs | the heading on a navy strip, our own signs on round tiles, pill buttons, the default one with the gradient |
| Settings and the other built-in pages | cards | navy heading strips for every part and side menu, the current part as a gradient pill, big switches instead of tick boxes, 16 px cards |
| High-contrast mode | partly | the frame, the buttons on the left, tabs, the menu, pop-ups, Settings and the other built-in pages take the contrast theme's own colours |

Contrast: words on the frame 15.5:1, quieter words 9.4:1 (7.7:1 on a tab), the address bar's words 12.2:1 in the dark look.
White on the brand gradient `#4f7cff` to `#7c5cff` measures only 3.7:1, so the selected tab and the switches use its deeper
version, `#3b63f0` to `#6a46f0` (5.0 and 5.6:1).

## How Shield counts

The browser looks at every request that ends, and counts one only when it was stopped:

| Who stopped it | How the browser knows |
|---|---|
| uBlock Origin | the engine marks the request as cancelled by an add-on |
| Tracker blocking (the engine's lists) | the engine's reason on the request: tracker, cryptominer, fingerprinter, social tracker, email tracker; the kind comes from the list that matched |
| Scam protection | the engine's reason for its scam and danger lists; the whole page is marked as danger and the badge turns red |
| AdsOff Shield | the connection was refused and the engine's DNS cache holds 0.0.0.0 for the name (that's what Shield's DNS answers for a blocked name) |

A tracker script that is swapped for a harmless stand-in is counted once. The engine sometimes asks twice for the same thing
(a quick early look and the real request), and a request can end twice: each is counted once. Nothing is estimated.

What is kept: `dadsfam-shield.json` in the profile, written at most every 15 seconds and when the browser closes: the numbers
by day and kind for 92 days, and the blocked addresses (never the pages) of the last 8 days, at most 300 a day. Private
windows are shown live and never written down. Clearing all history clears the addresses and keeps the numbers.

**Off for this site** puts the site on the engine's tracker-blocking exceptions and on uBlock Origin's trusted sites, and
loads the page again; **On** takes it off both. DNS blocking happens before the browser knows which page asked, so it can't
be turned off for one site.

`tests/test_shield.py` checks all of it on a test site of its own (39 checks).

## Speed

Measured on the same computer the same way as for 2.1.0 (`run30/measure30.py` in the work folder): the final 2.1.0 and
3.0.0 started by turns, twelve times each, with the computer otherwise busy (load 4 to 10). Medians:

| | 2.1.0 | 3.0.0 |
|---|---|---|
| Window first painted | 760 ms | 773 ms (+1.7%) |
| Window ready (session restored) | 851 ms | 856 ms (+0.5%) |
| First page painted | 1001 ms | 1014 ms (+1.2%) |
| Memory of all processes (PSS), uBlock Origin running | 567 MB | 577 MB (+1.8%) |
| Processes | 13 | 13 |
| Menu on the screen after a click (two frames) | 87 ms | 91 ms |

The first version of the new frame was a gradient the size of the whole window. When the computer draws without its
graphics card, as the test computer does, that gradient has to be drawn again behind everything and cost the first frame
about 50 ms (+6.5%); the first tab and the window's background also faded from the engine's look to ours at every start.
The frame is now one colour with the glow only in the top left corner, and nothing animates while a window is put
together. Eleven colour and corner settings that nothing used any more were taken out.

# 2.1.0, compared with 2.0.0

## What people notice

- **Downloads and Home on the rail work again.** The engine listens for clicks on its toolbar buttons in one place, high
  up in its own toolbar, and the rail sits outside it, so those two buttons (and any engine button dragged onto the rail) did
  nothing. The rail now hears them the same way, and can be used with the keyboard: Tab to reach it, the arrow keys, Home and
  End to move, Enter or Space to press.
- **DadsFam Browser updates itself** from its GitHub page (Settings > About DadsFam Browser, and a line in the menu). See
  README.md for every check. New in the packages: `/usr/libexec/dadsfam-browser/install-update`, DadsFam's public release key
  in `/usr/share/dadsfam-browser/release-key.pem`, and the polkit action `za.co.dadsfam.browser.install-update` (the
  administrator's password, every time).
- **Menus, buttons and tooltips in sentence case** everywhere, not only in our own menu ("Open link in new tab").
- **Help leads to our own help page** (menu bar, About window, our menu), which also says what leaves the computer.
- **The About window** says "Security updates install by themselves" (not that all updates do), "What's new" opens DadsFam's releases, "Privacy notice" became "What leaves your computer" (our help
  page), "Terms of use" became "Mozilla's terms for the engine", and "Submit feedback" is gone.

## Taken out

| What | Why |
|---|---|
| Settings: Mozilla's VPN, its site rules and its offers | a product of the engine's maker, switched off already |
| Settings: "Send technical and interaction data to Mozilla" and the other report switches | locked off; a switch that can't be switched only confuses |
| Settings: "Suggest email masks" | Mozilla's Relay, switched off already |
| Settings: "Enable link previews" | made for AI summaries, locked off already |
| Settings: the engine's update box, newsletter and "Get help" | DadsFam's own update card takes their place |
| Tools menu: "Sign in" and the tab overview ("Firefox View") | Sync is there for whoever wants it, in Settings > Account and sync; the overview was switched off already |
| "Report broken site" (menus and a hidden switch) | it sends the page's address and details to Mozilla |
| The account button on the toolbar, with its panel's offers: a phone version of this browser (there is none), Mozilla's Monitor, Relay and VPN | a sign-in prompt in every window, and offers for other products. Whoever wants the button back can switch on `identity.fxaccounts.toolbar.enabled`; its panel then offers only Sync |
| Welcome page: "Use it on your other devices" with its Sign in button | a sign-in prompt on the first page people see; the help page explains Sync for whoever looks for it |
| Start page and menu: the sign-in hints | only people who are signed in see account lines now, for instance when Sync needs them again |
| Passwords page: "Sign in to synchronise" and the steps for Sync | the same |
| Privacy report: the card for a phone browser | it offered a browser that isn't ours |

Sync itself stays: whoever wants it signs in under Settings > Account and sync. It uses a Mozilla account and works with
Firefox on a phone, and the help page says so in those words.

## Settings that differ (`layer/dadsfam.cfg`)

| Setting | 2.0.0 | 2.1.0 | Why |
|---|---|---|---|
| `app.releaseNotesURL`, `.aboutDialog`, `.prompt`, `app.update.url.manual`, `app.update.url.details` | the engine maker's release notes | DadsFam's releases on GitHub | "What's new" is about DadsFam Browser |
| `app.feedback.baseURL` | the engine maker's ideas site | dadsfam.co.za | the same |
| `ui.new-webcompat-reporter.enabled`, `extensions.webcompat-reporter.enabled` | on | off, locked | see above |
| `browser.contentblocking.report.show_mobile_app` | on | off, locked | see above |
| `identity.fxaccounts.toolbar.enabled` | on | off | the account button, see above |
| `identity.fxaccounts.toolbar.pxiToolbarEnabled` and its `.monitorEnabled`, `.relayEnabled`, `.vpnEnabled` | on | off, locked | the account panel's offers for other products |
| `media.webspeech.synth.dont_notify_on_error` | engine's off | on | a strip about a speech library above reading view, which most computers don't have |
| `dadsfam.update.check` | | on | the daily look for a new DadsFam Browser; Settings can switch it off |

No policy changed. Engine 162.0.1 is unchanged; the engine keeps updating from Mozilla as before.

# 2.0.0, compared with 1.4.1

## Settings and policies that differ

Everything that isn't in these tables is the same as in 1.4.1. That includes: DuckDuckGo as the search engine (Google, Bing,
Amazon, eBay and Perplexity taken out), Shield DNS with the normal DNS as a fallback, uBlock Origin with the same lists, the
strict tracking protection, HTTPS only, and every lock on telemetry, studies, adverts and AI.

### Policies (`layer/policies.json`)

| Policy | 1.4.1 | 2.0.0 | Why |
|---|---|---|---|
| `PasswordManagerEnabled`, `OfferToSaveLogins` | both on and locked | `OfferToSaveLoginsDefault`: on, not locked | "Ask to save passwords" in Settings is people's own choice now |
| `PromptForDownloadLocation` | off and locked | gone | "Always ask where to save files" in Settings had no effect |
| `Homepage` | `resource://dadsfam/index.html` | `about:home`, which shows the same page | Settings can call it "DadsFam Home" now |

### Defaults (`layer/dadsfam.cfg`)

| Setting | 1.4.1 | 2.0.0 | Why |
|---|---|---|---|
| `extensions.activeThemeID`, `browser.theme.content-theme`, `browser.theme.toolbar-theme` | always dark | follows the computer; whoever comes from 1.x stays dark until they choose | light, dark and automatic are all finished looks now |
| `toolkit.legacyUserProfileCustomizations.stylesheets` | on, locked | off, not locked | the look lives in the engine folder; style files made for the old window would break the new one |
| `browser.startup.homepage.abouthome_cache.enabled` | on (engine) | off | that cache is for the engine's own start page |
| `browser.tabs.tabMinWidth` | 150 | 120 | more tabs fit before they scroll |
| `network.dnsCacheExpiration` | 3600 s | 600 s (engine: 60) | a site that moves, or one that Shield lets through again, is found sooner |
| `gfx.webrender.all` | on | engine decides (off) | forced the graphics card also where the engine knows that it doesn't work |
| `network.http.max-connections` | 1800 | engine's 900 | no gain seen |
| `network.http.max-urgent-start-excessive-connections-per-host` | 5 | engine's 3 | the same |
| `network.http.pacing.requests.enabled` | off | engine's on | the same |
| `gfx.canvas.accelerated.cache-items` | 4096 | engine's 8192 | the engine's own number is higher now |
| `pdfjs.featuresNotificationImpressionLimit` | engine's own | 0 | a strip with the engine maker's news above every PDF |
| `sidebar.verticalTabs.dragToPinPromo.dismissed` | off (engine) | on | a hint with other companies' logos in it |
| `ui.textHighlight…`, `ui.textSelectAttention…` | engine's green and pink | our blue and yellow | words found on a page |

Not in engine 162 any more, so dropped: `network.predictor.enabled`, `content.notify.interval`, `media.ffmpeg.vaapi.enabled`,
`extensions.pocket.enabled`, `browser.shopping.experience2023.*`, `browser.privatebrowsing.vpnpromourl`,
`browser.promo.focus.enabled`, `browser.contentblocking.report.vpn.enabled`.

The same as the engine's own default, so dropped: `browser.newtab.preload`, `browser.tabs.groups.enabled`,
`browser.tabs.hoverPreview.*`, `permissions.default.desktop-notification`, `privacy.userContext.*`, `sidebar.revamp`,
`sidebar.verticalTabs`.

### New locks

| Setting | Why |
|---|---|
| `termsofuse.bypassNotification`, `browser.preonboarding.enabled` | on Windows, Mozilla's first window said that this browser sends them data about you. It doesn't. The welcome page links to Mozilla's terms |
| Windows: `browser.startup.windowsLaunchOnLogin.enabled`, `browser.taskbarTabs.enabled`, `browser.taskbar.lists.enabled`, `browser.privateWindowSeparation.enabled`, `browser.shell.customIcon.enabled`, `browser.shell.setDefault…`, `default-browser-agent.enabled` | they start the engine's own file: the wrong program, without your bookmarks and passwords |
| Windows: `browser.startup.preXulSkeletonUI`, `widget.windows.mica…` | a sketch of the engine's own window that flashes by; the window brings its own colours |

Started with `MOZ_CRASHREPORTER_DISABLE=1`: no crash window and no crash reports to Mozilla. Tabs come back at the next start.

## Files

| | 1.4.1 | 2.0.0 |
|---|---|---|
| Engine | `engine/`, replaced in place | `engines/VERSION-DATE-TIME/`; `engine` (Linux) or `current` (Windows) says which one is used |
| Style sheets | linked or copied into the profile | in the engine folder; the old links and copies are removed, people's own files stay |
| Downloaded files (Linux) | readable by their owner only | the computer's normal rights; the profile itself stays private |
| Update service (Linux) | one try | five tries in three hours; the sandbox is the same |
