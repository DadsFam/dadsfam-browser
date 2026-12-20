/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* DadsFam Browser.exe
 *
 *   "DadsFam Browser.exe" [address...]          open the browser, or a tab in the one that is open
 *   "DadsFam Browser.exe" -osint -url ADDRESS   the same, asked by another program: nothing but one address is taken
 *   "DadsFam Browser.exe" --when-closed PID     wait until that browser has closed, then open it again (after an update)
 *   "DadsFam Browser.exe" --make-default        open Windows Settings where the main browser is chosen
 *   "DadsFam Browser.exe" --look                see quietly whether there is a newer engine (the browser asks this)
 *   "DadsFam Browser.exe" --version
 * and for the installer:
 *   --setup [--quiet] [--desktop], --stop, --close, --forget */
#include "win.h"
#include "shell.h"
#include "update.h"
#include "window.h"
#include "../src/os.h"
#include <objbase.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* One argument the way Windows programs read it back. */
static void add_arg(wchar_t **line, const wchar_t *arg) {
  size_t n = wcslen(arg), slashes = 0;
  wchar_t *out = xmalloc((2 * n + 4) * sizeof *out), *o = out, *longer;
  *o++ = L'"';
  for (const wchar_t *p = arg; *p; p++) {
    if (*p == L'\\') { slashes++; *o++ = *p; continue; }
    if (*p == L'"') { while (slashes--) *o++ = L'\\'; *o++ = L'\\'; }
    slashes = 0;
    *o++ = *p;
  }
  while (slashes--) *o++ = L'\\';
  *o++ = L'"';
  *o = 0;
  longer = wfmt(L"%ls %ls", *line, out);
  free(*line);
  free(out);
  *line = longer;
}

/* What another program hands us has to be one web address or one existing file, never an option for the engine. */
static int safe_address(const wchar_t *s) {
  static const wchar_t *const kinds[] = { L"http://", L"https://", L"file://", L"about:blank" };
  if (!*s || *s == L'-' || *s == L'/' || wcschr(s, L'"')) return 0;
  for (const wchar_t *p = s; *p; p++) if (*p < 32) return 0;
  for (size_t i = 0; i < sizeof kinds / sizeof *kinds; i++) if (!_wcsnicmp(s, kinds[i], wcslen(kinds[i]))) return 1;
  return is_file(s);
}

/* Version 1 copied two style sheets into the profile. The layer brings its own now. Files that people put there stay. */
static void old_styles(void) {
  static const char *const starts[] = { "/* DadsFam Browser look:", "/* DadsFam Browser: matching colours" };
  static const wchar_t *const names[] = { L"userChrome.css", L"userContent.css" };
  wchar_t *dir = wfmt(L"%ls\\chrome", at.profile);
  for (int i = 0; i < 2; i++) {
    wchar_t *p = wfmt(L"%ls\\%ls", dir, names[i]);
    char *text = read_file(p, NULL);
    if (text && !strncmp(text, starts[i], strlen(starts[i]))) DeleteFileW(p);
    free(text);
    free(p);
  }
  RemoveDirectoryW(dir);                               /* only goes when it is empty */
  free(dir);
}

static int start_engine(const wchar_t *engine, int argc, wchar_t **argv) {
  STARTUPINFOW si, mine;
  PROCESS_INFORMATION pi;
  wchar_t *exe = wfmt(L"%ls\\firefox.exe", engine), *line = wfmt(L"\"%ls\" -profile", exe);
  int ok;
  make_dir(at.profile);
  old_styles();
  add_arg(&line, at.profile);
  /* Version 1 told the engine here to clear its store of prepared pages after an update. Every engine has a folder of its own
   * now, and the engine does it by itself when that changes. (With the flag, a link that was clicked while the older browser
   * was still open got lost.) */
  for (int i = 0; i < argc; i++) add_arg(&line, argv[i]);
  shell_app_id(engine);
  /* No crash reports to Mozilla: this isn't their product. Tabs come back by themselves at the next start. */
  SetEnvironmentVariableW(L"MOZ_CRASHREPORTER_DISABLE", L"1");
  GetStartupInfoW(&mine);
  memset(&si, 0, sizeof si);
  si.cb = sizeof si;
  si.dwFlags = mine.dwFlags & STARTF_USESHOWWINDOW;    /* a shortcut may say "start maximised" */
  si.wShowWindow = mine.wShowWindow;
  for (int i = 0; i < 2; i++) {
    DWORD code = 0;
    wchar_t *copy = wfmt(L"%ls", line);                /* Windows may write in it */
    ok = CreateProcessW(exe, copy, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi) != 0;
    free(copy);
    if (!ok) { note(L"can't start %ls (%lu)", exe, GetLastError()); break; }
    AllowSetForegroundWindow(pi.dwProcessId);
    CloseHandle(pi.hThread);
    /* It normally hands over to its main process and ends with 0. If it fell over straight away, try once more. */
    if (WaitForSingleObject(pi.hProcess, 10000) == WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    ok = !code;
    if (ok) break;
    note(L"the engine ended at once (0x%08lx)", code);
  }
  free(exe);
  free(line);
  return ok;
}

static int job_get(void) { return update_run(UPDATE_LOOK); }
static int job_relayer(void) { return update_run(UPDATE_RELAYER); }

/* The browser, or the window that gets it ready first. */
static int open_browser(int argc, wchar_t **argv) {
  wchar_t *engine = engine_in_use();
  int ok;
  if (!engine) {
    if (!window_run(L"Getting DadsFam Browser ready", job_get)) return 1;
    if (!(engine = engine_in_use())) return 1;
  }
  ok = start_engine(engine, argc, argv);
  free(engine);
  if (!ok) {
    window_say(L"DadsFam Browser didn\x2019t start", L"Something on this computer stopped it. Restart the computer and try again. If that doesn\x2019t help, install DadsFam Browser once more: your bookmarks and passwords stay.");
    return 1;
  }
  /* The browser is open now. While it is, see whether there is a newer engine; an open browser isn't disturbed by that. */
  if (update_due()) {
    Sleep(8000);                                        /* first let it start in peace */
    SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);
    update_run(UPDATE_LOOK);
  }
  return 0;
}

