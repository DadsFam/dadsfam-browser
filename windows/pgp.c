/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#ifdef _WIN32
#include "win.h"
#include <bcrypt.h>
#else
#include "../tests/bcrypt-on-linux.h"
#endif
#include "pgp.h"
#include "../src/os.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { const uint8_t *p; size_t n; } Span;

typedef struct {
  Span body, n, e;
  uint32_t made;
  int rsa;                        /* a kind of key that is understood here */
  /* what the pinned key says about it */
  int vouched, revoked, flags;    /* flags: -1 = nothing said, 2 = may sign */
  uint32_t life, said;            /* how long it counts (0 = for ever), and when that was said */
} Key;

typedef struct {
  int type, rsa, hash, flags, strange;
  Span hashed, s;
  uint32_t made, life, keylife;
  uint8_t left[2];
} Sig;

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

/* ---------------------------------------------------- hashes and RSA ---------------------------------------------------- */

static BCRYPT_ALG_HANDLE algorithm(const wchar_t *name) {
  BCRYPT_ALG_HANDLE a = NULL;
  return BCryptOpenAlgorithmProvider(&a, name, NULL, 0) >= 0 ? a : NULL;
}

static int digest(const wchar_t *name, const Span *part, int parts, uint8_t *out, ULONG out_n) {
  BCRYPT_ALG_HANDLE a = algorithm(name);
  BCRYPT_HASH_HANDLE h = NULL;
  int ok = a && BCryptCreateHash(a, &h, NULL, 0, NULL, 0, 0) >= 0;
  for (int i = 0; ok && i < parts; i++)
    for (size_t done = 0; ok && done < part[i].n;) {
      ULONG n = part[i].n - done > 1 << 20 ? 1 << 20 : (ULONG)(part[i].n - done);
      ok = BCryptHashData(h, (PUCHAR)part[i].p + done, n, 0) >= 0;
      done += n;
    }
  ok = ok && BCryptFinishHash(h, out, out_n, 0) >= 0;
  if (h) BCryptDestroyHash(h);
  if (a) BCryptCloseAlgorithmProvider(a, 0);
  return ok;
}

static int rsa_good(const Key *k, const wchar_t *hash, uint8_t *sum, ULONG sum_n, Span s) {
  BCRYPT_ALG_HANDLE a;
  BCRYPT_KEY_HANDLE h = NULL;
  BCRYPT_PKCS1_PADDING_INFO pad = { hash };
  BCRYPT_RSAKEY_BLOB *blob;
  uint8_t *sig;
  ULONG n;
  int ok;
  if (k->n.n < 256 || k->n.n > 1024 || !k->e.n || k->e.n > 8 || s.n > k->n.n) return 0;    /* 2048 to 8192 bits */
  if (!(a = algorithm(BCRYPT_RSA_ALGORITHM))) return 0;
  n = (ULONG)(sizeof *blob + k->e.n + k->n.n);
  blob = xmalloc(n);
  *blob = (BCRYPT_RSAKEY_BLOB){ BCRYPT_RSAPUBLIC_MAGIC, (ULONG)(k->n.n * 8), (ULONG)k->e.n, (ULONG)k->n.n, 0, 0 };
  memcpy(blob + 1, k->e.p, k->e.n);
  memcpy((uint8_t *)(blob + 1) + k->e.n, k->n.p, k->n.n);
  sig = xmalloc(k->n.n);
  memset(sig, 0, k->n.n);
  memcpy(sig + k->n.n - s.n, s.p, s.n);
  ok = BCryptImportKeyPair(a, NULL, BCRYPT_RSAPUBLIC_BLOB, &h, (PUCHAR)blob, n, 0) >= 0 &&
       BCryptVerifySignature(h, &pad, sum, sum_n, sig, (ULONG)k->n.n, BCRYPT_PAD_PKCS1) == 0;
  if (h) BCryptDestroyKey(h);
  BCryptCloseAlgorithmProvider(a, 0);
  free(sig);
  free(blob);
  return ok;
}

/* ---------------------------------------------------- reading the files ---------------------------------------------------- */

