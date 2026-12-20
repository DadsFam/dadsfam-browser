/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* dfb-engine: the updater's helper on Linux. */
#define _GNU_SOURCE
#include "brand.h"
#include "omni.h"
#include "os.h"
#include "untar.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static int check(const char *engine) {
  static const char *const names[2] = { "omni.ja", "browser/omni.ja" };
  int ok = 1;
  for (int i = 0; i < 2; i++) {
    char *p = path_join(engine, names[i]);
    Omni o;
    if (omni_read(&o, p)) printf("%s: %u files, %s\n", names[i], o.n, o.readahead ? "quick start" : "plain");
    else ok = 0;
    omni_free(&o);
    free(p);
  }
  return ok;
}

/* Two names swap places in one step, so there is no moment without an engine. Where the file system can't do that, it is
 * done in two steps. */
static int exchange(const char *a, const char *b) {
  if (!syscall(SYS_renameat2, AT_FDCWD, a, AT_FDCWD, b, 2 /* RENAME_EXCHANGE */)) return 1;
  if (errno == EINVAL || errno == ENOSYS || errno == EPERM || errno == ENOTSUP) {
    char *aside = xmalloc(strlen(b) + 8);
    int ok;
    sprintf(aside, "%s.aside", b);
    ok = !rename(b, aside);
    if (ok && rename(a, b)) { ok = 0; rename(aside, b); }
    if (ok) ok = !rename(aside, a);
    free(aside);
    if (ok) return 1;
  }
  say("can't swap %s and %s: %s", a, b, strerror(errno));
  return 0;
}

int main(int argc, char **argv) {
  if (argc >= 4 && argc <= 5 && !strcmp(argv[1], "brand")) return brand_engine(argv[2], argv[3], argc > 4 ? argv[4] : NULL) ? 0 : 1;
  if (argc == 3 && !strcmp(argv[1], "untar")) return untar(0, argv[2]) ? 0 : 1;
  if (argc == 3 && !strcmp(argv[1], "check")) return check(argv[2]) ? 0 : 1;
  if (argc == 4 && !strcmp(argv[1], "exchange")) return exchange(argv[2], argv[3]) ? 0 : 1;
  if (argc == 2 && !strcmp(argv[1], "--version")) return puts("dfb-engine " DFB_VERSION), 0;
  fputs("dfb-engine brand ENGINE BRAND [REPORT]   give an engine folder the DadsFam name, pictures and icons\n"
        "dfb-engine untar FOLDER < ARCHIVE.tar    unpack an engine, files and folders only\n"
        "dfb-engine exchange A B                  two files or folders swap places\n"
        "dfb-engine check ENGINE                  read both archives and check every checksum\n", stderr);
  return 2;
}
