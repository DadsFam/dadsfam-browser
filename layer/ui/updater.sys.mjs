/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Updates of DadsFam Browser itself: our window, menu, pages, settings and the programs around the engine. The engine
 * keeps updating from Mozilla by itself (see updates.sys.mjs); this part looks at DadsFam's releases on GitHub.
 *
 * Nothing is installed on trust. A release has to carry SHA256SUMS and SHA256SUMS.sig. The signature has to be made with
 * the DadsFam release key whose public half is written into this file, the package has to have the SHA-256 that
 * SHA256SUMS names for it, and it has to say of itself that it is DadsFam Browser, newer than this one. Every address
 * on the way has to be GitHub's, over HTTPS, and every answer has a size limit.
 *
 * Installing: on Linux the system's own package manager does it, behind the system's password window, through a small
 * program that runs as the administrator and checks everything once more before it hands the package over
 * (install-update). On Windows our installer runs as the person, without questions. Either way the browser that is open
 * keeps running, and offers to restart when the new version is in place. */

import { note, pref, safe } from "resource://dadsfam/ui/util.sys.mjs";

const REPO = "DadsFam/dadsfam-browser";
/** Where every look and download starts: GitHub's API and github.com. */
const HOSTS = new Set(["api.github.com", "github.com"]);
/** Where GitHub may send them on to, besides: its file store, a name under githubusercontent.com (release-assets now,
 * objects before that). Any such name is taken, so that GitHub moving its file store once more can't stop updates for
 * good; what comes is only installed with DadsFam's signature and the right SHA-256 anyway. */
const STORE = ".githubusercontent.com";
/** GitHub sends every download on once, from github.com to its file store (release-assets.githubusercontent.com).
 * More steps than this and something is wrong. */
const HOPS = 5;
/** The public half of the DadsFam release key (Ed25519, 32 bytes in base64). tools/build_layer.py writes it in from
 * packaging/release-key.pem. The private half never leaves DadsFam's own computer. */
const KEYS = ["@RELEASE_KEY@"];
const LIMIT = { api: 2 << 20, sums: 64 << 10, sig: 4 << 10, pkg: 120 << 20 };
const DAY = 24 * 3600, HOUR = 3600 * 1000, FIRST = 45 * 1000;
const CHECK = "dadsfam.update.check", LAST = "dadsfam.update.last", KNOWN = "dadsfam.update.available";
/* When GitHub asks this internet address to wait (60 questions an hour, shared by everybody behind the same address),
 * the daily look waits until WAIT (seconds since 1970): as long as GitHub says, and longer each time in a row, BUSY. */
const WAIT = "dadsfam.update.wait", BUSY = "dadsfam.update.busy";
const WINDOWS = Services.appinfo.OS == "WINNT";
const HELPER = "/usr/libexec/dadsfam-browser/install-update";
export const VERSION = "@VERSION@";

/* The tests run their own small GitHub on this computer: DADSFAM_UPDATE_TEST=http://127.0.0.1:PORT. Like GitHub, it sends
 * downloads on to a file store of its own, DADSFAM_UPDATE_TEST_FILES=http://127.0.0.1:PORT. Only that exact form is
 * taken (or https://, for a test of a certificate that can't be trusted), and the signature still has to be made with
 * the key above (test builds carry a throwaway key). */
const testAddress = name => {
  const t = Services.env.get(name);
  return /^https?:\/\/127\.0\.0\.1:\d{2,5}$/.test(t) ? t : "";
};
const TEST = testAddress("DADSFAM_UPDATE_TEST");
const TEST_FILES = TEST ? testAddress("DADSFAM_UPDATE_TEST_FILES") : "";
/* With it, a test may also say how this copy was installed, and name a program that stands in for pkexec or the installer
 * and gets the same arguments. Without DADSFAM_UPDATE_TEST both are ignored. */
