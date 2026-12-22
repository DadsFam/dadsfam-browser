/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "update.h"
#include "net.h"
#include "pgp.h"
#include "shell.h"
#include "../src/brand.h"
#include "../src/os.h"
#include <wincrypt.h>
#include <wintrust.h>
#include <softpub.h>
#include <tlhelp32.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* Mozilla Software Releases <release@mozilla.com> primary key fingerprint. */
#define PIN "14F26682D0916CDD81E37B6D61B7B526D98F0353"
#define PLACE L"win64/en-GB/"
#define RELEASES L"https://archive.mozilla.org/pub/firefox/releases"
#define VERSIONS L"https://product-details.mozilla.org/1.0/firefox_versions.json"

void (*update_progress)(const Progress *p) = NULL;
volatile LONG update_stop = 0;

static Progress now;
static wchar_t *ours;                 /* this version of DadsFam Browser */
static HANDLE stop_event;

static int stopping(void) {
  if (stop_event && WaitForSingleObject(stop_event, 0) == WAIT_OBJECT_0) update_stop = 1;
  return update_stop != 0;
}

/* ---------------------------------------------------- what is here ---------------------------------------------------- */

static wchar_t *fact(const wchar_t *folder, const wchar_t *file, const char *key) {
  wchar_t *p = wfmt(L"%ls\\%ls", folder, file), *w = NULL;
  char *text = read_file(p, NULL), *line;
  size_t n = strlen(key);
  for (line = text; line && *line; line = strchr(line, '\n'), line = line ? line + 1 : NULL)
    if (!strncmp(line, key, n) && line[n] == '=') {
      char *v = line + n + 1;
      v[strcspn(v, "\r\n")] = 0;
      w = to_wide(v);
      break;
    }
  free(text);
  free(p);
  return w;
}
wchar_t *engine_fact(const wchar_t *folder, const char *key) { return fact(folder, L"application.ini", key); }
wchar_t *layer_fact(const wchar_t *folder, const char *key) { return fact(folder, L"dadsfam-layer", key); }

static int fact_is(wchar_t *value, const wchar_t *want) {
  int yes = value && !wcscmp(value, want);
  free(value);
  return yes;
}

static int whole_engine(const wchar_t *folder) {
  static const wchar_t *const need[] = { L"firefox.exe", L"xul.dll", L"mozglue.dll", L"omni.ja", L"browser\\omni.ja", L"application.ini" };
  for (size_t i = 0; i < sizeof need / sizeof *need; i++) {
    wchar_t *p = wfmt(L"%ls\\%ls", folder, need[i]);
    int there = is_file(p);
    free(p);
    if (!there) return 0;
  }
  return 1;
}

static int good_name(const wchar_t *s) {
  if (!*s || *s == L'.' || wcslen(s) > 80 || wcsstr(s, L"..")) return 0;
  for (; *s; s++) if (!(iswalnum(*s) && *s < 128) && *s != L'.' && *s != L'-') return 0;
  return 1;
}

struct newest { wchar_t *path; uint64_t time; };
static void newer(const wchar_t *path, const wchar_t *name, void *ctx) {
  struct newest *best = ctx;
  wchar_t *mark = wfmt(L"%ls\\dadsfam-layer", path);
  uint64_t t = file_time(mark);
  free(mark);
  if (!good_name(name) || !whole_engine(path) || (best->path && t <= best->time)) return;
  free(best->path);
  best->path = wfmt(L"%ls", path);
  best->time = t;
}
static void any_old(const wchar_t *path, const wchar_t *name, void *ctx) {
  struct newest *best = ctx;
  if (!_wcsnicmp(name, L"engine", 6) && _wcsicmp(name, L"engines") && !best->path && whole_engine(path)) best->path = wfmt(L"%ls", path);
}

/* Normally the one that "current" names. If an update was cut off or that file is gone, the newest one that is whole, and
 * else the engine of version 1. */
wchar_t *engine_in_use(void) {
  struct newest best = { NULL, 0 };
  char *text = read_file(at.current, NULL);
  if (text) {
    wchar_t *name = to_wide(text), *path;
    name[wcscspn(name, L"\r\n \t")] = 0;
    path = good_name(name) ? wfmt(L"%ls\\%ls", at.engines, name) : NULL;
    free(name);
    free(text);
    if (path && whole_engine(path)) return path;
    free(path);
  }
  each_folder(at.engines, newer, &best);
  if (!best.path && whole_engine(at.old)) best.path = wfmt(L"%ls", at.old);
  if (!best.path) each_folder(at.app, any_old, &best);
  return best.path;
}

int folder_in_use(const wchar_t *folder) {
  HANDLE all = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
  PROCESSENTRY32W e = { .dwSize = sizeof e };
  wchar_t *inside = wfmt(L"%ls\\", folder), path[4096];
  size_t n = wcslen(inside);
  int yes = 0;
  if (all != INVALID_HANDLE_VALUE) {
    for (BOOL more = Process32FirstW(all, &e); more && !yes; more = Process32NextW(all, &e)) {
      HANDLE p = e.th32ProcessID ? OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, e.th32ProcessID) : NULL;
      DWORD len = 4096;
      if (p && QueryFullProcessImageNameW(p, 0, path, &len) && !_wcsnicmp(path, inside, n)) yes = 1;
      if (p) CloseHandle(p);
    }
    CloseHandle(all);
  }
  free(inside);
  return yes;
}

