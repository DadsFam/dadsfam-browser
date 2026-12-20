/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "brand.h"
#include "omni.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- tables ---- */

typedef struct { char *part[4]; int parts; uint32_t used; Buf file; int tried; } Row;
typedef struct { Buf text; Row *r; size_t n; } Table;

/* "\n" in a map stands for the end of a line, so that a word can be told apart by the line that comes after it */
static void unescape(char *s) {
  char *w = s;
  for (; *s; s++) {
    if (s[0] == '\\' && s[1] == 'n') { *w++ = '\n'; s++; }
    else *w++ = *s;
  }
  *w = 0;
}

static int table_read(Table *t, const char *dir, const char *name) {
  char *path = path_join(dir, name), *p;
  int ok = file_read(path, &t->text);
  free(path);
  t->r = NULL;
  t->n = 0;
  if (!ok) return 0;
  for (p = (char *)t->text.p; *p;) {
    char *line = p, *end = p + strcspn(p, "\r\n");
    Row r;
    p = end + strspn(end, "\r\n");
    *end = 0;
    if (!*line || *line == '#') continue;
    memset(&r, 0, sizeof r);
    while (r.parts < 4 && line) {
      char *tab = strchr(line, '\t');
      if (tab) *tab++ = 0;
      unescape(line);
      r.part[r.parts++] = line;
      line = tab;
    }
    if (r.parts < 2) continue;
    t->r = xrealloc(t->r, (t->n + 1) * sizeof *t->r);
    t->r[t->n++] = r;
  }
  return 1;
}
static void table_free(Table *t) {
  for (size_t i = 0; i < t->n; i++) free(t->r[i].file.p);
  free(t->r);
  free(t->text.p);
}

int glob_match(const char *p, const char *s) {
  const char *star = NULL, *from = NULL;
  while (*s) {
    if (*p == '*') { star = p++; from = s; }
    else if (*p == '?' || *p == *s) { p++; s++; }
    else if (star) { p = star + 1; s = ++from; }
    else return 0;
  }
  while (*p == '*') p++;
  return !*p;
}

static Row *first_fit(Table *t, const char *name) {
  for (size_t i = 0; i < t->n; i++) if (glob_match(t->r[i].part[0], name)) return &t->r[i];
  return NULL;
}

/* A file of the brand folder, read once. NULL when there is no such file. */
static const Buf *row_file(Row *r, const char *brand, const char *dir, const char *suffix) {
  if (!r->tried) {
    char *a = path_join(brand, dir), *b = xmalloc(strlen(r->part[1]) + strlen(suffix) + 1), *c;
    strcat(strcpy(b, r->part[1]), suffix);
    c = *dir ? path_join(a, b) : path_join(brand, b);
    r->tried = 1;
    if (!file_read(c, &r->file)) { r->file.p = NULL; say("missing in the brand folder: %s%s", dir, b); }
    free(a);
    free(b);
    free(c);
  }
  return r->file.p ? &r->file : NULL;
}

/* ---- text that grows ---- */

typedef struct { char *p; size_t n, room; } Text;
static void put(Text *t, const char *s, size_t n) {
  if (t->n + n + 1 > t->room) t->p = xrealloc(t->p, t->room = (t->n + n + 1) * 2);
  memcpy(t->p + t->n, s, n);
  t->p[t->n += n] = 0;
}
static char *replace_all(const char *s, size_t n, const char *old, const char *new, size_t *out_n, uint32_t *times) {
  size_t lo = strlen(old), ln = strlen(new);
  const char *at = s, *end = s + n;
  Text t = { NULL, 0, 0 };
  *times = 0;
  for (;;) {
    const char *hit = NULL;
    for (const char *q = at; lo && (size_t)(end - q) >= lo; q++) {
      q = memchr(q, old[0], (size_t)(end - q) - lo + 1);
      if (!q) break;
      if (!memcmp(q, old, lo)) { hit = q; break; }
    }
    if (!hit) break;
    put(&t, at, (size_t)(hit - at));
    put(&t, new, ln);
    at = hit + lo;
    ++*times;
  }
  if (!*times) { free(t.p); return NULL; }
  put(&t, at, (size_t)(end - at));
  *out_n = t.n;
  return t.p;
}

static int has(const char *s, size_t n, const char *words) {
  size_t ln = strlen(words);
  for (const char *end = s + n; (size_t)(end - s) >= ln && (s = memchr(s, *words, (size_t)(end - s) - ln + 1)); s++)
    if (!memcmp(s, words, ln)) return 1;
  return 0;
}