const TEST_KIND = TEST && ["rpm", "pacman", "exe"].includes(Services.env.get("DADSFAM_UPDATE_TEST_KIND")) ? Services.env.get("DADSFAM_UPDATE_TEST_KIND") : "";
const TEST_RUN = TEST ? Services.env.get("DADSFAM_UPDATE_TEST_RUN") : "";
const API = `${TEST || "https://api.github.com"}/repos/${REPO}/releases/latest`;
const DOWNLOADS = `${TEST || "https://github.com"}/${REPO}/releases/download/`;
const PAGES = `${TEST || "https://github.com"}/${REPO}/releases/`;

const state = {
  /** idle, checking, newest, found, downloading, installing, restart, problem */
  phase: "idle",
  message: "",
  percent: 0,
  /** what the last check found: { version, page, asset: { name, size, url }, sums, sig } */
  release: null,
  busy: false,
};
const listeners = new Set();
let timer = null, started = false, how = null;

function tell(phase, message = "", extra = {}) {
  Object.assign(state, { phase, message }, extra);
  for (const fn of [...listeners]) safe("update news", fn);
}

/* ---- versions ---- */

const parse = v => (/^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$/.exec(v || "") || []).slice(1).map(Number);
/** 1 when a is newer than b, -1 when older, 0 when the same. Anything that isn't X.Y.Z is never newer. */
export function compare(a, b) {
  const x = parse(a), y = parse(b);
  if (x.length != 3 || y.length != 3) return x.length == 3 && y.length != 3 ? 1 : x.length != 3 && y.length == 3 ? -1 : 0;
  for (let i = 0; i < 3; i++) if (x[i] != y[i]) return x[i] > y[i] ? 1 : -1;
  return 0;
}

/* ---- what this computer has, and so which file it needs ---- */

async function run(command, args) {
  const { Subprocess } = ChromeUtils.importESModule("resource://gre/modules/Subprocess.sys.mjs");
  const p = await Subprocess.call({ command, arguments: args, stderr: "stdout" });
  let out = "";
  for (let part; (part = await p.stdout.readString()) && out.length < 65536;) out += part;
  const { exitCode } = await p.wait();
  return { code: exitCode, out: out.trim() };
}

/** "rpm", "pacman" or "exe": how this copy was installed. null when it wasn't installed from a DadsFam package (a test
 * copy, a folder somebody unpacked), and then it can't update itself. */
async function installedBy() {
  if (how !== null) return how || null;
  how = "";
  if (TEST_KIND) how = TEST_KIND;
  else if (WINDOWS) {
    const { launcher } = ChromeUtils.importESModule("resource://dadsfam/ui/windows.sys.mjs");
    if (launcher()) how = "exe";
  } else if (Services.dirsvc.get("GreD", Ci.nsIFile).path.startsWith("/opt/dadsfam-browser/") && await IOUtils.exists(HELPER)) {
    for (const [tool, args, kind] of [["/usr/bin/rpm", ["-q", "dadsfam-browser"], "rpm"], ["/usr/bin/pacman", ["-Q", "dadsfam-browser"], "pacman"]]) {
      if (!(await IOUtils.exists(tool))) continue;
      if ((await safe("package manager", () => run(tool, args), { code: 1 })).code == 0) { how = kind; break; }
    }
  }
  return how || null;
}

export function assetName(kind, version) {
  return { rpm: `dadsfam-browser-${version}-1.x86_64.rpm`, pacman: `dadsfam-browser-${version}-1-x86_64.pkg.tar.zst`,
    exe: `DadsFam-Browser-Setup-${version}.exe` }[kind];
}

/* ---- the network: GitHub only, HTTPS only, no cookies, nothing kept, sizes limited ---- */

/** Why an address may not be used, or "" when it may: GitHub's own, over HTTPS, without a port or a name and password.
 * step: GitHub sent the request on to it, and then GitHub's file store counts as well. */
