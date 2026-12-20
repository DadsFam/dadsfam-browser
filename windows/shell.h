/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Everything that has to do with Windows itself: Start menu, taskbar, main browser. */
#ifndef DFB_SHELL_H
#define DFB_SHELL_H
#include "win.h"
void shell_app_id(const wchar_t *engine);          /* windows of this engine belong to our icon on the taskbar */
void shell_forget_engine(const wchar_t *folder);   /* takes out what the engine wrote down about this folder */
int shell_shortcuts(int desktop);
void shell_tasks(void);                            /* what a right click on the taskbar icon offers */
void shell_make_default(void);
int shell_close_browser(DWORD most);               /* asks an open browser to close; 1 = none is open any more */
#endif