static void print(const wchar_t *w) {                   /* when somebody asks from a command window */
  HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
  char *s = to_utf8(w);
  DWORD done;
  if ((!out || out == INVALID_HANDLE_VALUE) && AttachConsole(ATTACH_PARENT_PROCESS)) out = GetStdHandle(STD_OUTPUT_HANDLE);
  if (out && out != INVALID_HANDLE_VALUE) WriteFile(out, s, (DWORD)strlen(s), &done, NULL);
  free(s);
}

static int stop_updater(void) {
  HANDLE stop = CreateEventW(NULL, TRUE, FALSE, UPDATE_STOP), lock = CreateMutexW(NULL, FALSE, UPDATE_LOCK);
  DWORD got;
  SetEvent(stop);
  got = WaitForSingleObject(lock, 30000);
  if (got == WAIT_OBJECT_0 || got == WAIT_ABANDONED) ReleaseMutex(lock);
  ResetEvent(stop);
  CloseHandle(lock);
  CloseHandle(stop);
  return got == WAIT_TIMEOUT;
}

int WINAPI wWinMain(HINSTANCE us, HINSTANCE before, LPWSTR line, int show) {
  int argc = 0, quiet = 0, desktop = 0, code = 0;
  wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
  (void)us; (void)before; (void)line; (void)show;
  SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
  if (!argv || !find_places()) return 1;
  CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
  SetCurrentProcessExplicitAppUserModelID(APP_ID);
  make_dir(at.data);
  argv++;
  argc--;
  if (!argc) return open_browser(0, NULL);

  if (!wcscmp(argv[0], L"--version")) {
    wchar_t *engine = engine_in_use(), *v = engine ? engine_fact(engine, "Version") : NULL, *w = wfmt(APP_NAME L" %hs, engine %ls\r\n", DFB_VERSION, v ? v : L"not here yet");
    print(w);
    return 0;
  }
  if (!wcscmp(argv[0], L"--make-default")) { shell_make_default(); return 0; }
  if (!wcscmp(argv[0], L"--look")) {
    if (!update_due()) return 0;
    SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);
    return !update_run(UPDATE_LOOK);
  }
  if (!wcscmp(argv[0], L"--when-closed")) {
    HANDLE p = argc > 1 ? OpenProcess(SYNCHRONIZE, FALSE, wcstoul(argv[1], NULL, 10)) : NULL;
    if (p && WaitForSingleObject(p, 90000) == WAIT_TIMEOUT) return 0;     /* they chose to keep it open after all */
    return open_browser(0, NULL);
  }

  if (!wcscmp(argv[0], L"--setup")) {
    wchar_t *engine;
    for (int i = 1; i < argc; i++) { if (!wcscmp(argv[i], L"--quiet")) quiet = 1; if (!wcscmp(argv[i], L"--desktop")) desktop = 1; }
    shell_shortcuts(desktop);
    shell_tasks();
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, NULL, NULL);
    engine = engine_in_use();
    if (quiet) code = !update_run(engine ? UPDATE_RELAYER : UPDATE_LOOK);
    else code = !window_run(engine ? L"Updating DadsFam Browser" : L"Getting DadsFam Browser ready", engine ? job_relayer : job_get);
    free(engine);
    return code;
  }
  if (!wcscmp(argv[0], L"--stop")) return stop_updater();
  if (!wcscmp(argv[0], L"--close")) return !shell_close_browser(20000);
  if (!wcscmp(argv[0], L"--forget")) { shell_forget_engine(at.app); return 0; }

  if (!_wcsicmp(argv[0], L"-osint") || !_wcsicmp(argv[0], L"/osint")) {
    wchar_t *only[2] = { L"-url", argc == 3 ? argv[2] : NULL };
    if (argc != 3 || (_wcsicmp(argv[1], L"-url") && _wcsicmp(argv[1], L"/url")) || !safe_address(argv[2])) {
      note(L"refused an address from another program");
      return open_browser(0, NULL);
    }
    return open_browser(2, only);
  }
  return open_browser(argc, argv);
}