export function refusal(uri, step = false) {
  if (TEST && (uri.prePath == TEST || (TEST_FILES && uri.prePath == TEST_FILES))) return "";
  let host = "";
  try { host = uri.asciiHost; } catch (e) {}
  if (uri.scheme != "https") return `an address without a secure connection (${uri.scheme}://${host})`;
  if (!(HOSTS.has(host) || (step && host.endsWith(STORE))) || uri.port != -1 || uri.userPass) return `an address that isn't GitHub's (${host})`;
  return "";
}

/** What went wrong, without a full stop at the end (one is put after it). */
const sentence = e => String(e?.message || e).trim().replace(/\.+$/, "");
const header = (channel, name) => { try { return channel.getResponseHeader(name); } catch (e) { return ""; } };
const offline = text => Object.assign(new Error(text), { offline: true });

/** What a failed connection means. A certificate that can't be checked is most often a computer clock that is wrong. */
function unreachable(status, otherwise = "no answer from GitHub") {
  if (status == Cr.NS_ERROR_REDIRECT_LOOP) return new Error(`GitHub sent it on more than ${HOPS} times`);
  // the engine's security module (21): NSS's own TLS and certificate errors, and those of its certificate checker,
  // mozilla::pkix (an expired certificate, one that isn't valid yet, one nobody trusted signed)
  if (((status >>> 16) & 0x1fff) - 0x45 == 21) return Object.assign(new Error("the secure connection to GitHub couldn't be checked"), { clock: true });
  return offline(otherwise);
}

/** What an answer from GitHub means: null when it is the file, or what is wrong with it. missing: what a 404 means. */
function judge(answer, limit, missing) {
  const status = answer.responseStatus;
  // GitHub's own way of saying that this internet address has asked too often: 403 or 429, with how long to wait
  if (status == 429 || (status == 403 && (header(answer, "x-ratelimit-remaining") == "0" || header(answer, "retry-after")))) {
    const now = Date.now() / 1000, after = Number(header(answer, "retry-after")), reset = Number(header(answer, "x-ratelimit-reset"));
    // until when, as GitHub says it (a day at most, whatever it says)
    const until = Math.min(now + 24 * 3600, after > 0 ? now + after : reset > now ? reset : 0);
    const minutes = until ? Math.ceil((until - now) / 60) : 0;
    const wait = !minutes ? "a while" : minutes <= 90 ? `about ${minutes} minute${minutes == 1 ? "" : "s"}` : `about ${Math.round(minutes / 60)} hours`;
    return Object.assign(new Error(`GitHub is busy: it has had too many questions from this internet address, and asks to wait ${wait}`),
      { busy: true, status, until: Math.ceil(until) });
  }
  if (status == 404) return Object.assign(new Error(missing), { status });
  if (status != 200) return Object.assign(new Error(`GitHub answered ${status}`), { status });
  if (answer.contentLength > limit) return new Error("the file is bigger than it may be");
  return null;
}

/** The sentence after what went wrong: what people can do about it, or what happens next. */
function advice(e) {
  if (e?.busy) return " It looks again by itself.";
  if (e?.clock) return " Check that this computer's date and time are right.";
  if (e?.offline) return " Is the internet on?";
  return "";
}

/** What a 404 means when it isn't the API's answer: one of the files of a release GitHub has just named. */
const GONE = "one of the update's files wasn't found on GitHub";

