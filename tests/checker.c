/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Only for tests/test_updater_windows.py: stands in for the start check. Says what the file CHECKER_ANSWERS tells it:
 * lines "VERSION LEVEL CODE", * = any. Writes down what it was asked in CHECKER_ANSWERS.asked. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void value(const char *dir, const char *file, const char *key, char *out) {
  char p[1024], line[512];
  FILE *f;
  strcpy(out, "?");
  snprintf(p, sizeof p, "%s\\%s", dir, file);
  if (!(f = fopen(p, "r"))) return;
  while (fgets(line, sizeof line, f))
    if (!strncmp(line, key, strlen(key)) && line[strlen(key)] == '=') { strcpy(out, line + strlen(key) + 1); out[strcspn(out, "\r\n")] = 0; break; }
  fclose(f);
}
int main(int argc, char **argv) {
  char version[512], level[512], p[1024], v[64], l[64];
  const char *list = getenv("CHECKER_ANSWERS");
  int code;
  FILE *f;
  if (argc < 2 || !list) return 2;
  value(argv[1], "application.ini", "Version", version);
  value(argv[1], "dadsfam-layer", "level", level);
  snprintf(p, sizeof p, "%s.asked", list);
  if ((f = fopen(p, "a"))) { fprintf(f, "%s %s\n", version, level); fclose(f); }
  if ((f = fopen(list, "r"))) {
    while (fscanf(f, "%63s %63s %d", v, l, &code) == 3)
      if ((!strcmp(v, "*") || !strcmp(v, version)) && (!strcmp(l, "*") || !strcmp(l, level))) return code;
    fclose(f);
  }
  return 0;
}