/* Text armour to bytes. *at moves on, so a file with several blocks can be read one after the other. */
static uint8_t *dearmour(const char *text, size_t n, size_t *from, const char *title, size_t *out_n) {
  size_t i = *from, len = strlen(title), k = 0, o = 0;
  uint32_t v = 0;
  uint8_t *out;
  while (i + len <= n && memcmp(text + i, title, len)) i++;
  if (i + len > n) return NULL;
  i += len;
  while (i < n && text[i] != '\n') i++;
  for (;;) {                                          /* lines such as "Version:", up to an empty one */
    size_t line = ++i, used = 0;
    if (line >= n) return NULL;
    while (i < n && text[i] != '\n') { if (text[i] != '\r' && text[i] != ' ' && text[i] != '\t') used++; i++; }
    if (!used) break;
  }
  out = xmalloc((n - i) / 4 * 3 + 3);
  for (; i < n; i++) {
    int c = (unsigned char)text[i], d;
    if (c >= 'A' && c <= 'Z') d = c - 'A';
    else if (c >= 'a' && c <= 'z') d = c - 'a' + 26;
    else if (c >= '0' && c <= '9') d = c - '0' + 52;
    else if (c == '+') d = 62;
    else if (c == '/') d = 63;
    else if (c == '\r' || c == '\n' || c == ' ' || c == '\t') continue;
    else break;                                       /* "=" or "-": the end */
    v = v << 6 | (uint32_t)d;
    if (++k % 4 == 0) { out[o++] = v >> 16; out[o++] = v >> 8; out[o++] = v; v = 0; }
  }
  if (k % 4 == 2) out[o++] = v >> 4;
  if (k % 4 == 3) { out[o++] = v >> 10; out[o++] = v >> 2; }
  *from = i;
  *out_n = o;
  return out;
}

/* The packet that starts at pos. Gives the place of the next one, or 0 when this isn't a packet. */
static size_t packet(Span f, size_t pos, int *tag, Span *body) {
  size_t len = 0, w;
  uint8_t c;
  if (pos >= f.n || !((c = f.p[pos++]) & 0x80)) return 0;
  if (c & 0x40) {
    uint8_t a;
    *tag = c & 63;
    if (pos >= f.n) return 0;
    a = f.p[pos++];
    if (a < 192) len = a;
    else if (a < 224) { if (pos >= f.n) return 0; len = ((size_t)(a - 192) << 8) + f.p[pos++] + 192; }
    else if (a == 255) { if (f.n - pos < 4) return 0; len = be32(f.p + pos); pos += 4; }
    else return 0;                                    /* in pieces: never used for keys and signatures */
  } else {
    *tag = c >> 2 & 15;
    if ((c & 3) == 3) return 0;
    w = (size_t)1 << (c & 3);
    if (f.n - pos < w) return 0;
    while (w--) len = len << 8 | f.p[pos++];
  }
  if (len > f.n - pos) return 0;
  body->p = f.p + pos;
  body->n = len;
  return pos + len;
}

static int number(Span b, size_t *pos, Span *out) {
  size_t n;
  if (*pos > b.n || b.n - *pos < 2) return 0;
  n = (((size_t)b.p[*pos] << 8 | b.p[*pos + 1]) + 7) / 8;
  *pos += 2;
  if (!n || b.n - *pos < n) return 0;
  out->p = b.p + *pos;
  out->n = n;
  *pos += n;
  return 1;
}

static void read_key(Span b, Key *k) {
  size_t pos = 6;
  memset(k, 0, sizeof *k);
  k->body = b;
  k->flags = -1;
  if (b.n < 6 || b.p[0] != 4) return;
  k->made = be32(b.p + 1);
  k->rsa = (b.p[5] == 1 || b.p[5] == 3) && number(b, &pos, &k->n) && number(b, &pos, &k->e);
}

static int fingerprint_is(const Key *k, const char *pin) {
  uint8_t head[3] = { 0x99, k->body.n >> 8, k->body.n }, f[20];
  Span part[2] = { { head, 3 }, k->body };
  char hex[41];
  if (k->body.n > 0xffff || !k->body.n || k->body.p[0] != 4 || !digest(BCRYPT_SHA1_ALGORITHM, part, 2, f, 20)) return 0;
  for (int i = 0; i < 20; i++) sprintf(hex + i * 2, "%02X", f[i]);
  return !strcmp(hex, pin);
}