function download(url, limit, { accept = "", progress = null, missing = GONE } = {}) {
  const { NetUtil } = ChromeUtils.importESModule("resource://gre/modules/NetUtil.sys.mjs");
  return new Promise((resolve, reject) => {
    let failed = null, hops = 0;
    const uri = Services.io.newURI(url);
    const why = refusal(uri);
    if (why) { reject(new Error(`it was asked to fetch from ${why}`)); return; }
    const channel = NetUtil.newChannel({ uri, loadUsingSystemPrincipal: true });
    // no cookies or passwords are sent or kept (on every step: the flags go with the download when GitHub sends it on)
    channel.loadFlags |= Ci.nsIRequest.LOAD_BYPASS_CACHE | Ci.nsIRequest.INHIBIT_CACHING | Ci.nsIRequest.LOAD_ANONYMOUS;
    const http = channel.QueryInterface(Ci.nsIHttpChannel);
    http.redirectionLimit = HOPS + 1;                  // the engine's own stop, behind ours
    if (accept) http.setRequestHeader("Accept", accept, false);
    channel.notificationCallbacks = {
      QueryInterface: ChromeUtils.generateQI(["nsIInterfaceRequestor", "nsIChannelEventSink"]),
      getInterface(iid) { return this.QueryInterface(iid); },
      // asked before every step on to another address, the first and every one after it
      asyncOnChannelRedirect(from, to, flags, callback) {
        const next = refusal(to.URI, true);
        if (!(flags & Ci.nsIChannelEventSink.REDIRECT_INTERNAL) && ++hops > HOPS) failed ||= new Error(`GitHub sent it on more than ${HOPS} times`);
        else if (next) failed ||= new Error(`it was sent on to ${next}`);
        else { callback.onRedirectVerifyCallback(Cr.NS_OK); return; }
        callback.onRedirectVerifyCallback(Cr.NS_ERROR_ABORT);
      },
    };
    const parts = [];
    let got = 0, size = -1;
    channel.asyncOpen({
      /* When GitHub sends the download on to its file store, the file comes on a channel of its own: request, not the
       * first channel, which only ever holds GitHub's "302 Found". (2.1.0 to 3.0.0 read the first one, and stopped there.) */
      onStartRequest(request) {
        if (!failed) {
          try {
            const answer = request.QueryInterface(Ci.nsIHttpChannel);
            const where = refusal(answer.URI, true);
            if (!Components.isSuccessCode(request.status)) failed = unreachable(request.status);
            else if (where) failed = new Error(`the answer came from ${where}`);
            else {
              failed = judge(answer, limit, missing);
              size = answer.contentLength;
            }
          } catch (e) {
            failed = offline("no answer from GitHub");
          }
        }
        if (failed) request.cancel(Cr.NS_BINDING_ABORTED);
      },
      onDataAvailable(request, stream, offset, count) {
        const bytes = new Uint8Array(NetUtil.readInputStream(stream, count));
        if (failed) return;
        got += bytes.length;
        if (got > limit) {
          failed = new Error("the file is bigger than it may be");
          request.cancel(Cr.NS_BINDING_ABORTED);
          return;
        }
        parts.push(bytes);
        if (progress && size > 0) progress(Math.min(99, Math.floor((got * 100) / size)));
      },
      onStopRequest(request, status) {
        if (failed) { reject(failed); return; }
        if (!Components.isSuccessCode(status)) { reject(unreachable(status, "the download stopped")); return; }
        const all = new Uint8Array(got);
        let at = 0;
        for (const p of parts) { all.set(p, at); at += p.length; }
        resolve(all);
      },
    });
  });
}

/* What went wrong out there (no internet, GitHub, a file that isn't right) is said in Settings and in the browser console,
 * but isn't one of our layer's own faults, which the self test counts. Only a fault in this code itself is. */
function trouble(where, e) {
  if (e instanceof TypeError || e instanceof ReferenceError || e instanceof RangeError) note(where, e);
  else console.warn(`DadsFam ${where}: ${e?.message || e}`);
}

/* ---- checking what came ---- */

let sandbox = null;
function subtle() {
  if (globalThis.crypto?.subtle) return globalThis.crypto.subtle;
  sandbox ||= Cu.Sandbox(Services.scriptSecurityManager.getSystemPrincipal(), { wantGlobalProperties: ["crypto"] });
  return sandbox.crypto.subtle;
}
const fromBase64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
const hex = bytes => Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");

/** The first 8 bytes of the key's SHA-256, as 16 hex digits: which key made a signature. */
export async function keyId(raw) {
  return hex(await subtle().digest("SHA-256", raw)).slice(0, 16);
}

