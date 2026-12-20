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
