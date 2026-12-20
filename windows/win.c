/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "win.h"
#include "../src/os.h"
#include <bcrypt.h>
#include <shlobj.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

Places at;

wchar_t *wfmt(const wchar_t *fmt, ...) {
  size_t room = 512;
  wchar_t *s = NULL;
  for (;;) {
    va_list ap;
    int n;
    s = xrealloc(s, room * sizeof *s);
    va_start(ap, fmt);
    n = _vsnwprintf(s, room - 1, fmt, ap);
    va_end(ap);
    if (n >= 0 && (size_t)n < room - 1) { s[n] = 0; return s; }
    if (room > 1u << 20) { s[0] = 0; return s; }
    room *= 2;
  }
}
wchar_t *to_wide(const char *s) {
  int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
  wchar_t *w = xmalloc((n + 1) * sizeof *w);
  w[0] = 0;
  MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
  return w;
}
char *to_utf8(const wchar_t *w) {
  int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, NULL, 0, NULL, NULL);
  char *s = xmalloc(n + 1);
  s[0] = 0;
  WideCharToMultiByte(CP_UTF8, 0, w, -1, s, n, NULL, NULL);
  return s;
}

/* ---------------------------------------------------- places ---------------------------------------------------- */

static wchar_t *env(const wchar_t *name) {
  DWORD n = GetEnvironmentVariableW(name, NULL, 0);
  wchar_t *s;
  if (!n) return NULL;
  s = xmalloc((n + 1) * sizeof *s);
  s[0] = 0;
  GetEnvironmentVariableW(name, s, n);
  return s;
}

int find_places(void) {
  wchar_t me[4096], *slash;
  PWSTR local = NULL;
  DWORD n = GetModuleFileNameW(NULL, me, 4096);
  if (!n || n >= 4096) return 0;
  at.exe = wfmt(L"%ls", me);
  if ((slash = wcsrchr(me, L'\\'))) *slash = 0;
  at.app = env(L"DFB_APP");                                 /* only for tests */
  if (!at.app) at.app = wfmt(L"%ls", me);
  at.data = env(L"DFB_DATA");                               /* only for tests */
  if (!at.data) {
    if (FAILED(SHGetKnownFolderPath(&FOLDERID_LocalAppData, 0, NULL, &local))) return 0;
    at.data = wfmt(L"%ls\\" APP_NAME, local);
    CoTaskMemFree(local);
  }
  at.layer = wfmt(L"%ls\\layer", at.app);
  at.engines = wfmt(L"%ls\\engines", at.app);
  at.old = wfmt(L"%ls\\engine", at.app);
  at.current = wfmt(L"%ls\\current", at.app);
  at.status = wfmt(L"%ls\\status", at.app);
  at.profile = wfmt(L"%ls\\Profile", at.data);
  at.store = wfmt(L"%ls\\download", at.data);
  at.log = wfmt(L"%ls\\update.log", at.data);
  return 1;
}

