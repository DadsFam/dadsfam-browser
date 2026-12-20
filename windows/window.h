/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The one window that this program has itself: it shows how far the engine is, in the same look as the browser. */
#ifndef DFB_WINDOW_H
#define DFB_WINDOW_H
/* Runs job on another thread and shows how far it is. 1 = done, 0 = the person gave up. */
int window_run(const wchar_t *heading, int (*job)(void));
void window_say(const wchar_t *heading, const wchar_t *text);
#endif