/* ---- menus in sentence case ---- */

/* The engine writes its menus and buttons in title case ("Open Link in New Tab"); our own menu, and most of the world,
 * write "Open link in new tab". A text.map line whose words are "@sentence-case" turns the labels of the files it fits
 * into that: the attributes people read as a name (.label, .tooltiptext, .placeholder and the like) and short texts that
 * aren't sentences, also each choice of a { $count -> } list in them. Its third part lists names that keep their
 * capital; a name of more words is written with "_" ("DadsFam_Browser"). Only plain capitalised words change (DadsFam,
 * PDF, iPhone and the like are left alone), never the first word, nothing inside { }, and not a word that starts a new
 * sentence or comes after a dash. A label the engine adds later is changed the same way, without a new table. */

static int listed(const char *w, size_t n, const char *keep) {
  while (keep && *keep) {
    size_t k = strcspn(keep, " ");
    if (k == n && !memcmp(keep, w, n)) return 1;
    keep += k;
    keep += strspn(keep, " ");
  }
  return 0;
}

/* "Word" or "Word-in-Word": a capital, then small letters, in every part ("A-Z" is no word) */
static int capitalised(const char *w, size_t n) {
  size_t i = 0, part = 1;
  if (n < 2 || !isupper((unsigned char)w[0])) return 0;
  for (i = 1; i < n; i++) {
    if (w[i] == '-' && i + 1 < n && w[i - 1] != '-') {
      if (part < 2 || !isalpha((unsigned char)w[i + 1])) return 0;
      i++;
      part = 1;
      continue;
    }
    if (!islower((unsigned char)w[i])) return 0;
    part++;
  }
  return w[n - 1] != '-' && part >= 2;
}

/* marks where the names of more than one word are, so that their words keep their capitals */
static void protect(const char *v, const char *end, const char *keep, unsigned char *mask) {
  char phrase[128];
  size_t len = (size_t)(end - v);
  while (keep && *keep) {
    size_t k = strcspn(keep, " ");
    if (k < sizeof phrase && memchr(keep, '_', k)) {
      size_t i;
      memcpy(phrase, keep, k);
      phrase[k] = 0;
      for (i = 0; i < k; i++) if (phrase[i] == '_') phrase[i] = ' ';
      for (i = 0; i + k <= len; i++)
        if (!memcmp(v + i, phrase, k)) { memset(mask + i, 1, k); i += k - 1; }
    }
    keep += k;
    keep += strspn(keep, " ");
  }
}

/* a dash or a dot between two parts of a label: what follows starts afresh */
static int separator(const char *w, const char *we) {
  size_t n = (size_t)(we - w);
  return (n == 1 && (*w == '-' || *w == '|')) || (n == 2 && !memcmp(w, "\xc2\xb7", 2)) ||
         (n == 3 && (!memcmp(w, "\xe2\x80\x94", 3) || !memcmp(w, "\xe2\x80\x93", 3)));
}

static uint32_t sentence_line(char *v, char *end, const char *keep) {
  uint32_t changed = 0;
  int first = 1, stop = 0, depth = 0;
  char *p = v;
  unsigned char *mask = NULL;
  if (keep && strchr(keep, '_') && end > v) {
    mask = xmalloc((size_t)(end - v));
    memset(mask, 0, (size_t)(end - v));
    protect(v, end, keep, mask);
  }
  while (p < end) {
    char *w, *we, *c;
    int braces = depth > 0;
    while (p < end && (*p == ' ' || *p == '\t')) p++;
    if (p >= end) break;
    w = p;
    while (p < end && *p != ' ' && *p != '\t') {
      if (*p == '{') { depth++; braces = 1; }
      else if (*p == '}' && depth > 0) depth--;
      p++;
    }
    we = p;
    if (!braces && !first && !stop) {
      for (c = w; c < we && !isalpha((unsigned char)*c); c++) if ((unsigned char)*c >= 0x80) break;
      if (c < we && isalpha((unsigned char)*c)) {
        char *ce = c;
        while (ce < we && (isalpha((unsigned char)*ce) || *ce == '-')) ce++;
        while (ce > c && ce[-1] == '-') ce--;
        if (capitalised(c, (size_t)(ce - c)) && !listed(c, (size_t)(ce - c), keep) && !(mask && mask[c - v])) {
          for (char *q = c; q < ce; q++) *q = (char)tolower((unsigned char)*q);
          changed++;
        }
      }
    }
    if (we > w) stop = we[-1] == '.' || we[-1] == '?' || we[-1] == '!' || we[-1] == ':' || separator(w, we);
    if (we - w >= 3 && !memcmp(we - 3, "\xe2\x80\xa6", 3)) stop = 0;       /* "…" carries on */
    first = 0;
  }
  free(mask);
  return changed;
}

