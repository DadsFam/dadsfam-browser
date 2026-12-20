/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "omni.h"
#include <stdlib.h>
#include <string.h>

#define LOCAL_SIG 0x04034b50u
#define LIST_SIG 0x02014b50u
#define END_SIG 0x06054b50u

static uint32_t g16(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8; }
static uint32_t g32(const uint8_t *p) { return g16(p) | g16(p + 2) << 16; }
static uint8_t *s16(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); return p + 2; }
static uint8_t *s32(uint8_t *p, uint32_t v) { return s16(s16(p, v & 0xffff), v >> 16); }

uint32_t crc32_of(const uint8_t *p, size_t n) {
  static uint32_t t[8][256];
  static int made;
  uint32_t c = 0xffffffffu;
  if (!made) {
    for (uint32_t i = 0; i < 256; i++) {
      uint32_t k = i;
      for (int j = 0; j < 8; j++) k = (k & 1) ? 0xedb88320u ^ (k >> 1) : k >> 1;
      t[0][i] = k;
    }
    for (uint32_t i = 0; i < 256; i++)
      for (int j = 1; j < 8; j++) t[j][i] = t[0][t[j - 1][i] & 255] ^ (t[j - 1][i] >> 8);
    made = 1;
  }
  for (; n >= 8; n -= 8, p += 8) {
    uint32_t a = c ^ g32(p), b = g32(p + 4);
    c = t[7][a & 255] ^ t[6][a >> 8 & 255] ^ t[5][a >> 16 & 255] ^ t[4][a >> 24] ^
        t[3][b & 255] ^ t[2][b >> 8 & 255] ^ t[1][b >> 16 & 255] ^ t[0][b >> 24];
  }
  while (n--) c = t[0][(c ^ *p++) & 255] ^ (c >> 8);
  return ~c;
}

int omni_read(Omni *o, const char *path) {
  const uint8_t *d, *end = NULL;
  size_t n, p;
  uint32_t list, list_size;
  memset(o, 0, sizeof *o);
  if (!file_read(path, &o->file)) { say("can't read %s", path); return 0; }
  d = o->file.p;
  n = o->file.n;
  if (n < 26 || n > 0x7fffffffu) goto bad;
  for (size_t i = n - 22;; i--) {                       /* the end record, perhaps followed by a comment */
    if (g32(d + i) == END_SIG && i + 22 + g16(d + i + 20) == n) { end = d + i; break; }
    if (!i || n - i > 66000) break;
  }
  if (!end) goto bad;
  o->n = g16(end + 10);
  list_size = g32(end + 12);
  list = g32(end + 16);
  if ((uint64_t)list + list_size > (uint64_t)(end - d) || !o->n || o->n == 0xffff) goto bad;
  if (list == 4) o->readahead = g32(d);
  o->e = xmalloc(o->n * sizeof *o->e);
  memset(o->e, 0, o->n * sizeof *o->e);
  p = list;
  for (uint32_t i = 0; i < o->n; i++) {
    Entry *e = &o->e[i];
    const uint8_t *h = d + p;
    uint32_t ln, lx, lc;
    uint64_t at;
    if (p + 46 > (size_t)list + list_size || g32(h) != LIST_SIG) goto bad;
    for (int k = 0; k < 6; k++) e->head[k] = (uint16_t)g16(h + 4 + 2 * k);
    e->crc = g32(h + 16);
    e->size = g32(h + 20);
    ln = g16(h + 28);
    lx = g16(h + 30);
    lc = g16(h + 32);
    e->attr_in = (uint16_t)g16(h + 36);
    e->attr_ex = g32(h + 38);
    e->at = g32(h + 42);
    if (p + 46 + ln + lx + lc > (size_t)list + list_size) goto bad;
    /* Everything in an omni.ja is stored as it is. If that ever changes, leave the file alone. */
    if (e->head[3] != 0 || e->size != g32(h + 24) || (e->head[2] & ~0x0800u)) {
      say("%s: packed in a way this version doesn't know", path);
      return 0;
    }
    e->name = xmalloc(ln + 1);
    memcpy(e->name, h + 46, ln);
    e->name[ln] = 0;
    if (strlen(e->name) != ln) goto bad;
    if ((uint64_t)e->at + 30 > n || g32(d + e->at) != LOCAL_SIG) goto bad;
    at = (uint64_t)e->at + 30 + g16(d + e->at + 26) + g16(d + e->at + 28);
    if (at + e->size > n) goto bad;
    e->data = d + at;
    if (crc32_of(e->data, e->size) != e->crc) { say("%s: %s is damaged", path, e->name); return 0; }
    p += 46 + ln + lx + lc;
  }
  return 1;
bad:
  say("%s is not an archive this version knows", path);
  return 0;
}

