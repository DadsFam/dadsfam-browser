/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The engine updater on Windows. What it promises is the same as on Linux (see linux/update-engine):
 *   - an engine is only used after Mozilla's signature (pinned release key) and the SHA-512 checksum are right, and the
 *     installer that it comes in must carry Mozilla's Windows signature as well;
 *   - every engine is started once, with a throwaway profile, before anybody gets it;
 *   - if our own layer is what stops it, the engine goes in with less of our layer. A security update never waits for us;
 *   - each engine has a folder of its own and the file "current" names the one in use, so an open browser is never
 *     disturbed and there is no moment without an engine. */
#ifndef DFB_UPDATE_H
#define DFB_UPDATE_H
#include "win.h"

enum { UPDATE_LOOK, UPDATE_FORCE, UPDATE_RELAYER };

typedef struct {
  int state;                    /* 0 = busy, 1 = fine, 2 = problem */
  int percent;
  const wchar_t *step;          /* looking, downloading, unpacking, checking, finishing */
  uint64_t got, total;          /* of the download */
  wchar_t message[512];         /* the problem, in words for people */
} Progress;

extern void (*update_progress)(const Progress *p);   /* called by the thread that does the work */
extern volatile LONG update_stop;                    /* set it to make the updater give up soon */
int update_run(int mode);                            /* 1 = fine */
int update_due(void);                                /* is it time for another look? */

wchar_t *engine_in_use(void);                        /* its folder, to be freed, or NULL */
wchar_t *engine_fact(const wchar_t *folder, const char *key);    /* "Version", "BuildID"; NULL = not there */
wchar_t *layer_fact(const wchar_t *folder, const char *key);     /* "version", "level", "from", "checked", "tries" */
int folder_in_use(const wchar_t *folder);            /* does a program run from it? */
#define UPDATE_LOCK L"Local\\DadsFamBrowserUpdate"
#define UPDATE_STOP L"Local\\DadsFamBrowserUpdateStop"
#endif