/** true when sigText holds a signature over exactly these bytes, made with one of our keys.
 * SHA256SUMS.sig has one line per signature: "ed25519 KEYID BASE64". Other lines are left alone. */
export async function signedByUs(bytes, sigText, keys = KEYS) {
  for (const line of String(sigText).split(/\r?\n/)) {
    const m = /^ed25519 ([0-9a-f]{16}) ([A-Za-z0-9+/]{86}==)$/.exec(line.trim());
    if (!m) continue;
    for (const k of keys) {
      if (!/^[A-Za-z0-9+/]{43}=$/.test(k)) continue;
      const raw = fromBase64(k);
      if (raw.length != 32 || (await keyId(raw)) != m[1]) continue;
      const key = await subtle().importKey("raw", raw, { name: "Ed25519" }, false, ["verify"]);
      if (await subtle().verify({ name: "Ed25519" }, key, fromBase64(m[2]), bytes)) return true;
    }
  }
  return false;
}

/** The SHA-256 that SHA256SUMS gives for one file name. null if it isn't there exactly once, or a line looks wrong. */
export function sumFor(text, name) {
  let found = null, times = 0;
  for (const line of String(text).split("\n")) {
    if (!line.trim()) continue;
    const m = /^([0-9a-f]{64})[ \t]+\*?([A-Za-z0-9._+-]{1,200})\r?$/.exec(line);
    if (!m) return null;
    if (m[2] == name) { found = m[1]; times++; }
  }
  return times == 1 ? found : null;
}

/** Windows: the installer's own version information has to say DadsFam Browser, and this version. */
export function setupSays(bytes, version) {
  const text = new TextDecoder("utf-16le").decode(bytes);
  const v = version.replace(/\./g, "\\.");
  return /ProductName\0+DadsFam Browser\0/.test(text) && new RegExp(`ProductVersion\\0+${v}\\0`).test(text);
}

/* ---- the steps ---- */

/** Ask GitHub for the newest release. quiet: the daily look, which says nothing when nothing is new. */
async function check({ quiet = false } = {}) {
  if (state.busy) return state;
  state.busy = true;
  const before = { phase: state.phase, message: state.message, manual: state.manual };
  tell("checking", "Looking for a newer version…");
  try {
    const kind = await installedBy();
    const text = new TextDecoder().decode(await download(API, LIMIT.api, { accept: "application/vnd.github+json",
      missing: "DadsFam's release page wasn't found on GitHub" }));
    const r = JSON.parse(text);
    Services.prefs.setIntPref(LAST, Math.floor(Date.now() / 1000));
    Services.prefs.clearUserPref(WAIT);
    Services.prefs.clearUserPref(BUSY);
    const m = /^v(\d{1,4}\.\d{1,4}\.\d{1,4})$/.exec(r?.tag_name || "");
    if (!m || r.draft || r.prerelease) throw new Error("GitHub's answer doesn't look like a DadsFam release");
    const version = m[1];
    if (compare(version, VERSION) <= 0) {
      Services.prefs.clearUserPref(KNOWN);
      state.release = null;
      tell("newest", "You have the newest version.");
      return state;
    }
    const page = typeof r.html_url == "string" && r.html_url == `${PAGES}tag/v${version}` ? r.html_url : `${PAGES}tag/v${version}`;
    const assets = new Map((Array.isArray(r.assets) ? r.assets : []).map(a => [a?.name, a]));
    const pick = name => {
      const a = assets.get(name);
      if (!a || a.browser_download_url != DOWNLOADS + `v${version}/` + name) return null;
      return { name, size: Number(a.size) || 0, url: a.browser_download_url };
    };
    const sums = pick("SHA256SUMS"), sig = pick("SHA256SUMS.sig");
    const asset = kind ? pick(assetName(kind, version)) : null;
    Services.prefs.setStringPref(KNOWN, version);
    state.release = { version, page, asset, sums, sig, kind };
    if (!kind) tell("found", `Version ${version} is out. This copy wasn't installed from a DadsFam package, so get it from the DadsFam page.`, { manual: true });
    else if (!asset || !sums || !sig) tell("found", `Version ${version} is out, but its files aren't all there yet. It is tried again later.`, { manual: true });
    else tell("found", `Version ${version} is ready to install.`, { manual: false });
    return state;
  } catch (e) {
    const now = Math.floor(Date.now() / 1000);
    if (e?.status == 404) {
      // GitHub doesn't know DadsFam's release page (not one release there, or the page moved): it is asked again tomorrow
      Services.prefs.setIntPref(LAST, now);
      state.release = null;
    } else if (e?.busy) {
      // Told to wait: the daily look waits as long as GitHub says, and longer each time it is told so in a row (1, 2, 4, 8
      // and 16 hours, then a day), so that a household behind one shared internet address doesn't use up GitHub's 60
      // questions an hour.
      const times = Math.min(pref.int(BUSY) + 1, 9);
      Services.prefs.setIntPref(BUSY, times);
      Services.prefs.setIntPref(WAIT, Math.max(now + Math.min(DAY, 3600 * 2 ** (times - 1)), e.until || 0));
    }
    trouble("update check", e);
    // The daily look says nothing, and an update it had found before stays there to be had (unless GitHub doesn't know
    // DadsFam's release page any more). It tries again within the hour: the time of the last look is only kept when
    // GitHub answered.
    if (quiet && before.phase == "found" && e?.status != 404) tell("found", before.message, { manual: before.manual });
    else tell(quiet ? "idle" : "problem", quiet ? "" : `Couldn't look for updates: ${sentence(e)}.` +
      (e?.status == 404 ? " It looks again tomorrow." : advice(e)));
    return state;
  } finally {
    state.busy = false;
  }
}

