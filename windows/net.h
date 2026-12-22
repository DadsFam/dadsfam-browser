/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Downloads. Only over https (and from this computer itself, which is what the tests use). */
#ifndef DFB_NET_H
#define DFB_NET_H
#include <stdint.h>
#include <wchar.h>
typedef int (*NetStep)(void *ctx, uint64_t got, uint64_t total);       /* 0 = stop. total is 0 when it isn't known */
int net_get(const wchar_t *url, const wchar_t *to);                    /* a small file, whole or not at all */
int net_get_big(const wchar_t *url, const wchar_t *to, NetStep step, void *ctx);  /* goes on where an earlier try stopped */
int net_answered(void);   /* after net_get didn't get the file: 1 = the server answered with an error, 0 = no answer came */
#endif