static int read_sig(Span b, Sig *s) {
  size_t hn, un, pos, end;
  memset(s, 0, sizeof *s);
  s->flags = -1;
  if (b.n < 10 || b.p[0] != 4) return 0;
  s->type = b.p[1];
  s->rsa = b.p[2] == 1 || b.p[2] == 3;
  s->hash = b.p[3];
  hn = (size_t)b.p[4] << 8 | b.p[5];
  if (b.n - 6 < hn + 4) return 0;
  s->hashed.p = b.p;
  s->hashed.n = 6 + hn;
  for (pos = 6, end = 6 + hn; pos < end;) {           /* only what is covered by the signature counts */
    size_t len = b.p[pos++];
    int kind;
    const uint8_t *v;
    if (len >= 192 && len < 255) { if (pos >= end) return 0; len = ((len - 192) << 8) + b.p[pos++] + 192; }
    else if (len == 255) { if (end - pos < 4) return 0; len = be32(b.p + pos); pos += 4; }
    if (!len || len > end - pos) return 0;
    kind = b.p[pos] & 0x7f;
    v = b.p + pos + 1;
    if (kind == 2 && len == 5) s->made = be32(v);
    else if (kind == 3 && len == 5) s->life = be32(v);
    else if (kind == 9 && len == 5) s->keylife = be32(v);
    else if (kind == 27 && len >= 2) s->flags = v[0];
    else if ((b.p[pos] & 0x80) && (kind < 2 || kind > 35 || kind == 20)) s->strange = 1;   /* "don't use me if you don't know this" */
    pos += len;
  }
  un = (size_t)b.p[end] << 8 | b.p[end + 1];
  pos = end + 2;
  if (b.n - pos < un + 2) return 0;
  pos += un;
  memcpy(s->left, b.p + pos, 2);
  pos += 2;
  return number(b, &pos, &s->s);
}

/* ---------------------------------------------------- the questions ---------------------------------------------------- */

static int made_by(const Key *k, const Sig *s, const Span *what, int parts) {
  uint8_t tail[6] = { 4, 0xff, s->hashed.n >> 24, s->hashed.n >> 16, s->hashed.n >> 8, s->hashed.n }, sum[64];
  const wchar_t *hash = s->hash == 8 ? BCRYPT_SHA256_ALGORITHM : s->hash == 9 ? BCRYPT_SHA384_ALGORITHM : s->hash == 10 ? BCRYPT_SHA512_ALGORITHM : NULL;
  ULONG n = s->hash == 8 ? 32 : s->hash == 9 ? 48 : 64;
  Span all[8];
  if (!hash || !k->rsa || !s->rsa || s->strange || parts > 6) return 0;
  memcpy(all, what, parts * sizeof *all);
  all[parts] = s->hashed;
  all[parts + 1] = (Span){ tail, 6 };
  return digest(hash, all, parts + 2, sum, n) && !memcmp(sum, s->left, 2) && rsa_good(k, hash, sum, n, s->s);
}

/* made, and not yet past its date (a key made "tomorrow" still counts: clocks are a little off now and then) */
static int in_date(const Key *k, uint64_t now) {
  return k->made <= now + 86400 && (!k->life || (uint64_t)k->made + k->life > now);
}

static int same_key(const Key *a, const Key *b) { return a->body.n == b->body.n && !memcmp(a->body.p, b->body.p, a->body.n); }

