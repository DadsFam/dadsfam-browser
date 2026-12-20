/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The few things that differ between Linux and Windows. Paths are UTF-8 everywhere in this program. */
#ifndef DFB_OS_H
#define DFB_OS_H
#include <stddef.h>
#include <stdint.h>

typedef struct { uint8_t *p; size_t n; } Buf;

void *xmalloc(size_t n);                              /* never returns NULL */
void *xrealloc(void *p, size_t n);
char *xstrdup(const char *s);
char *path_join(const char *a, const char *b);        /* a/b, to be freed */

int file_read(const char *path, Buf *out);            /* 1 = read; a 0 byte follows the content */
int file_exists(const char *path);
int file_replace(const char *from, const char *to);   /* rename over an existing file */
int file_remove(const char *path);

typedef struct OutFile OutFile;
OutFile *out_open(const char *path);
int out_write(OutFile *f, const void *p, size_t n);
int out_seek(OutFile *f, uint32_t at);
int out_close(OutFile *f);                            /* writes it to disk for good; 1 = fine */

void say(const char *fmt, ...);                       /* one line for the log */
extern void (*say_to)(const char *line);              /* where the lines go; NULL = standard error */
#endif