void note(const wchar_t *fmt, ...) {
  wchar_t line[2048];
  char *text, stamp[40];
  SYSTEMTIME t;
  HANDLE f;
  DWORD done;
  va_list ap;
  va_start(ap, fmt);
  _vsnwprintf(line, 2046, fmt, ap);
  va_end(ap);
  line[2046] = 0;
  wcscat(line, L"\n");
  if (file_size(at.log) > 300000) DeleteFileW(at.log);
  f = CreateFileW(at.log, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
  if (f == INVALID_HANDLE_VALUE) return;
  GetLocalTime(&t);
  sprintf(stamp, "%04d-%02d-%02d %02d:%02d:%02d  ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
  text = to_utf8(line);
  WriteFile(f, stamp, (DWORD)strlen(stamp), &done, NULL);
  WriteFile(f, text, (DWORD)strlen(text), &done, NULL);
  free(text);
  CloseHandle(f);
}

/* ---------------------------------------------------- files ---------------------------------------------------- */

int is_file(const wchar_t *p) {
  DWORD a = GetFileAttributesW(p);
  return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}
int is_dir(const wchar_t *p) {
  DWORD a = GetFileAttributesW(p);
  return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}
int make_dir(const wchar_t *p) {
  wchar_t *s, *q;
  if (is_dir(p)) return 1;
  s = wfmt(L"%ls", p);
  for (q = s + (wcslen(s) > 3 ? 3 : 0); (q = wcschr(q, L'\\')); *q++ = L'\\') {
    *q = 0;
    CreateDirectoryW(s, NULL);
  }
  CreateDirectoryW(s, NULL);
  free(s);
  return is_dir(p);
}

int remove_tree(const wchar_t *p) {
  DWORD a = GetFileAttributesW(p);
  WIN32_FIND_DATAW d;
  HANDLE h;
  wchar_t *all;
  if (a == INVALID_FILE_ATTRIBUTES) return 1;
  if (a & FILE_ATTRIBUTE_READONLY) SetFileAttributesW(p, a & ~FILE_ATTRIBUTE_READONLY);
  if (!(a & FILE_ATTRIBUTE_DIRECTORY)) return DeleteFileW(p) != 0;
  if (a & FILE_ATTRIBUTE_REPARSE_POINT) return RemoveDirectoryW(p) != 0;      /* a link: only the link goes */
  all = wfmt(L"%ls\\*", p);
  h = FindFirstFileW(all, &d);
  free(all);
  if (h != INVALID_HANDLE_VALUE) {
    do {
      wchar_t *one;
      if (!wcscmp(d.cFileName, L".") || !wcscmp(d.cFileName, L"..")) continue;
      one = wfmt(L"%ls\\%ls", p, d.cFileName);
      remove_tree(one);
      free(one);
    } while (FindNextFileW(h, &d));
    FindClose(h);
  }
  for (int i = 0; i < 10; i++) {                           /* deleted files may linger for a moment */
    if (RemoveDirectoryW(p) || GetFileAttributesW(p) == INVALID_FILE_ATTRIBUTES) return 1;
    if (GetLastError() != ERROR_DIR_NOT_EMPTY) break;
    Sleep(50);
  }
  return 0;
}

static int tree(const wchar_t *from, const wchar_t *to, int share) {
  WIN32_FIND_DATAW d;
  wchar_t *all = wfmt(L"%ls\\*", from);
  HANDLE h = FindFirstFileW(all, &d);
  int ok = 1;
  free(all);
  if (h == INVALID_HANDLE_VALUE || !make_dir(to)) { if (h != INVALID_HANDLE_VALUE) FindClose(h); return 0; }
  do {
    wchar_t *a, *b;
    if (!wcscmp(d.cFileName, L".") || !wcscmp(d.cFileName, L"..")) continue;
    if (d.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
    a = wfmt(L"%ls\\%ls", from, d.cFileName);
    b = wfmt(L"%ls\\%ls", to, d.cFileName);
    if (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ok = tree(a, b, share);
    else ok = (share && CreateHardLinkW(b, a, NULL)) || CopyFileW(a, b, FALSE);
    if (!ok) note(L"can't put %ls in place (%lu)", b, GetLastError());
    free(a);
    free(b);
  } while (ok && FindNextFileW(h, &d));
  FindClose(h);
  return ok;
}
int link_tree(const wchar_t *from, const wchar_t *to) { return tree(from, to, 1); }
int copy_tree(const wchar_t *from, const wchar_t *to) { return tree(from, to, 0); }

int move_dir(const wchar_t *from, const wchar_t *to) {
  for (int i = 0; i < 60; i++) {
    if (MoveFileExW(from, to, MOVEFILE_WRITE_THROUGH)) return 1;
    if (GetLastError() != ERROR_ACCESS_DENIED && GetLastError() != ERROR_SHARING_VIOLATION) break;
    Sleep(500);
  }
  note(L"can't move %ls to %ls (%lu)", from, to, GetLastError());
  return 0;
}

int copy_into(const wchar_t *from, const wchar_t *to) {
  wchar_t *dir = wfmt(L"%ls", to), *slash = wcsrchr(dir, L'\\'), *aside;
  int ok;
  if (slash) { *slash = 0; make_dir(dir); }
  free(dir);
  /* a file of this name may be shared with another engine folder: put a new one in its place, never write into it */
  aside = wfmt(L"%ls.df-new", to);
  ok = CopyFileW(from, aside, FALSE) && MoveFileExW(aside, to, MOVEFILE_REPLACE_EXISTING);
  if (!ok) { note(L"can't copy %ls (%lu)", from, GetLastError()); DeleteFileW(aside); }
  free(aside);
  return ok;
}

int write_file(const wchar_t *p, const void *data, size_t n) {
  wchar_t *aside = wfmt(L"%ls.df-new", p);
  HANDLE f = CreateFileW(aside, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
  DWORD done = 0;
  int ok = f != INVALID_HANDLE_VALUE && WriteFile(f, data, (DWORD)n, &done, NULL) && done == n && FlushFileBuffers(f);
  if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
  for (int i = 0; ok && i < 20; i++) {                     /* somebody may be reading the old one right now */
    if (MoveFileExW(aside, p, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) { free(aside); return 1; }
    Sleep(100);
  }
  DeleteFileW(aside);
  free(aside);
  return 0;
}

char *read_file(const wchar_t *p, size_t *n) {
  HANDLE f = CreateFileW(p, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);
  LARGE_INTEGER size;
  char *s = NULL;
  DWORD got = 0;
  if (f == INVALID_HANDLE_VALUE) return NULL;
  if (GetFileSizeEx(f, &size) && size.QuadPart < 64 << 20) {
    s = xmalloc((size_t)size.QuadPart + 1);
    if (size.QuadPart && (!ReadFile(f, s, (DWORD)size.QuadPart, &got, NULL) || got != size.QuadPart)) { free(s); s = NULL; }
    else { s[got] = 0; if (n) *n = got; }
  }
  CloseHandle(f);
  return s;
}

static int facts(const wchar_t *p, WIN32_FILE_ATTRIBUTE_DATA *d) { return GetFileAttributesExW(p, GetFileExInfoStandard, d) != 0; }
uint64_t file_size(const wchar_t *p) {
  WIN32_FILE_ATTRIBUTE_DATA d;
  return facts(p, &d) ? (uint64_t)d.nFileSizeHigh << 32 | d.nFileSizeLow : 0;
}
uint64_t file_time(const wchar_t *p) {
  WIN32_FILE_ATTRIBUTE_DATA d;
  return facts(p, &d) ? (uint64_t)d.ftLastWriteTime.dwHighDateTime << 32 | d.ftLastWriteTime.dwLowDateTime : 0;
}
uint64_t room_mb(const wchar_t *folder) {
  ULARGE_INTEGER mine;
  return GetDiskFreeSpaceExW(folder, &mine, NULL, NULL) ? mine.QuadPart >> 20 : 1 << 20;
}

void each_folder(const wchar_t *in, void (*fn)(const wchar_t *, const wchar_t *, void *), void *ctx) {
  WIN32_FIND_DATAW d;
  wchar_t *all = wfmt(L"%ls\\*", in);
  HANDLE h = FindFirstFileW(all, &d);
  free(all);
  if (h == INVALID_HANDLE_VALUE) return;
  do {
    wchar_t *one;
    if (!(d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !wcscmp(d.cFileName, L".") || !wcscmp(d.cFileName, L"..")) continue;
    one = wfmt(L"%ls\\%ls", in, d.cFileName);
    fn(one, d.cFileName, ctx);
    free(one);
  } while (FindNextFileW(h, &d));
  FindClose(h);
}

int sha512_file(const wchar_t *path, char hex[129]) {
  HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, NULL);
  BCRYPT_ALG_HANDLE a = NULL;
  BCRYPT_HASH_HANDLE h = NULL;
  uint8_t sum[64], *buf = xmalloc(1 << 20);
  DWORD n = 0;
  int ok = f != INVALID_HANDLE_VALUE && BCryptOpenAlgorithmProvider(&a, BCRYPT_SHA512_ALGORITHM, NULL, 0) >= 0 &&
           BCryptCreateHash(a, &h, NULL, 0, NULL, 0, 0) >= 0;
  while (ok && (ok = ReadFile(f, buf, 1 << 20, &n, NULL) != 0) && n) ok = BCryptHashData(h, buf, n, 0) >= 0;
  ok = ok && BCryptFinishHash(h, sum, 64, 0) >= 0;
  hex[0] = 0;
  for (int i = 0; ok && i < 64; i++) sprintf(hex + i * 2, "%02x", sum[i]);
  if (h) BCryptDestroyHash(h);
  if (a) BCryptCloseAlgorithmProvider(a, 0);
  if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
  free(buf);
  return ok;
}
