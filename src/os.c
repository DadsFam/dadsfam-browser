/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#ifndef _WIN32
#define _GNU_SOURCE
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#else
#include <windows.h>
#include <io.h>
#endif
#include "os.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void (*say_to)(const char *line) = NULL;

void say(const char *fmt, ...) {
  char line[2048];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof line, fmt, ap);
  va_end(ap);
  if (say_to) say_to(line);
  else fprintf(stderr, "%s\n", line);
}

void *xmalloc(size_t n) {
  void *p = malloc(n ? n : 1);
  if (!p) { say("out of memory"); exit(3); }
  return p;
}
void *xrealloc(void *q, size_t n) {
  void *p = realloc(q, n ? n : 1);
  if (!p) { say("out of memory"); exit(3); }
  return p;
}
char *xstrdup(const char *s) {
  size_t n = strlen(s) + 1;
  return memcpy(xmalloc(n), s, n);
}
char *path_join(const char *a, const char *b) {
  size_t na = strlen(a), nb = strlen(b);
  char *p = xmalloc(na + nb + 2);
  memcpy(p, a, na);
  if (na && a[na - 1] != '/' && a[na - 1] != '\\') p[na++] = '/';
  memcpy(p + na, b, nb + 1);
  return p;
}

#ifdef _WIN32
static wchar_t *wide(const char *s) {
  int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
  wchar_t *w = xmalloc((n + 5) * sizeof *w), *q = w;
  MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
  for (; *q; q++) if (*q == L'/') *q = L'\\';
  return w;
}
static FILE *open_file(const char *path, const wchar_t *mode) {
  wchar_t *w = wide(path);
  FILE *f = _wfopen(w, mode);
  free(w);
  return f;
}
#define OPEN_READ(p) open_file(p, L"rb")
#define OPEN_WRITE(p) open_file(p, L"wb")
int file_exists(const char *path) {
  wchar_t *w = wide(path);
  DWORD a = GetFileAttributesW(w);
  free(w);
  return a != INVALID_FILE_ATTRIBUTES;
}
int file_replace(const char *from, const char *to) {
  wchar_t *a = wide(from), *b = wide(to);
  int ok = MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
  free(a);
  free(b);
  return ok;
}
int file_remove(const char *path) {
  wchar_t *w = wide(path);
  int ok = DeleteFileW(w) != 0;
  free(w);
  return ok;
}
#else
#define OPEN_READ(p) fopen(p, "rbe")
#define OPEN_WRITE(p) fopen(p, "wbe")
int file_exists(const char *path) { struct stat st; return !stat(path, &st); }
int file_replace(const char *from, const char *to) { return !rename(from, to); }
int file_remove(const char *path) { return !unlink(path); }
#endif

int file_read(const char *path, Buf *out) {
  FILE *f = OPEN_READ(path);
  size_t room = 0, n = 0, got;
  uint8_t *p = NULL;
  out->p = NULL;
  out->n = 0;
  if (!f) return 0;
  if (!fseek(f, 0, SEEK_END)) {
    long size = ftell(f);
    if (size > 0) room = (size_t)size + 1;
    rewind(f);
  }
  if (!room) room = 65536;
  p = xmalloc(room + 1);
  while ((got = fread(p + n, 1, room - n, f)) > 0) {
    n += got;
    if (n == room) p = xrealloc(p, (room *= 2) + 1);
  }
  if (ferror(f)) { fclose(f); free(p); return 0; }
  fclose(f);
  p[n] = 0;
  out->p = p;
  out->n = n;
  return 1;
}

struct OutFile { FILE *f; int bad; };

OutFile *out_open(const char *path) {
  FILE *f = OPEN_WRITE(path);
  OutFile *o;
  if (!f) return NULL;
  o = xmalloc(sizeof *o);
  o->f = f;
  o->bad = 0;
  return o;
}
int out_write(OutFile *o, const void *p, size_t n) {
  if (n && fwrite(p, 1, n, o->f) != n) o->bad = 1;
  return !o->bad;
}
int out_seek(OutFile *o, uint32_t at) {
  if (fseek(o->f, (long)at, SEEK_SET)) o->bad = 1;
  return !o->bad;
}
int out_close(OutFile *o) {
  int bad = o->bad;
  if (fflush(o->f)) bad = 1;
#ifdef _WIN32
  if (!FlushFileBuffers((HANDLE)_get_osfhandle(_fileno(o->f)))) bad = 1;
#else
  if (fsync(fileno(o->f))) bad = 1;
#endif
  if (fclose(o->f)) bad = 1;
  free(o);
  return !bad;
}