#define MOST 64
int pgp_check(const char *key, size_t key_n, const char *sig, size_t sig_n, const void *data, size_t data_n,
              const char *pin, uint64_t now, const char **why) {
  Key *keys = xmalloc(MOST * sizeof *keys);           /* keys[0] is the pinned one */
  uint8_t *blocks[8], *file = NULL;
  size_t from = 0, n = 0;
  int count = 0, used = 0, ok = 0, tag;
  const char *no = "Mozilla's key isn't in the key file";
  while (used < 8 && (blocks[used] = dearmour(key, key_n, &from, "-----BEGIN PGP PUBLIC KEY BLOCK-----", &n))) {
    Span f = { blocks[used++], n }, body, name = { NULL, 0 };
    Key *now_at = NULL;                                /* the key that the next signature is about */
    uint8_t h0[3], h1[3], h2[5];
    for (size_t pos = 0; (pos = packet(f, pos, &tag, &body));) {
      if (tag == 6) {
        Key k;
        read_key(body, &k);
        now_at = NULL;
        name.p = NULL;
        /* The pinned key may be there more than once (our own copy, and the one that came with the download): what every
         * copy says counts, about the one key. So a copy can add Mozilla's newer signing keys, but none can take back a
         * signing key that Mozilla has withdrawn in another. */
        if (k.rsa && fingerprint_is(&k, pin)) {
          if (!count) keys[count++] = k;
          now_at = keys;
        }
      } else if (now_at && tag == 14) {
        Key k;
        int i = 1;
        read_key(body, &k);
        while (i < count && !same_key(&keys[i], &k)) i++;
        if (i == count) {
          if (count == MOST) break;
          keys[count++] = k;
        }
        now_at = &keys[i];
      } else if (now_at && (tag == 13 || tag == 17)) {
        name = body;
        if (tag == 17) name.p = NULL;
      } else if (now_at && tag == 2) {
        Sig s;
        Span what[4];
        if (!read_sig(body, &s)) continue;
        h0[0] = h1[0] = 0x99;
        h0[1] = keys[0].body.n >> 8; h0[2] = keys[0].body.n;
        what[0] = (Span){ h0, 3 };
        what[1] = keys[0].body;
        if (now_at == keys) {
          int kind = s.type == 0x20 || s.type == 0x1f ? 2 : s.type >= 0x10 && s.type <= 0x13 && name.p ? 4 : 0;
          if (!kind) continue;
          h2[0] = 0xb4; h2[1] = name.n >> 24; h2[2] = name.n >> 16; h2[3] = name.n >> 8; h2[4] = name.n;
          what[2] = (Span){ h2, 5 };
          what[3] = name;
          if (!made_by(keys, &s, what, kind)) continue;
          if (s.type == 0x20) keys[0].revoked = 1;
          else if (s.made >= keys[0].said) { keys[0].said = s.made; keys[0].life = s.keylife; if (s.flags >= 0) keys[0].flags = s.flags; }
          keys[0].vouched = 1;
        } else if (s.type == 0x18 || s.type == 0x28) {
          if (now_at->body.n > 0xffff) continue;
          h1[1] = now_at->body.n >> 8; h1[2] = now_at->body.n;
          what[2] = (Span){ h1, 3 };
          what[3] = now_at->body;
          if (!made_by(keys, &s, what, 4)) continue;
          if (s.type == 0x28) now_at->revoked = 1;
          else if (s.made >= now_at->said) { now_at->said = s.made; now_at->life = s.keylife; now_at->flags = s.flags; now_at->vouched = 1; }
        }
      }
    }
  }
  if (count) {
    no = keys[0].revoked ? "Mozilla has withdrawn its key" : "Mozilla's key isn't valid at this date";
    if (!keys[0].revoked && in_date(&keys[0], now)) {
      no = "the list isn't signed with Mozilla's key";
      from = 0;
      file = dearmour(sig, sig_n, &from, "-----BEGIN PGP SIGNATURE-----", &n);
      if (file) {
        Span f = { file, n }, body, what = { data, data_n };
        for (size_t pos = 0; !ok && (pos = packet(f, pos, &tag, &body));) {
          Sig s;
          if (tag != 2 || !read_sig(body, &s) || s.type != 0) continue;
          for (int i = 0; i < count && !ok; i++) {
            const Key *k = &keys[i];
            if (!k->rsa || !(i ? k->vouched && k->flags >= 0 && (k->flags & 2) : k->flags < 0 || (k->flags & 2))) continue;
            if (!made_by(k, &s, &what, 1)) continue;
            if (k->revoked) no = "the key that signed the list has been withdrawn by Mozilla";
            else if (!in_date(k, now)) no = "the key that signed the list isn't valid at this date";
            else if (s.made > now + 86400 || s.made < k->made || (s.life && (uint64_t)s.made + s.life <= now)) no = "the signature isn't valid at this date";
            else ok = 1;
          }
        }
      }
    }
  }
  free(file);
  while (used--) free(blocks[used]);
  free(keys);
  if (why) *why = ok ? "" : no;
  return ok;
}
