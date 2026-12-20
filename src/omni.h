/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* omni.ja, the archive the engine keeps its own files in. It is a zip file with the list of contents at the front and
 * the number of bytes to read ahead at start-up in the first four bytes. Both are kept when we write one: an ordinary
 * zip works too, but the browser then starts slower. */
#ifndef DFB_OMNI_H
#define DFB_OMNI_H
#include "os.h"

typedef struct {
  char *name;
  const uint8_t *data;     /* inside the archive that was read, or own */
  uint32_t size, crc;
  uint8_t *own;            /* the new content, when it was replaced */
  uint32_t at;             /* where its local header is */
  uint16_t head[6];        /* made by, needs, flags, method, time, date */
  uint16_t attr_in;
  uint32_t attr_ex;
} Entry;

typedef struct {
  Buf file;
  Entry *e;                /* in the order of the list of contents */
  uint32_t n;
  uint32_t readahead;      /* 0 = the list of contents was not at the front */
  uint32_t changed;
} Omni;

int omni_read(Omni *o, const char *path);             /* 1 = read and every checksum is right */
void omni_set(Omni *o, Entry *e, uint8_t *content, size_t n);   /* takes over content */
int omni_write(const Omni *o, const char *path);      /* writes path, reads it back and compares everything */
void omni_free(Omni *o);
uint32_t crc32_of(const uint8_t *p, size_t n);
#endif