/* the attributes that are read as a name */
static const char *const NAME_ATTRS[] = { "label", "aria-label", "tooltiptext", "placeholder", "toolbarname", "value", "title",
                                          "heading", "buttonlabel", NULL };

/* a short text that isn't a sentence: up to seven words, no full stop at the end, no markup */
static int short_text(const char *v, const char *e) {
  int words = 0, in = 0;
  if (e > v && e[-1] == '.') return 0;
  for (const char *p = v; p < e; p++) {
    if (*p == '<') return 0;
    if (*p == ' ' || *p == '\t') in = 0;
    else if (!in) { in = 1; words++; }
  }
  return words > 0 && words <= 7;
}

static char *sentence_case(const char *s, size_t n, const char *keep, size_t *out_n, uint32_t *times) {
  char *t = xmalloc(n + 1), *p, *end;
  enum { NONE, VALUE, NAME } ctx = NONE;
  memcpy(t, s, n);
  t[n] = 0;
  *times = 0;
  for (p = t, end = t + n; p < end;) {
    char *line = p, *eol = memchr(p, '\n', (size_t)(end - p)), *q = line, *v = NULL, *ve;
    int always = 0;
    if (!eol) eol = end;
    p = eol + 1;
    ve = eol;
    if (ve > line && ve[-1] == '\r') ve--;
    if (q < ve && (*q == ' ' || *q == '\t')) {
      while (q < ve && (*q == ' ' || *q == '\t')) q++;
      if (*q == '.') {                                    /* .attribute = text */
        char *eq = q + 1;
        size_t an;
        while (eq < ve && (isalnum((unsigned char)*eq) || *eq == '-')) eq++;
        an = (size_t)(eq - q - 1);
        ctx = NONE;
        for (int i = 0; NAME_ATTRS[i]; i++)
          if (strlen(NAME_ATTRS[i]) == an && !memcmp(q + 1, NAME_ATTRS[i], an)) ctx = NAME;
        if (ctx == NAME && ve - eq >= 2 && !memcmp(eq, " =", 2)) { v = eq + 2; always = 1; }
      } else if (*q == '[' || (*q == '*' && q + 1 < ve && q[1] == '[')) {   /* [one] text, *[other] text */
        char *rb = memchr(q, ']', (size_t)(ve - q));
        if (rb && ctx != NONE) { v = rb + 1; always = ctx == NAME; }
      }
    } else if (q < ve && isalpha((unsigned char)*q)) {    /* message = text */
      char *eq = q;
      while (eq < ve && (isalnum((unsigned char)*eq) || *eq == '-' || *eq == '_')) eq++;
      ctx = NONE;
      if (ve - eq >= 2 && !memcmp(eq, " =", 2)) { ctx = VALUE; v = eq + 2; }
    } else if (q < ve && *q == '#') {
      ctx = NONE;
    }
    if (v) {
      while (v < ve && (*v == ' ' || *v == '\t')) v++;
      if (v < ve && (always || short_text(v, ve))) *times += sentence_line(v, ve, keep);
    }
  }
  if (!*times) { free(t); return NULL; }
  *out_n = n;
  return t;
}

/* ---- icons ---- */

/* The value of an attribute of the first <svg> tag. */
static int attribute(const char *svg, const char *name, char *out, size_t room) {
  const char *tag = strstr(svg, "<svg"), *end, *p;
  size_t ln = strlen(name);
  if (!tag || !(end = strchr(tag, '>'))) return 0;
  for (p = tag; (p = strstr(p, name)) && p < end; p += ln) {
    const char *q = p + ln;
    char quote;
    size_t n = 0;
    if (!isspace((unsigned char)p[-1])) continue;
    while (isspace((unsigned char)*q)) q++;
    if (*q++ != '=') continue;
    while (isspace((unsigned char)*q)) q++;
    quote = *q++;
    if (quote != '"' && quote != '\'') continue;
    while (q[n] && q[n] != quote && n + 1 < room) { out[n] = q[n]; n++; }
    out[n] = 0;
    return 1;
  }
  return 0;
}