/* ---------------------------------------------------- telling ---------------------------------------------------- */

/* The same small file as on Linux: the browser reads it to say how things stand. Never anything private in it. */
static void status(const wchar_t *state, const wchar_t *step) {
  wchar_t *dir = engine_in_use(), *v = dir ? engine_fact(dir, "Version") : NULL, *lv = dir ? layer_fact(dir, "version") : NULL,
          *ll = dir ? layer_fact(dir, "level") : NULL, *w;
  char *text;
  now.step = step;
  now.state = !wcscmp(state, L"ok") ? 1 : !wcscmp(state, L"problem") ? 2 : 0;
  if (now.state == 1) now.percent = 100;
  w = wfmt(L"state=%ls\nstep=%ls\npercent=%d\nengine=%ls\nlayer=%ls\nlevel=%ls\nwhen=%I64d\nmessage=%ls\n", state, step, now.percent,
           v ? v : L"", lv ? lv : L"", ll ? ll : L"", (long long)time(NULL), now.state == 2 ? now.message : L"");
  text = to_utf8(w);
  write_file(at.status, text, strlen(text));
  if (update_progress) update_progress(&now);
  free(text); free(w); free(dir); free(v); free(lv); free(ll);
}

static int fail(const wchar_t *plain, const wchar_t *fmt, ...) {
  wchar_t line[1024];
  va_list ap;
  va_start(ap, fmt);
  _vsnwprintf(line, 1023, fmt, ap);
  va_end(ap);
  line[1023] = 0;
  note(L"ERROR: %ls", line);
  if (!stopping()) _snwprintf(now.message, 511, L"%ls", plain);
  else _snwprintf(now.message, 511, L"It was stopped before it was ready. It goes on where it left off next time.");
  return 0;
}

static void brand_line(const char *line) {
  wchar_t *w = to_wide(line);
  note(L"%ls", w);
  free(w);
}

/* ---------------------------------------------------- our layer ---------------------------------------------------- */

/* Takes out everything that this or an older DadsFam layer ever put into an engine folder. */
static void undress(const wchar_t *e) {
  static const wchar_t *const gone[] = { L"dadsfam", L"dadsfam-start", L"dadsfam.cfg", L"defaults\\pref\\autoconfig.js",
    L"distribution\\policies.json", L"distribution\\distribution.ini", L"dadsfam-layer" };
  for (size_t i = 0; i < sizeof gone / sizeof *gone; i++) {
    wchar_t *p = wfmt(L"%ls\\%ls", e, gone[i]);
    remove_tree(p);
    free(p);
  }
}

static int put(const wchar_t *e, const wchar_t *what, const wchar_t *where) {
  wchar_t *a = wfmt(L"%ls\\%ls", at.layer, what), *b = wfmt(L"%ls\\%ls", e, where);
  int ok = is_dir(a) ? copy_tree(a, b) : copy_into(a, b);
  free(a);
  free(b);
  return ok;
}
/* These may be missing without harm. */
static void put_if_there(const wchar_t *e, const wchar_t *what, const wchar_t *where) {
  wchar_t *a = wfmt(L"%ls\\%ls", at.layer, what);
  if (is_file(a)) put(e, what, where);
  free(a);
}

static const wchar_t *const LEVELS[] = { L"full", L"nobrand", L"plain", L"bare" };

/* Makes the folder "fresh" out of an engine folder. The files are shared with it, not copied.
 *   full     everything
 *   nobrand  our window and pages on the engine's own names and icons
 *   plain    the engine's own window, with our settings
 *   bare     only the protection rules (uBlock, Shield DNS, no reports) */
static int build(const wchar_t *from, const wchar_t *fresh, int level, const wchar_t *origin) {
  wchar_t *p, *w;
  char *text;
  int ok = 1;
  remove_tree(fresh);
  if (!link_tree(from, fresh)) return 0;
  undress(fresh);
  if (!put(fresh, L"policies.json", L"distribution\\policies.json")) return 0;
  if (level < 3) {
    if (!put(fresh, L"autoconfig.js", L"defaults\\pref\\autoconfig.js") || !put(fresh, L"dadsfam.cfg", L"dadsfam.cfg") ||
        !put(fresh, L"distribution.ini", L"distribution\\distribution.ini") || !put(fresh, L"dadsfam", L"dadsfam")) return 0;
    /* the engine looks for a window's icon under the name of that kind of window */
    static const wchar_t *const windows[] = { L"main-window", L"default", L"places", L"aboutDialog", L"BrowserToolbox" };
    for (size_t i = 0; i < sizeof windows / sizeof *windows; i++) {
      p = wfmt(L"browser\\chrome\\icons\\default\\%ls.ico", windows[i]);
      put_if_there(fresh, L"icons\\main-window.ico", p);
      free(p);
    }
    put_if_there(fresh, L"tiles\\150.png", L"browser\\VisualElements\\VisualElements_150.png");
    put_if_there(fresh, L"tiles\\70.png", L"browser\\VisualElements\\VisualElements_70.png");
    put_if_there(fresh, L"tiles\\private-150.png", L"browser\\VisualElements\\PrivateBrowsing_150.png");
    put_if_there(fresh, L"tiles\\private-70.png", L"browser\\VisualElements\\PrivateBrowsing_70.png");
    put_if_there(fresh, L"tiles\\engine.xml", L"firefox.VisualElementsManifest.xml");
    put_if_there(fresh, L"tiles\\private.xml", L"private_browsing.VisualElementsManifest.xml");
  }
  if (level == 2) { p = wfmt(L"%ls\\dadsfam\\ui", fresh); remove_tree(p); free(p); }
  if (level == 0) {
    char *e = to_utf8(fresh), *b;
    p = wfmt(L"%ls\\brand", at.layer);
    b = to_utf8(p);
    say_to = brand_line;
    ok = brand_engine(e, b, NULL) != 0;
    free(p); free(e); free(b);
    if (!ok) return 0;
  }
  p = wfmt(L"%ls\\dadsfam-layer", fresh);
  w = wfmt(L"version=%ls\nlevel=%ls\nfrom=%ls\nchecked=no\n", ours, LEVELS[level], origin);
  text = to_utf8(w);
  ok = write_file(p, text, strlen(text));
  free(p); free(w); free(text);
  return ok;
}

