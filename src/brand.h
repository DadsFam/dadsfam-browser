/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Gives an engine folder the DadsFam name, pictures, words and icons.
 *
 * What to change is listed in three small tables in the brand folder; every line starts with a pattern for the file's
 * name inside omni.ja (* = anything, ? = one character) and the parts are separated by tabs:
 *   files.map   pattern  file            replace it with this file of ours ("-" = leave it as it is)
 *   icons.map   pattern  glyph  [ink]    draw our icon at the size and in the colouring of the one it replaces
 *   text.map    pattern  old  new        change these words (both files and icons are left alone if a word isn't there)
 * In text.map "\n" stands for the end of a line, and "@sentence-case" as the old words turns labels into sentence case.
 * In files.map and icons.map the first line that fits counts. A line that fits nothing does nothing, so the tables can
 * go on working with engines that are older or newer than this version. */
#ifndef DFB_BRAND_H
#define DFB_BRAND_H
/* 1 = done, 2 = nothing to change, 0 = failed and nothing was changed. report may be NULL. */
int brand_engine(const char *engine, const char *brand, const char *report);
int glob_match(const char *pattern, const char *name);
/* Fills in an icon template for a stock icon. NULL when the stock file isn't a plain picture. */
char *icon_fill(const char *tpl, const char *stock, const char *ink);
#endif