/* How thick a line has to be, in pixels, to look right at a size. */
static double line_at(double s) {
  static const double at[][2] = { { 8, 1.15 }, { 12, 1.25 }, { 16, 1.32 }, { 20, 1.5 }, { 24, 1.8 }, { 32, 2.15 },
                                  { 48, 2.7 }, { 64, 3.3 }, { 128, 5.6 }, { 256, 10 } };
  size_t n = sizeof at / sizeof *at;
  if (s <= at[0][0]) return at[0][1];
  for (size_t i = 1; i < n; i++)
    if (s <= at[i][0]) return at[i - 1][1] + (at[i][1] - at[i - 1][1]) * (s - at[i - 1][0]) / (at[i][0] - at[i - 1][0]);
  return at[n - 1][1] * s / at[n - 1][0];
}

static int white(const char *colour, size_t n) {
  for (size_t i = 1; i < n && i < 7; i++) if (colour[i] != 'f' && colour[i] != 'F') return 0;
  return 1;
}

/* The colour a stock icon is drawn in, when it doesn't take the colour of the text around it. */
static int own_colour(const char *svg, char *out) {
  for (const char *p = svg; (p = strpbrk(p, "fs")); p++) {
    const char *q = !strncmp(p, "fill", 4) ? p + 4 : !strncmp(p, "stroke", 6) ? p + 6 : NULL;
    size_t n = 1;
    if (!q) continue;
    while (*q == '=' || *q == ':' || *q == '"' || *q == '\'' || isspace((unsigned char)*q)) q++;
    if (*q != '#') continue;
    while (isxdigit((unsigned char)q[n])) n++;
    if (n != 4 && n != 5 && n != 7 && n != 9) continue;
    if (white(q, n)) continue;                                                /* white is a background */
    memcpy(out, q, n);
    out[n] = 0;
    return 1;
  }
  return 0;
}

char *icon_fill(const char *tpl, const char *stock, const char *ink) {
  char w[24] = "", h[24] = "", box[96] = "", size[64], sw[32], colour[16];
  double pw, ph, s, v[4];
  char *a, *b;
  size_t n;
  uint32_t times;
  if (!strstr(stock, "<svg")) return NULL;
  attribute(stock, "width", w, sizeof w);
  attribute(stock, "height", h, sizeof h);
  pw = strtod(w, NULL);
  ph = strtod(h, NULL);
  if (strchr(w, '%') || strchr(h, '%')) pw = ph = 0;
  if ((pw <= 0 || ph <= 0) && attribute(stock, "viewBox", box, sizeof box) &&
      sscanf(box, "%lf%*[ ,]%lf%*[ ,]%lf%*[ ,]%lf", &v[0], &v[1], &v[2], &v[3]) == 4) {
    if (pw <= 0) pw = v[2];
    if (ph <= 0) ph = v[3];
  }
  if (pw <= 0 || ph <= 0 || pw > 4096 || ph > 4096) return NULL;
  s = pw < ph ? pw : ph;
  snprintf(size, sizeof size, "width=\"%g\" height=\"%g\" ", pw, ph);
  snprintf(sw, sizeof sw, "%.3g", line_at(s) * 24 / s);
  for (char *c = size; *c; c++) if (*c == ',') *c = '.';       /* whatever the language of the computer */
  for (char *c = sw; *c; c++) if (*c == ',') *c = '.';
  a = replace_all(tpl, strlen(tpl), "@SIZE@", size, &n, &times);
  if (!a) return NULL;
  b = replace_all(a, n, "@SW@", sw, &n, &times);
  if (!b) return a;
  free(a);
  if (!ink && strstr(stock, "context-fill")) return b;
  if (!ink && strstr(stock, "currentColor")) ink = "currentColor";
  if (!ink && own_colour(stock, colour)) ink = colour;
  if (!ink) return b;
  if ((a = replace_all(b, n, "context-fill-opacity", "1", &n, &times))) { free(b); b = a; }
  if ((a = replace_all(b, n, "context-fill #000", "context-fill", &n, &times))) { free(b); b = a; }   /* its second choice */
  if ((a = replace_all(b, n, "context-fill", ink, &n, &times))) { free(b); b = a; }
  return b;
}

/* ---- the work ---- */

typedef struct { Table files, icons, text; const char *brand; OutFile *report; uint32_t nfiles, nicons, ntext; } Brand;

static void report(Brand *b, const char *what, const char *name, const char *with) {
  if (!b->report) return;
  out_write(b->report, what, strlen(what));
  out_write(b->report, "\t", 1);
  out_write(b->report, name, strlen(name));
  out_write(b->report, "\t", 1);
  out_write(b->report, with, strlen(with));
  out_write(b->report, "\n", 1);
}

