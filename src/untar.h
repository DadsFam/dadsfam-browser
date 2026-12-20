/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Unpacks a tar stream into a new folder (Linux only).
 *
 * Why not use tar itself: the updater runs in a locked-down service that may not create set-user-ID files. On systems
 * with a recent systemd that lock also stops GNU tar 1.35 from opening any folder, so updates failed. This does the
 * little that is needed with plain system calls, and is stricter: only folders and ordinary files, nothing outside the
 * folder, nothing that exists already, no special permissions. */
#ifndef DFB_UNTAR_H
#define DFB_UNTAR_H
int untar(int in, const char *folder);    /* 1 = everything unpacked */
#endif