/** Fetch, check and install what check() found. */
async function install() {
  const rel = state.release;
  if (state.busy || !rel?.asset || !rel.sums || !rel.sig || state.manual) return false;
  state.busy = true;
  try {
    tell("downloading", "Downloading the update…", { percent: 0 });
    const sums = await download(rel.sums.url, LIMIT.sums);
    const sig = new TextDecoder().decode(await download(rel.sig.url, LIMIT.sig));
    if (!(await signedByUs(sums, sig))) throw new Error("the update isn't signed with DadsFam's key, so it wasn't installed");
    const want = sumFor(new TextDecoder().decode(sums), rel.asset.name);
    if (!want) throw new Error("the update's file isn't listed in its checksums");
    const pkg = await download(rel.asset.url, LIMIT.pkg, { progress: p => tell("downloading", `Downloading the update… ${p}%`, { percent: p }) });
    if (hex(await subtle().digest("SHA-256", pkg)) != want) throw new Error("the download doesn't match its checksum, so it wasn't installed");
    if (rel.kind == "exe" && !setupSays(pkg, rel.version)) throw new Error("the installer doesn't say it is this version of DadsFam Browser");

    // A folder of our own, that only this person can open
    const base = WINDOWS ? PathUtils.join(Services.dirsvc.get("LocalAppData", Ci.nsIFile).path, "DadsFam Browser", "updates")
      : PathUtils.join(Services.env.get("XDG_CACHE_HOME") || PathUtils.join(Services.dirsvc.get("Home", Ci.nsIFile).path, ".cache"), "dadsfam-browser", "updates");
    await IOUtils.remove(base, { recursive: true, ignoreAbsent: true });
    await IOUtils.makeDirectory(base, { permissions: 0o700 });
    const file = name => PathUtils.join(base, name);
    await IOUtils.write(file(rel.asset.name), pkg, { mode: "create" });
    await IOUtils.write(file("SHA256SUMS"), sums, { mode: "create" });
    await IOUtils.writeUTF8(file("SHA256SUMS.sig"), sig, { mode: "create" });

    tell("installing", rel.kind == "exe" ? "Installing the update…" : "Installing the update. Your computer asks for your password.");
    if (rel.kind == "exe") {
      const r = TEST_RUN ? await run(TEST_RUN, [file(rel.asset.name), "/S"]) : await run(file(rel.asset.name), ["/S"]);
      if (r.code != 0) throw new Error(`the installer stopped (${r.code})`);
    } else {
      const files = [file(rel.asset.name), file("SHA256SUMS"), file("SHA256SUMS.sig")];
      const r = await run(TEST_RUN || "/usr/bin/pkexec", [HELPER, ...files]);
      // pkexec: 126 when the password window was closed, 127 when no password window could be shown (no polkit agent
      // running) or this account may not install programs at all
      if (r.code == 126) { tell("found", "Nothing was installed: the password window was closed. Press Update to try again."); return false; }
      if (r.code == 127) {
        // the files stay where they are, so that the line below works as it is
        tell("problem", "Nothing was installed: this computer didn't let the update be installed from here (no password window " +
          "came up, or this account may not install programs). To install it yourself, type this in a Terminal: " +
          `pkexec ${HELPER} ${files.map(f => `"${f}"`).join(" ")}`, { manual: true });
        return false;
      }
      if (r.code != 0) throw new Error(r.out.split("\n").filter(Boolean).at(-1) || `the installer stopped (${r.code})`);
    }
    await IOUtils.remove(base, { recursive: true, ignoreAbsent: true });
    Services.prefs.clearUserPref(KNOWN);
    const { updates } = ChromeUtils.importESModule("resource://dadsfam/ui/updates.sys.mjs");
    await safe("engine look", () => updates.look());
    tell("restart", `Version ${rel.version} is installed. Restart the browser to use it. Your tabs come back.`);
    return true;
  } catch (e) {
    trouble("update", e);
    // the helper's own last line may already say that nothing was installed
    const why = sentence(e);
    tell("problem", `The update didn't work: ${why}.${/Nothing was (changed|installed)$/.test(why) ? "" : " Nothing was changed."}` +
      (e?.clock || e?.offline ? advice(e) : ""));
    return false;
  } finally {
    state.busy = false;
  }
}

