/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Is this list really signed by Mozilla? Windows has no gpg, so the files are read here; the sums themselves (RSA and the
 * hashes) are done by Windows' own cryptography.
 *
 * Yes only if all of this is true, the same as the updater on Linux asks of gpg:
 *   - KEY holds the key with the pinned fingerprint, and that key isn't revoked or expired;
 *   - the signature was made with that key, or with a signing key that the pinned key has vouched for and that isn't
 *     revoked or expired;
 *   - it is an RSA signature with SHA-256, SHA-384 or SHA-512 over exactly these bytes. */
#ifndef DFB_PGP_H
#define DFB_PGP_H
#include <stddef.h>
#include <stdint.h>
/* now = seconds since 1970. why (may be NULL) gets a few words when the answer is no. */
int pgp_check(const char *key, size_t key_n, const char *sig, size_t sig_n, const void *data, size_t data_n,
              const char *pin, uint64_t now, const char **why);
#endif
