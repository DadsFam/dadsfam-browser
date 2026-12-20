/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Used by tests/test_signature.py:  signature KEY SIG DATA PIN NOW        exit 0 = signed, 1 = not
 *                                   signature KEY SIG DATA PIN NOW fuzz N   damages the files N times; must never fall over */
#include "../windows/pgp.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *slurp(const char *p, size_t *n) {
  FILE *f = fopen(p, "rb");
  char *s = malloc(64 << 20);
  if (!f) { perror(p); exit(2); }
  *n = fread(s, 1, 64 << 20, f);
  fclose(f);
  return realloc(s, *n + 1);
}
int main(int argc, char **argv) {
  size_t kn, sn, dn;
  char *k, *s, *d;
  const char *why = "";
  uint64_t now;
  int ok;
  if (argc < 6) return 2;
  k = slurp(argv[1], &kn);
  s = slurp(argv[2], &sn);
  d = slurp(argv[3], &dn);
  now = strtoull(argv[5], NULL, 10);
  if (argc == 8) {
    int yes = 0, n = atoi(argv[7]);
    srand(7);
    for (int i = 0; i < n; i++) {
      /* exact copies on the heap, so that reading one byte too far is noticed */
      size_t a = rand() % 5 ? kn : (size_t)rand() % (kn + 1), b = rand() % 5 ? sn : (size_t)rand() % (sn + 1);
      char *kk = malloc(a + !a), *ss = malloc(b + !b);
      memcpy(kk, k, a);
      memcpy(ss, s, b);
      for (int j = rand() % 6; j--;) { if (a) kk[(size_t)rand() % a] = (char)rand(); if (b) ss[(size_t)rand() % b] = (char)rand(); }
      yes += pgp_check(kk, a, ss, b, d, dn < 4096 ? dn : 4096, argv[4], now, &why);
      free(kk);
      free(ss);
    }
    printf("%d of %d\n", yes, n);
    ok = 1;
  } else {
    ok = pgp_check(k, kn, s, sn, d, dn, argv[4], now, &why);
    if (ok) puts("signed");
    else printf("no: %s\n", why);
  }
  free(k);
  free(s);
  free(d);
  return !ok;
}