/* Runs a program and waits for it and everything it started. -1 = couldn't be started, -2 = took too long or was stopped. */
static int run(const wchar_t *exe, const wchar_t *args, DWORD most, const wchar_t *until) {
  STARTUPINFOW si = { .cb = sizeof si, .dwFlags = STARTF_USESHOWWINDOW, .wShowWindow = SW_HIDE };
  PROCESS_INFORMATION pi;
  JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit = { 0 };
  wchar_t *cmd = wfmt(L"\"%ls\" %ls", exe, args);
  HANDLE job = CreateJobObjectW(NULL, NULL);
  ULONGLONG start = GetTickCount64(), seen = 0;
  DWORD code = (DWORD)-2;
  limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
  if (job) SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limit, sizeof limit);
  if (!CreateProcessW(exe, cmd, NULL, NULL, FALSE, CREATE_SUSPENDED | CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
    note(L"can't start %ls (%lu)", exe, GetLastError());
    free(cmd);
    if (job) CloseHandle(job);
    return -1;
  }
  free(cmd);
  if (job && !AssignProcessToJobObject(job, pi.hProcess)) { CloseHandle(job); job = NULL; }
  ResumeThread(pi.hThread);
  CloseHandle(pi.hThread);
  while (GetTickCount64() - start < most && !stopping()) {
    JOBOBJECT_BASIC_ACCOUNTING_INFORMATION all;
    int gone = WaitForSingleObject(pi.hProcess, 100) == WAIT_OBJECT_0;
    if (gone && job && QueryInformationJobObject(job, JobObjectBasicAccountingInformation, &all, sizeof all, NULL) && all.ActiveProcesses) {
      gone = 0;                                        /* the first one only started the real one */
      Sleep(100);
    }
    if (gone) { GetExitCodeProcess(pi.hProcess, &code); break; }
    if (until && is_file(until) && file_size(until)) {  /* the answer is there: a little time to close, no more */
      if (!seen) seen = GetTickCount64();
      else if (GetTickCount64() - seen > 8000) { code = 0; break; }
    }
  }
  if (WaitForSingleObject(pi.hProcess, 0) != WAIT_OBJECT_0 && !job) TerminateProcess(pi.hProcess, 1);
  CloseHandle(pi.hProcess);
  if (job) { TerminateJobObject(job, 1); CloseHandle(job); }    /* nothing of it stays behind */
  return (int)code;
}

static const wchar_t *const CHECK_ENV[] = { L"MOZ_HEADLESS", L"MOZ_CRASHREPORTER_DISABLE", L"DADSFAM_SELFTEST" };

/* Starts an engine once, without a window and with a throwaway profile. 0 = it works, 1 = it doesn't, 2 = wasn't tried. */
static int try_engine(const wchar_t *dir) {
  wchar_t temp[MAX_PATH + 2], *work, *profile, *answer, *log, *exe, *args, *level = layer_fact(dir, "level"), instead[1024] = L"";
  int verdict = 1, whole;
  char *text;
  GetEnvironmentVariableW(L"DFB_CHECK", instead, 1024);          /* only for tests: "none", or a program to ask */
  if (!wcscmp(instead, L"none")) { free(level); return 2; }
  if (*instead) {
    args = wfmt(L"\"%ls\"", dir);
    verdict = run(instead, args, 60000, NULL);
    free(args);
    free(level);
    return verdict < 0 ? 2 : verdict;
  }
  if (!GetTempPathW(MAX_PATH, temp)) { free(level); return 2; }
  work = wfmt(L"%lsdfb-check-%lu", temp, GetCurrentProcessId());
  profile = wfmt(L"%ls\\profile", work);
  log = wfmt(L"%ls\\page.png", work);
  answer = wfmt(L"%ls\\answer", work);
  exe = wfmt(L"%ls\\firefox.exe", dir);
  remove_tree(work);
  if (!make_dir(profile)) { remove_tree(work); verdict = 2; goto out; }
  whole = level && (!wcscmp(level, L"full") || !wcscmp(level, L"nobrand"));
  SetEnvironmentVariableW(CHECK_ENV[0], L"1");
  SetEnvironmentVariableW(CHECK_ENV[1], L"1");
  if (whole) SetEnvironmentVariableW(CHECK_ENV[2], answer);     /* our own layer looks at the window and writes down what it finds */
  args = whole ? wfmt(L"--headless --no-remote -profile \"%ls\"", profile)
               : wfmt(L"--headless --no-remote -profile \"%ls\" --screenshot \"%ls\" \"data:text/html,<h1>hello</h1>\"", profile, log);
  run(exe, args, 90000, whole ? answer : log);
  for (int i = 0; i < 3; i++) SetEnvironmentVariableW(CHECK_ENV[i], NULL);
  free(args);
  if (whole) {
    text = read_file(answer, NULL);
    if (text && strstr(text, "\"ok\":true")) { verdict = 0; note(L"start check: window, menu and pages work"); }
    else {
      wchar_t *w = text ? to_wide(text) : wfmt(L"no answer");
      w[wcslen(w) > 1200 ? 1200 : wcslen(w)] = 0;
      note(L"start check (%ls): %ls", level, w);
      free(w);
    }
    free(text);
  } else if (file_size(log) > 100) { verdict = 0; note(L"start check: the engine draws pages"); }
  else note(L"start check (%ls): it drew nothing", level ? level : L"?");
  remove_tree(work);
out:
  free(work); free(profile); free(answer); free(log); free(exe); free(level);
  return verdict;
}