static void brand_archive(Brand *b, Omni *o) {
  for (uint32_t i = 0; i < o->n; i++) {
    Entry *e = &o->e[i];
    size_t ln = strlen(e->name);
    int svg = ln > 4 && !strcmp(e->name + ln - 4, ".svg");
    Row *r;
    if (!ln || e->name[ln - 1] == '/') continue;
    if ((r = first_fit(&b->files, e->name))) {
      const Buf *f = strcmp(r->part[1], "-") ? row_file(r, b->brand, "", "") : NULL;
      if (f) {
        uint8_t *c = xmalloc(f->n + 1);
        memcpy(c, f->p, f->n + 1);
        omni_set(o, e, c, f->n);
        b->nfiles++;
      }
      report(b, f ? "file" : "kept", e->name, r->part[1]);
    } else if (svg && (r = first_fit(&b->icons, e->name))) {
      const Buf *f = strcmp(r->part[1], "-") ? row_file(r, b->brand, "glyphs", ".svg") : NULL;
      char *stock = NULL, *c = NULL;
      if (f) {
        stock = xmalloc(e->size + 1);
        memcpy(stock, e->data, e->size);
        stock[e->size] = 0;
        c = icon_fill((const char *)f->p, stock, r->parts > 2 && *r->part[2] ? r->part[2] : NULL);
        if (c) { omni_set(o, e, (uint8_t *)c, strlen(c)); b->nicons++; }
        free(stock);
      }
      report(b, c ? "icon" : "kept", e->name, r->part[1]);
    } else if (svg) report(b, "stock", e->name, "");
    for (size_t k = 0; k < b->text.n; k++) {
      Row *t = &b->text.r[k];
      uint32_t times;
      size_t n;
      char *c;
      if (t->parts < 2 || !glob_match(t->part[0], e->name)) continue;
      if (!strcmp(t->part[1], "@sentence-case")) c = sentence_case((const char *)e->data, e->size, t->parts > 2 ? t->part[2] : "", &n, &times);
      else if (t->parts < 3) continue;
      /* Words that are added after others ("a" becomes "a b"): not a second time. */
      else if (strstr(t->part[2], t->part[1]) && has((const char *)e->data, e->size, t->part[2])) continue;
      else c = replace_all((const char *)e->data, e->size, t->part[1], t->part[2], &n, &times);
      if (!c) continue;
      omni_set(o, e, (uint8_t *)c, n);
      t->used += times;
      b->ntext += times;
      report(b, "text", e->name, t->parts > 2 ? t->part[2] : t->part[1]);
    }
  }
}

int brand_engine(const char *engine, const char *brand, const char *report_to) {
  static const char *const names[2] = { "omni.ja", "browser/omni.ja" };
  char *path[2], *tmp[2];
  Omni o[2];
  Brand b;
  int read = 0, ok = 1, result = 0;
  memset(&b, 0, sizeof b);
  memset(o, 0, sizeof o);
  b.brand = brand;
  if (!table_read(&b.files, brand, "files.map") | !table_read(&b.icons, brand, "icons.map") |
      !table_read(&b.text, brand, "text.map")) {
    say("no brand tables in %s", brand);
    table_free(&b.files);
    table_free(&b.icons);
    table_free(&b.text);
    return 0;
  }
  if (report_to) b.report = out_open(report_to);
  for (int i = 0; i < 2; i++) {
    char new[32];
    path[i] = path_join(engine, names[i]);
    snprintf(new, sizeof new, "%s.new", names[i]);
    tmp[i] = path_join(engine, new);
  }
  /* First read and check both, then write both next to the old ones, and only then swap them in. */
  for (int i = 0; ok && i < 2; i++) {
    ok = omni_read(&o[i], path[i]);
    read += ok;
    if (ok) brand_archive(&b, &o[i]);
  }
  if (ok && !o[0].changed && !o[1].changed) result = 2;
  for (int i = 0; ok && i < 2; i++) if (o[i].changed) ok = omni_write(&o[i], tmp[i]);
  for (int i = 0; ok && i < 2; i++) if (o[i].changed && !file_replace(tmp[i], path[i])) { say("can't replace %s", path[i]); ok = 0; }
  if (ok && !result) result = 1;
  if (ok) say("names, pictures and icons: %u files, %u icons, %u words changed", b.nfiles, b.nicons, b.ntext);
  for (int i = 0; i < 2; i++) {
    if (!ok) file_remove(tmp[i]);
    omni_free(&o[i]);
    free(path[i]);
    free(tmp[i]);
  }
  if (b.report) out_close(b.report);
  table_free(&b.files);
  table_free(&b.icons);
  table_free(&b.text);
  (void)read;
  return result;
}
