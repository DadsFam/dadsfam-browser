/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* What every part of the Windows program needs: text, files and folders, the log, and where everything lives. */
#ifndef DFB_WIN_H
#define DFB_WIN_H
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

#define APP_NAME L"DadsFam Browser"
#define APP_ID L"DadsFam.Browser"              /* the same since version 1: pinned icons belong to it */

/* Where things are. The program folder holds nothing of the person's; that is all in the data folder. */
typedef struct {
  wchar_t *exe;       /* ...\Programs\DadsFam Browser\DadsFam Browser.exe */
  wchar_t *app;       /* the folder it is in */
  wchar_t *layer;     /* app\layer      our part, put there by the installer */
  wchar_t *engines;   /* app\engines    one folder for every engine */
  wchar_t *old;       /* app\engine     where version 1 had its engine */
  wchar_t *current;   /* app\current    the name of the folder in use */
  wchar_t *status;    /* app\status     how things stand, for the browser itself */
  wchar_t *data;      /* ...\Local\DadsFam Browser */
  wchar_t *profile;   /* data\Profile */
  wchar_t *store;     /* data\download  Mozilla's signed files */
  wchar_t *log;       /* data\update.log */
} Places;
extern Places at;
int find_places(void);

wchar_t *wfmt(const wchar_t *fmt, ...);        /* to be freed; use %ls for text */
wchar_t *to_wide(const char *utf8);
char *to_utf8(const wchar_t *w);

int is_file(const wchar_t *p);
int is_dir(const wchar_t *p);
int make_dir(const wchar_t *p);                /* and the folders above it */
int remove_tree(const wchar_t *p);             /* never goes through a link; 1 = it is gone */
int link_tree(const wchar_t *from, const wchar_t *to);   /* shares the files; copies them where that can't be done */
int copy_tree(const wchar_t *from, const wchar_t *to);
int move_dir(const wchar_t *from, const wchar_t *to);    /* keeps trying while a virus scanner looks at it */
int copy_into(const wchar_t *from, const wchar_t *to);   /* one file, with the folders it needs */
int write_file(const wchar_t *p, const void *data, size_t n);   /* all or nothing */
char *read_file(const wchar_t *p, size_t *n);  /* a 0 byte follows; NULL = can't */
uint64_t file_size(const wchar_t *p);
uint64_t file_time(const wchar_t *p);
uint64_t room_mb(const wchar_t *folder);
int sha512_file(const wchar_t *p, char hex[129]);
void each_folder(const wchar_t *in, void (*fn)(const wchar_t *path, const wchar_t *name, void *ctx), void *ctx);

void note(const wchar_t *fmt, ...);            /* one line in the log */
#endif