void omni_set(Omni *o, Entry *e, uint8_t *content, size_t n) {
  if (n == e->size && !memcmp(content, e->data, n)) { free(content); return; }
  if (!e->own) o->changed++;
  free(e->own);
  e->own = content;
  e->data = content;
  e->size = (uint32_t)n;
  e->crc = crc32_of(content, n);
}

static int by_place(const void *a, const void *b) {
  const Entry *x = *(Entry *const *)a, *y = *(Entry *const *)b;
  return x->at < y->at ? -1 : x->at > y->at;
}

static size_t local_size(const Entry *e) { return 30 + strlen(e->name) + (size_t)e->size; }

int omni_write(const Omni *o, const char *path) {
  Entry **order = xmalloc(o->n * sizeof *order);
  uint32_t *place = xmalloc(o->n * sizeof *place);     /* new position, by number in the list of contents */
  uint64_t list_size = 0, at;
  uint32_t readahead = 0;
  uint8_t h[64], *q, *list;
  OutFile *f;
  Omni back;
  int ok;

  for (uint32_t i = 0; i < o->n; i++) {
    order[i] = &o->e[i];
    list_size += 46 + strlen(o->e[i].name);
  }
  qsort(order, o->n, sizeof *order, by_place);           /* the engine's own order: what it needs first comes first */
  at = 4 + list_size + 22;                               /* the engine's files keep a spare end record after the list */
  for (uint32_t i = 0; i < o->n; i++) {
    const Entry *e = order[i];
    /* The read-ahead length ends exactly after one of the files; it has to end after the same one again. */
    uint64_t old_end = i + 1 < o->n ? order[i + 1]->at : o->file.n - 22;
    place[e - o->e] = (uint32_t)at;
    at += local_size(e);
    if (old_end <= o->readahead) readahead = (uint32_t)at;
  }
  if (at + 22 > 0x7fffffffu) { free(order); free(place); return 0; }
  if (o->readahead && !readahead) readahead = (uint32_t)(4 + list_size + 22);

  q = list = xmalloc((size_t)list_size);
  for (uint32_t i = 0; i < o->n; i++) {
    const Entry *e = &o->e[i];
    size_t ln = strlen(e->name);
    q = s32(q, LIST_SIG);
    for (int k = 0; k < 6; k++) q = s16(q, e->head[k]);
    q = s32(s32(s32(q, e->crc), e->size), e->size);
    q = s16(s16(s16(s16(s16(q, (uint32_t)ln), 0), 0), 0), e->attr_in);
    q = s32(s32(q, e->attr_ex), place[i]);
    memcpy(q, e->name, ln);
    q += ln;
  }

  f = out_open(path);
  if (!f) { say("can't write %s", path); free(order); free(place); free(list); return 0; }
  s32(h, readahead);
  out_write(f, h, 4);
  out_write(f, list, (size_t)list_size);
  for (int pass = 0; pass < 2; pass++) {
    uint8_t *z = s32(h, END_SIG);
    z = s16(s16(s16(s16(z, 0), 0), o->n), o->n);
    z = s32(s32(z, (uint32_t)list_size), 4);
    z = s16(z, 0);
    if (pass == 1)
      for (uint32_t i = 0; i < o->n; i++) {
        const Entry *e = order[i];
        uint8_t l[30], *y = s32(l, LOCAL_SIG);
        size_t ln = strlen(e->name);
        for (int k = 1; k < 6; k++) y = s16(y, e->head[k]);
        y = s32(s32(s32(y, e->crc), e->size), e->size);
        s16(s16(y, (uint32_t)ln), 0);
        out_write(f, l, 30);
        out_write(f, e->name, ln);
        out_write(f, e->data, e->size);
      }
    out_write(f, h, (size_t)(z - h));
  }
  ok = out_close(f);
  free(order);
  free(place);
  free(list);
  if (!ok) { say("writing %s went wrong (is the disk full?)", path); return 0; }

  /* Read it back. Nothing goes into the browser that isn't exactly what was meant. */
  ok = omni_read(&back, path) && back.n == o->n && (!o->readahead || back.readahead == readahead);
  for (uint32_t i = 0; ok && i < o->n; i++) {
    const Entry *a = &o->e[i], *b = &back.e[i];
    if (strcmp(a->name, b->name) || a->size != b->size || memcmp(a->data, b->data, a->size)) {
      say("%s: %s came out wrong", path, a->name);
      ok = 0;
    }
  }
  omni_free(&back);
  return ok;
}

void omni_free(Omni *o) {
  for (uint32_t i = 0; o->e && i < o->n; i++) { free(o->e[i].name); free(o->e[i].own); }
  free(o->e);
  free(o->file.p);
  memset(o, 0, sizeof *o);
}
