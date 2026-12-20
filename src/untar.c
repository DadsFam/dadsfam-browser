/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#define _GNU_SOURCE
#include "untar.h"
#include "os.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define MOST ((uint64_t)4 << 30)          /* an engine is about 0.3 GB unpacked */

static int fill(int fd, void *to, size_t n) {
  uint8_t *p = to;
  while (n) {
    ssize_t got = read(fd, p, n);
    if (got < 0 && errno == EINTR) continue;
    if (got <= 0) return 0;
    p += got;
    n -= (size_t)got;
  }
  return 1;
}
static int empty(int fd, const void *from, size_t n) {
  const uint8_t *p = from;
  while (n) {
    ssize_t put = write(fd, p, n);
    if (put < 0 && errno == EINTR) continue;
    if (put <= 0) return 0;
    p += put;
    n -= (size_t)put;
  }
  return 1;
}

static int number(const uint8_t *p, size_t n, uint64_t *out) {
  uint64_t v = 0;
  size_t i = 0;
  while (i < n && p[i] == ' ') i++;
  for (; i < n && p[i] && p[i] != ' '; i++) {
    if (p[i] < '0' || p[i] > '7' || v >> 60) return 0;
    v = v * 8 + (p[i] - '0');
  }
  *out = v;
  return 1;
}
static int header_ok(const uint8_t *h) {
  uint64_t want, sum = 0;
  for (int i = 0; i < 512; i++) sum += i >= 148 && i < 156 ? ' ' : h[i];
  return number(h + 148, 8, &want) && want == sum;
}

/* Opens the folder a file goes into, making the ones that are missing. Puts the last part of the name in *last.
 * Never follows a link, so nothing can end up outside. */
static int folder_of(int root, char *name, char **last) {
  int at = dup(root), next;
  for (char *part = name, *rest; at >= 0; part = rest) {
    rest = strchr(part, '/');
    if (rest) {                                           /* part ends here now, and rest is what comes after it */
      *rest++ = 0;
      while (*rest == '/') rest++;
      if (!*rest) rest = NULL;
    }
    if (!*part || !strcmp(part, "..")) { close(at); errno = EINVAL; return -1; }
    if (!rest) { *last = part; return at; }
    if (!strcmp(part, ".")) continue;
    if (mkdirat(at, part, 0755) && errno != EEXIST) { close(at); return -1; }
    next = openat(at, part, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    close(at);
    at = next;
  }
  return -1;
}

int untar(int in, const char *folder) {
  static uint8_t block[65536];
  uint8_t h[512];
  char name[4200], longname[4200] = "", shown[4200];
  uint64_t total = 0, size, mode;
  unsigned files = 0;
  int root = open(folder, O_RDONLY | O_DIRECTORY | O_CLOEXEC), ended = 0;
  if (root < 0) { say("can't open %s: %s", folder, strerror(errno)); return 0; }
  umask(022);
  while (fill(in, h, 512)) {
    char *last;
    int dir, fd = -1, ok = 1;
    uint64_t left;
    if (!h[0]) {                                          /* empty blocks end the archive */
      for (int i = 0; i < 512; i++) if (h[i]) goto damaged;
      ended = 1;
      break;
    }
    if (!header_ok(h) || !number(h + 124, 12, &size) || !number(h + 100, 8, &mode)) goto damaged;
    if ((total += size + 512) > MOST) { say("the archive is far too big"); goto fail; }
    if (h[156] == 'L') {                                  /* GNU: the long name of the next entry */
      if (size >= sizeof longname || !fill(in, longname, (size_t)(size + 511) / 512 * 512 > sizeof longname ? 0 : (size_t)(size + 511) / 512 * 512)) goto damaged;
      longname[size] = 0;
      continue;
    }
    if (*longname) { strcpy(name, longname); *longname = 0; }
    else {
      size_t n = 0;
      if (!memcmp(h + 257, "ustar\0", 6) && h[345]) { n = strnlen((char *)h + 345, 155); memcpy(name, h + 345, n); name[n++] = '/'; }
      memcpy(name + n, h, 100);
      name[n + strnlen((char *)h, 100)] = 0;
    }
    strcpy(shown, name);
    if (h[156] != '0' && h[156] != 0 && h[156] != '5') { say("%s: only files and folders are allowed", shown); goto fail; }
    if (name[0] == '/') { say("%s: outside the folder", shown); goto fail; }
    dir = folder_of(root, name, &last);
    if (dir < 0) { say("%s: %s", shown, strerror(errno)); goto fail; }
    if (h[156] == '5') {
      ok = !strcmp(last, ".") || !mkdirat(dir, last, 0755) || errno == EEXIST;
    } else {
      fd = openat(dir, last, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, mode & 0111 ? 0755 : 0644);
      ok = fd >= 0;
    }
    if (!ok) say("%s: %s", shown, strerror(errno));
    close(dir);
    if (!ok) goto fail;
    for (left = size; left;) {
      size_t n = left < sizeof block ? (size_t)left : sizeof block, padded = (n + 511) / 512 * 512;
      if (!fill(in, block, padded)) { if (fd >= 0) close(fd); goto damaged; }
      if (fd >= 0 && !empty(fd, block, n)) { say("%s: %s", shown, strerror(errno)); close(fd); goto fail; }
      left -= n;
    }
    if (fd >= 0 && close(fd)) { say("%s: %s", shown, strerror(errno)); goto fail; }
    files += fd >= 0;
  }
  if (!ended) goto damaged;
  while (read(in, block, sizeof block) > 0) ;             /* let the program that feeds us finish properly */
  close(root);
  say("%u files unpacked", files);
  return files > 0;
damaged:
  say("the archive is damaged or cut off");
fail:
  close(root);
  return 0;
}