/* Puts our layer on the engine in this folder, as much of it as works on this computer, and takes it into use. */
static int dress_and_swap(const wchar_t *from, const wchar_t *origin) {
  wchar_t *v = engine_fact(from, "Version"), *fresh = wfmt(L"%ls\\.new", at.engines), *name, *to, *mark, *w, *was;
  char *text;
  SYSTEMTIME t;
  int chosen = -1, checked = 0, answer, tries = 0, ok = 0;
  now.percent = 90;
  status(L"working", L"checking");
  for (int level = 0; level < 4 && chosen < 0 && !stopping(); level++) {
    if (!build(from, fresh, level, origin)) { note(L"the layer (%ls) couldn't be put on engine %ls", LEVELS[level], v); continue; }
    answer = try_engine(fresh);
    if (answer == 1 && !level) answer = try_engine(fresh);      /* once more: a hiccup shouldn't cost anybody our window */
    if (answer == 0) { chosen = level; checked = 1; }
    else if (answer == 2) chosen = level;
    else note(L"engine %ls didn't pass its start check with the layer (%ls)", v, LEVELS[level]);
  }
  /* The engine itself works. Was the computer only too busy at first? Then all of the layer gets in after all. */
  if (checked && chosen > 0 && !stopping() && build(from, fresh, 0, origin) && !try_engine(fresh)) chosen = 0;
  else if (checked && chosen > 0 && !build(from, fresh, chosen, origin)) chosen = -1;
  if (chosen < 0 && !checked && !stopping()) {
    /* Not even the untouched engine answered. Is it this engine, or can't this computer do the check at all? */
    answer = 1;
    if ((was = engine_in_use())) {
      remove_tree(fresh);
      if (link_tree(was, fresh)) answer = try_engine(fresh);
      free(was);
    }
    if (answer == 0) {
      wchar_t *plain = wfmt(L"Engine %ls doesn't start on this computer, so the one you have stays for now.", v);
      fail(plain, L"engine %ls doesn't start here, the one in use does: keeping it", v);
      free(plain);
      goto out;
    }
    note(L"the start check says no to every engine on this computer, so it is left out");
    for (int level = 0; level < 4 && chosen < 0; level++) if (build(from, fresh, level, origin)) chosen = level;
  }
  shell_forget_engine(fresh);                          /* what the engine wrote down about this folder's name, which changes now */
  if (chosen < 0) { fail(L"The new engine couldn't be put together. It is tried again by itself.", L"the new engine couldn't be put together"); goto out; }
  mark = wfmt(L"%ls\\dadsfam-layer", fresh);
  if (chosen) {
    tries = 1;
    if ((was = engine_in_use())) {
      wchar_t *before = fact_is(engine_fact(was, "Version"), v) && fact_is(layer_fact(was, "version"), ours) ? layer_fact(was, "tries") : NULL;
      if (before) tries += _wtoi(before);
      free(before);
      free(was);
    }
  }
  w = wfmt(L"version=%ls\nlevel=%ls\nfrom=%ls\nchecked=%ls\ntries=%d\n", ours, LEVELS[chosen], origin, checked ? L"yes" : L"no", tries);
  text = to_utf8(w);
  write_file(mark, text, strlen(text));
  free(mark); free(w); free(text);
  now.percent = 98;
  status(L"working", L"finishing");
  GetSystemTime(&t);
  name = wfmt(L"%ls-%04d%02d%02d-%02d%02d%02d", v, t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
  to = wfmt(L"%ls\\%ls", at.engines, name);
  text = to_utf8(name);
  if (!move_dir(fresh, to)) fail(L"The new engine couldn't be put in place. Another program may be looking at it; it is tried again by itself.", L"can't move the new engine into place");
  else {
    shell_app_id(to);
    if (write_file(at.current, text, strlen(text))) {
      note(L"engine %ls is in use now (layer %ls, %ls, start check: %ls)", v, ours, LEVELS[chosen], checked ? L"yes" : L"no");
      ok = 1;
    } else { fail(L"The new engine couldn't be put in place. It is tried again by itself.", L"can't write %ls", at.current); remove_tree(to); }
  }
  free(name); free(to); free(text);
out:
  remove_tree(fresh);
  free(v); free(fresh);
  return ok;
}

/* Engines that no longer are in use go away. One that somebody still has open stays until they close it. */
static void tidy_one(const wchar_t *path, const wchar_t *name, void *ctx) {
  const wchar_t *keep = ctx;
  wchar_t *gone;
  if (!_wcsicmp(path, keep)) return;
  if (name[0] != L'.') {
    if (folder_in_use(path)) return;
    gone = wfmt(L"%ls\\.gone-%lu-%lu", at.engines, GetTickCount(), GetCurrentProcessId());
    if (!MoveFileExW(path, gone, 0)) { free(gone); return; }    /* a file in it is open: next time */
    shell_forget_engine(path);
    remove_tree(gone);
    free(gone);
  } else remove_tree(path);                                      /* left over from an update that was cut off */
}
static void tidy_old(const wchar_t *path, const wchar_t *name, void *ctx) {
  if (!_wcsnicmp(name, L"engine", 6) && _wcsicmp(name, L"engines")) tidy_one(path, name, ctx);
}
static void tidy(void) {
  wchar_t *keep = engine_in_use();
  WIN32_FIND_DATAW d;
  wchar_t *all = wfmt(L"%ls\\old-launcher*.exe", at.app);
  HANDLE h = FindFirstFileW(all, &d);
  free(all);
  if (h != INVALID_HANDLE_VALUE) {                               /* the installer put a launcher aside that was running */
    do { wchar_t *p = wfmt(L"%ls\\%ls", at.app, d.cFileName); DeleteFileW(p); free(p); } while (FindNextFileW(h, &d));
    FindClose(h);
  }
  if (!keep) return;
  each_folder(at.engines, tidy_one, keep);
  if (_wcsnicmp(keep, at.old, wcslen(at.old)) || keep[wcslen(at.old)] == L's') each_folder(at.app, tidy_old, keep);
  free(keep);
}

/* ---------------------------------------------------- getting an engine ---------------------------------------------------- */

static wchar_t *address(const wchar_t *name, const wchar_t *normally) {       /* only tests change these */
  wchar_t other[1024];
  DWORD n = GetEnvironmentVariableW(name, other, 1024);
  return wfmt(L"%ls", n && n < 1024 ? other : normally);
}

static int good_version(const char *v) {
  int part = 0, digits = 0;
  for (; *v; v++) {
    if (*v >= '0' && *v <= '9') { if (++digits > (part ? 3 : 4)) return 0; }
    else if (*v == '.' && digits >= (part ? 1 : 2) && part < 2) { part++; digits = 0; }
    else return 0;
  }
  return part >= 1 && digits;
}
static int compare_versions(const wchar_t *a, const wchar_t *b) {
  for (int i = 0; i < 4; i++) {
    unsigned long x = wcstoul(a, NULL, 10), y = wcstoul(b, NULL, 10);
    if (x != y) return x < y ? -1 : 1;
    a = wcschr(a, L'.'); a = a ? a + 1 : L"";
    b = wcschr(b, L'.'); b = b ? b + 1 : L"";
  }
  return 0;
}

static wchar_t *in_store(const wchar_t *name) { return wfmt(L"%ls\\%ls", at.store, name); }

/* Mozilla's key as it was when this version was made, inside the program itself: it also says which of its signing keys
 * Mozilla has withdrawn. A key file that comes with a download can add Mozilla's newer keys, but can't bring one back. */
static char *our_copy(size_t *n) {
  HRSRC r = FindResourceW(NULL, MAKEINTRESOURCEW(3), MAKEINTRESOURCEW(10));     /* 3 RCDATA in app.rc */
  HGLOBAL g = r ? LoadResource(NULL, r) : NULL;
  const char *p = g ? LockResource(g) : NULL;
  DWORD size = r ? SizeofResource(NULL, r) : 0;
  char *copy;
  if (!p || !size) return NULL;
  copy = xmalloc(size + 1);
  memcpy(copy, p, size);
  copy[size] = 0;
  *n = size;
  return copy;
}

static int clock_wrong;          /* the last signature that wasn't right may only have looked wrong because of the clock */

/* 1. Mozilla's signature over the checksum list, made with the pinned release key. */
static int check_signature(const wchar_t *more) {
  static const wchar_t *const names[] = { L"KEY", L"SHA512SUMS.asc", L"SHA512SUMS" };
  char *text[3], *ours, *keys = NULL;
  size_t n[3] = { 0 }, ours_n = 0;
  const char *why = "a file is missing";
  int ok = 1;
  for (int i = 0; i < 3; i++) {
    wchar_t *name = wfmt(L"%ls%ls", names[i], more), *p = in_store(name);
    if (!(text[i] = read_file(p, &n[i]))) ok = 0;
    free(p);
    free(name);
  }
  if (!(ours = our_copy(&ours_n))) { why = "this program's own copy of Mozilla's key is missing"; ok = 0; }
  if (ok) {
    keys = xmalloc(ours_n + 1 + n[0] + 1);           /* our copy first, then the one that came with the download */
    memcpy(keys, ours, ours_n);
    keys[ours_n] = '\n';
    memcpy(keys + ours_n + 1, text[0], n[0]);
    keys[ours_n + 1 + n[0]] = 0;
    ok = pgp_check(keys, ours_n + 1 + n[0], text[1], n[1], text[2], n[2], PIN, (uint64_t)time(NULL), &why);
  }
  clock_wrong = !ok && strstr(why, "at this date");
  if (!ok) note(L"the signature isn't right: %hs", why);
  for (int i = 0; i < 3; i++) free(text[i]);
  free(ours);
  free(keys);
  return ok;
}
/* 2. The file is the one in that list. */
static int check_sum(const wchar_t *v, const wchar_t *file) {
  wchar_t *list = in_store(L"SHA512SUMS"), *want = wfmt(L"  " PLACE L"Firefox Setup %ls.exe", v);
  char *text = read_file(list, NULL), *needle = to_utf8(want), *p = text, got[129];
  int ok = 0, listed = 0;
  while (p && (p = strstr(p, needle))) {
    char *end = p + strlen(needle);
    if ((*end == '\n' || *end == '\r' || !*end) && p - text >= 128 && (p - text == 128 || p[-129] == '\n')) {
      listed = 1;
      ok = sha512_file(file, got) && !memcmp(got, p - 128, 128);
      break;
    }
    p = end;
  }
  if (!listed) note(L"the engine isn't in Mozilla's signed list");
  free(list); free(want); free(text); free(needle);
  return ok;
}
/* 3. Windows' own check of Mozilla's signature on the installer itself. */
static int check_publisher(const wchar_t *file) {
  WINTRUST_FILE_INFO info = { .cbStruct = sizeof info, .pcwszFilePath = file };
  WINTRUST_DATA d = { .cbStruct = sizeof d, .dwUIChoice = WTD_UI_NONE, .fdwRevocationChecks = WTD_REVOKE_NONE,
                      .dwUnionChoice = WTD_CHOICE_FILE, .pFile = &info, .dwStateAction = WTD_STATEACTION_VERIFY };
  GUID how = WINTRUST_ACTION_GENERIC_VERIFY_V2;
  LONG r = WinVerifyTrust((HWND)INVALID_HANDLE_VALUE, &how, &d);
  wchar_t name[256] = L"";
  if (!r) {
    CRYPT_PROVIDER_DATA *pd = WTHelperProvDataFromStateData(d.hWVTStateData);
    CRYPT_PROVIDER_SGNR *who = pd ? WTHelperGetProvSignerFromChain(pd, 0, FALSE, 0) : NULL;
    CRYPT_PROVIDER_CERT *cert = who ? WTHelperGetProvCertFromChain(who, 0) : NULL;
    if (cert) CertGetNameStringW(cert->pCert, CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, NULL, name, 256);
  }
  d.dwStateAction = WTD_STATEACTION_CLOSE;
  WinVerifyTrust((HWND)INVALID_HANDLE_VALUE, &how, &d);
  if (!r && !wcscmp(name, L"Mozilla Corporation")) return 1;
  note(L"Windows doesn't find Mozilla's signature on the installer (0x%08lx, \"%ls\")", r, name);
  return 0;
}

/* 4. Let Mozilla's own installer unpack its files. It only unpacks: nothing is installed and nobody is asked anything. */
static int unpack(const wchar_t *v, const wchar_t *file, wchar_t **core) {
  /* everything after the = is the folder, also when there are spaces in it; quotation marks would count as part of it */
  wchar_t *raw = wfmt(L"%ls\\.unpacked", at.engines), *args = wfmt(L"/ExtractDir=%ls", raw);
  /* nobody can change the file between the checks and its start */
  HANDLE hold = CreateFileW(file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
  int ok = 0, code = 0;
  *core = wfmt(L"%ls\\core", raw);
  remove_tree(raw);
  make_dir(raw);
  if (hold == INVALID_HANDLE_VALUE) note(L"can't open %ls (%lu)", file, GetLastError());
  else if (!check_sum(v, file) || !check_publisher(file)) note(L"the installer isn't Mozilla's any more");
  else {
    code = run(file, args, 600000, NULL);
    ok = whole_engine(*core) && fact_is(engine_fact(*core, "Version"), v);
    if (!ok) note(L"the unpacked engine isn't complete (%d)", code);
  }
  if (hold != INVALID_HANDLE_VALUE) CloseHandle(hold);
  free(args);
  free(raw);
  return ok;
}
static void drop_unpacked(wchar_t *core) {
  wchar_t *raw = wfmt(L"%ls\\.unpacked", at.engines);
  remove_tree(raw);
  free(raw);
  free(core);
}

struct load { const wchar_t *plain; int no_room; ULONGLONG said; };
static int loading(void *ctx, uint64_t got, uint64_t total) {
  struct load *l = ctx;
  if (total && !now.total) {
    /* room for the archive, the unpacked engine and some air */
    uint64_t need = (total >> 20) * 5 + 200, free_mb = room_mb(at.app);
    if (free_mb < need) {
      wchar_t *plain = wfmt(L"There isn't enough free space for the new engine: it needs about %I64u MB on the disk that holds %ls.", need, at.app);
      fail(plain, L"not enough disk space: %I64u MB free, %I64u MB needed", free_mb, need);
      free(plain);
      l->no_room = 1;
      return 0;
    }
  }
  if (total) now.total = total;
  now.got = got;
  if (now.total) now.percent = (int)(got * 85 / now.total);
  if (GetTickCount64() - l->said > 900) { l->said = GetTickCount64(); status(L"working", L"downloading"); }
  else if (update_progress) update_progress(&now);
  return !stopping();
}

static wchar_t *kept_name(const wchar_t *v) {
  wchar_t *name = wfmt(L"engine-%ls.exe", v), *p = in_store(name);
  free(name);
  return p;
}

static void old_downloads(const wchar_t *keep) {
  WIN32_FIND_DATAW d;
  wchar_t *all = in_store(L"*"), *part = wfmt(L"%ls.part", keep);
  HANDLE h = FindFirstFileW(all, &d);
  free(all);
  if (h != INVALID_HANDLE_VALUE) {
    do {
      wchar_t *p = in_store(d.cFileName);
      size_t n = wcslen(d.cFileName);
      if (!(d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && n > 4 && (!_wcsicmp(d.cFileName + n - 4, L".exe") || !_wcsicmp(d.cFileName + n - 5, L".part")) &&
          _wcsicmp(p, keep) && _wcsicmp(p, part)) DeleteFileW(p);
      free(p);
    } while (FindNextFileW(h, &d));
    FindClose(h);
  }
  free(part);
}

static int get_engine(const wchar_t *v) {
  static const wchar_t *const small_files[] = { L"SHA512SUMS", L"SHA512SUMS.asc", L"KEY" };
  static const wchar_t later[] = L"The new engine couldn't be downloaded. It is tried again by itself.";
  wchar_t *base = address(L"DFB_RELEASES", RELEASES), *file = kept_name(v), *core = NULL, *url;
  int ok = 0;
  make_dir(at.store);
  old_downloads(file);
  note(L"downloading engine %ls from Mozilla", v);
  status(L"working", L"downloading");
  for (int i = 0; i < 3; i++) {
    wchar_t *name = wfmt(L"%ls.new", small_files[i]), *to = in_store(name);
    url = wfmt(L"%ls/%ls/%ls", base, v, small_files[i]);
    ok = net_get(url, to);
    free(url); free(to); free(name);
    if (!ok) { fail(later, L"can't download %ls", small_files[i]); goto out; }
  }
  ok = check_signature(L".new");
  for (int i = 0; i < 3; i++) {
    wchar_t *name = wfmt(L"%ls.new", small_files[i]), *a = in_store(name), *b = in_store(small_files[i]);
    if (!ok || !MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING)) DeleteFileW(a);
    free(name); free(a); free(b);
  }
  if (!ok) {
    fail(clock_wrong ? L"Mozilla's signature on the new engine doesn't fit this computer's date. Check that this computer's date and time are right. Nothing was changed."
                     : L"What came from Mozilla's server isn't signed by Mozilla, so it wasn't used. Nothing was changed.",
         L"Mozilla signature check FAILED, nothing was changed");
    goto out;
  }
  if (!is_file(file) || !check_sum(v, file)) {
    struct load l = { later, 0, 0 };
    DeleteFileW(file);
    url = wfmt(L"%ls/%ls/" PLACE L"Firefox%%20Setup%%20%ls.exe", base, v, v);
    now.got = now.total = 0;
    ok = net_get_big(url, file, loading, &l);
    free(url);
    if (!ok) { if (!l.no_room) fail(later, L"can't download the engine"); goto out; }
    if (!check_sum(v, file)) {
      DeleteFileW(file);
      ok = fail(L"The download was damaged, so it wasn't used. It is tried again by itself.", L"download checksum FAILED, nothing was changed");
      goto out;
    }
  }
  if (!check_publisher(file)) {
    DeleteFileW(file);
    ok = fail(L"What came from Mozilla's server isn't signed by Mozilla, so it wasn't used. Nothing was changed.", L"the installer isn't signed by Mozilla, nothing was changed");
    goto out;
  }
  note(L"signature and checksum OK");
  now.percent = 86;
  status(L"working", L"unpacking");
  if (!unpack(v, file, &core)) { DeleteFileW(file); ok = fail(L"The new engine couldn't be unpacked. It is tried again by itself.", L"can't unpack the engine"); }
  else ok = dress_and_swap(core, L"mozilla");
  drop_unpacked(core);
  if (room_mb(at.data) < 1500) DeleteFileW(file);     /* kept for the next DadsFam version, but not on a full disk */
out:
  free(base);
  free(file);
  return ok;
}

/* This version's layer on the engine that is here: from Mozilla's own file if it was kept, or else on top of it. */
static int relayer(const wchar_t *dir, const wchar_t *v) {
  wchar_t *file = kept_name(v), *core = NULL;
  int ok = 0, same;
  now.percent = 88;
  status(L"working", L"checking");
  if (is_file(file) && check_signature(L"") && check_sum(v, file) && check_publisher(file)) {
    if (unpack(v, file, &core)) ok = dress_and_swap(core, L"mozilla");
    drop_unpacked(core);
  }
  free(file);
  if (ok || stopping()) return ok;
  /* (changing it twice with the same layer does nothing new, so that still counts as straight from Mozilla) */
  same = fact_is(layer_fact(dir, "from"), L"mozilla") && fact_is(layer_fact(dir, "version"), ours);
  return dress_and_swap(dir, same ? L"mozilla" : L"older");
}

/* Less than our whole layer is in use. Perhaps it was only a bad moment, so there are two more chances, each on another day. */
static int another_chance(const wchar_t *dir) {
  wchar_t *level = layer_fact(dir, "level"), *tries = layer_fact(dir, "tries"), *mark = wfmt(L"%ls\\dadsfam-layer", dir);
  uint64_t then = file_time(mark), today;
  FILETIME t;
  int yes;
  GetSystemTimeAsFileTime(&t);
  today = (uint64_t)t.dwHighDateTime << 32 | t.dwLowDateTime;
  yes = level && wcscmp(level, L"full") && (!tries || _wtoi(tries) < 3) && then && today > then && (today - then) / 10000000 > 20 * 3600;
  free(level); free(tries); free(mark);
  return yes;
}

static int work(int mode) {
  wchar_t *dir = engine_in_use(), *have = dir ? engine_fact(dir, "Version") : NULL, *want = NULL, *url, *to;
  char *text, *p;
  int ok = 0;
  if (mode == UPDATE_RELAYER) {
    ok = !dir || relayer(dir, have);
    goto out;
  }
  status(L"working", L"looking");
  make_dir(at.store);
  url = address(L"DFB_VERSIONS", VERSIONS);
  to = in_store(L"versions.json");
  ok = net_get(url, to);
  text = ok ? read_file(to, NULL) : NULL;
  DeleteFileW(to);
  free(url);
  free(to);
  if (!text) {
    if (net_answered()) fail(L"Mozilla's server answered with an error. It is tried again by itself.", L"no usable answer from Mozilla's version list");
    else fail(L"Mozilla can't be reached. Is the internet on? It is tried again by itself.", L"can't reach Mozilla (no internet?)");
    ok = 0;
    goto out;
  }
  if ((p = strstr(text, "\"LATEST_FIREFOX_VERSION\"")) && (p = strchr(p + 24, ':')) && (p = strchr(p, '"'))) {
    p[1 + strcspn(p + 1, "\"")] = 0;
    if (good_version(p + 1)) want = to_wide(p + 1);
  }
  free(text);
  if (!want) { ok = fail(L"Mozilla's answer couldn't be read. It is tried again by itself.", L"unexpected version answer from Mozilla"); goto out; }
  if (have && mode != UPDATE_FORCE) {
    int c = compare_versions(have, want);
    if (c > 0) { note(L"engine %ls is newer than Mozilla's listed %ls, keeping it", have, want); ok = 1; goto out; }
    /* The same engine. Only one that an older layer has changed is worth fetching again, once. */
    if (!c && fact_is(layer_fact(dir, "from"), L"mozilla")) {
      ok = (fact_is(layer_fact(dir, "version"), ours) && !another_chance(dir)) || relayer(dir, have);
      if (ok) note(L"engine %ls is the newest", have);
      goto out;
    }
  }
  ok = get_engine(want);
  if (ok) note(L"engine updated %ls -> %ls", have ? have : L"none", want);
out:
  free(dir); free(have); free(want);
  return ok;
}

int update_run(int mode) {
  HANDLE lock = CreateMutexW(NULL, FALSE, UPDATE_LOCK);
  wchar_t *p;
  char *text;
  DWORD got = WAIT_TIMEOUT;
  int ok;
  memset(&now, 0, sizeof now);
  now.step = L"looking";
  stop_event = CreateEventW(NULL, TRUE, FALSE, UPDATE_STOP);
  /* Another launcher may be at it already. Follow what it does instead of doing it twice. */
  for (int i = 0; lock && i < 1800 && !stopping(); i++) {
    if ((got = WaitForSingleObject(lock, i ? 500 : 0)) != WAIT_TIMEOUT) break;
    if (mode == UPDATE_LOOK && !update_progress) break;
    if (update_progress) {
      wchar_t *percent = fact(at.app, L"status", "percent");
      if (percent) now.percent = _wtoi(percent);
      now.step = now.percent < 1 ? L"looking" : now.percent < 86 ? L"downloading" : L"checking";
      free(percent);
      update_progress(&now);
    }
  }
  if (got != WAIT_OBJECT_0 && got != WAIT_ABANDONED) { if (lock) CloseHandle(lock); return 0; }
  p = wfmt(L"%ls\\VERSION", at.layer);
  text = read_file(p, NULL);
  ours = text ? to_wide(text) : wfmt(L"unknown");
  ours[wcscspn(ours, L"\r\n ")] = 0;
  free(text);
  free(p);
  make_dir(at.data);
  make_dir(at.engines);
  ok = work(mode);
  if (ok) { tidy(); status(L"ok", L""); }
  else { if (!now.message[0]) fail(L"Something went wrong. It is tried again later.", L"no reason given"); status(L"problem", L""); }
  ReleaseMutex(lock);
  CloseHandle(lock);
  return ok;
}

int update_due(void) {
  wchar_t *dir = engine_in_use(), *state = fact(at.app, L"status", "state"), *when = fact(at.app, L"status", "when"), *mine = NULL, *p;
  long long age = when ? (long long)time(NULL) - _wcstoi64(when, NULL, 10) : 1 << 30;
  char *text;
  int due;
  p = wfmt(L"%ls\\VERSION", at.layer);
  if ((text = read_file(p, NULL))) { mine = to_wide(text); mine[wcscspn(mine, L"\r\n ")] = 0; }
  due = !dir || age < 0 || age > 4 * 3600 || !state || (wcscmp(state, L"ok") && age > 600) ||
        !fact_is(layer_fact(dir, "from"), L"mozilla") || (mine && !fact_is(layer_fact(dir, "version"), mine));
  free(p); free(text); free(mine); free(dir); free(state); free(when);
  return due;
}