function tick() {
  if (!pref.bool(CHECK, true) || state.busy || ["restart", "downloading", "installing"].includes(state.phase)) return;
  const now = Date.now() / 1000, since = now - pref.int(LAST), wait = pref.int(WAIT) - now;
  // a time in the future that can't be right (the computer's clock was wrong then, and has been put right) counts as none
  if ((since >= DAY || since < -3600) && (wait <= 0 || wait > 2 * DAY)) check({ quiet: true });
}

export const updater = {
  state,
  listeners,
  check,
  install,
  installedBy,
  get every() { return pref.bool(CHECK, true); },
  set every(on) { Services.prefs.setBoolPref(CHECK, !!on); if (on) tick(); },
  get last() { return pref.int(LAST); },

  /** Once per browser: the first look 45 seconds after the start, then every hour whether a day has gone by. */
  ready() {
    if (started) return;
    started = true;
    // the engine updater's start check, and other starts without a window: nothing to look for
    if (Services.env.exists("DADSFAM_SELFTEST") || Services.env.get("MOZ_HEADLESS")) return;
    const known = pref.str(KNOWN);
    if (compare(known, VERSION) > 0) tell("found", `Version ${known} is out. Press Update to get it.`, { release: null, manual: false });
    timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
    timer.initWithCallback(() => {
      tick();
      timer.initWithCallback(() => tick(), HOUR, Ci.nsITimer.TYPE_REPEATING_SLACK);
    }, TEST ? 1000 : FIRST, Ci.nsITimer.TYPE_ONE_SHOT);
  },

  /** Update pressed while all we know is a version number from an earlier day: look again first, then install. */
  async go() {
    if (!state.release?.asset) await check();
    if (state.phase == "found" && !state.manual) return install();
    return false;
  },
};
