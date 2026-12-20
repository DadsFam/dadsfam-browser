/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Only for tests: the few pieces of Windows' cryptography that windows/pgp.c uses, done by OpenSSL. With this the code that
 * reads keys and signatures can be tried on Linux, under the memory checker. Needs: -lcrypto */
#include <openssl/core_names.h>
#include <openssl/evp.h>
#include <openssl/param_build.h>
#include <openssl/rsa.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
typedef uint32_t ULONG;
typedef uint8_t *PUCHAR;
typedef int32_t NTSTATUS;
typedef const void *BCRYPT_ALG_HANDLE;
typedef EVP_MD_CTX *BCRYPT_HASH_HANDLE;
typedef EVP_PKEY *BCRYPT_KEY_HANDLE;
typedef struct { const wchar_t *pszAlgId; } BCRYPT_PKCS1_PADDING_INFO;
typedef struct { ULONG Magic, BitLength, cbPublicExp, cbModulus, cbPrime1, cbPrime2; } BCRYPT_RSAKEY_BLOB;
#define BCRYPT_SHA1_ALGORITHM L"SHA1"
#define BCRYPT_SHA256_ALGORITHM L"SHA256"
#define BCRYPT_SHA384_ALGORITHM L"SHA384"
#define BCRYPT_SHA512_ALGORITHM L"SHA512"
#define BCRYPT_RSA_ALGORITHM L"RSA"
#define BCRYPT_RSAPUBLIC_MAGIC 0x31415352
#define BCRYPT_RSAPUBLIC_BLOB L"RSAPUBLICBLOB"
#define BCRYPT_PAD_PKCS1 2

static const EVP_MD *md_of(const wchar_t *n) {
  return !wcscmp(n, L"SHA1") ? EVP_sha1() : !wcscmp(n, L"SHA256") ? EVP_sha256() : !wcscmp(n, L"SHA384") ? EVP_sha384() : EVP_sha512();
}
static NTSTATUS BCryptOpenAlgorithmProvider(BCRYPT_ALG_HANDLE *a, const wchar_t *name, const void *x, ULONG f) { (void)x; (void)f; *a = name; return 0; }
static NTSTATUS BCryptCloseAlgorithmProvider(BCRYPT_ALG_HANDLE a, ULONG f) { (void)a; (void)f; return 0; }
static NTSTATUS BCryptCreateHash(BCRYPT_ALG_HANDLE a, BCRYPT_HASH_HANDLE *h, void *o, ULONG on, void *k, ULONG kn, ULONG f) {
  (void)o; (void)on; (void)k; (void)kn; (void)f;
  *h = EVP_MD_CTX_new();
  return EVP_DigestInit_ex(*h, md_of(a), NULL) ? 0 : -1;
}
static NTSTATUS BCryptHashData(BCRYPT_HASH_HANDLE h, PUCHAR p, ULONG n, ULONG f) { (void)f; return EVP_DigestUpdate(h, p, n) ? 0 : -1; }
static NTSTATUS BCryptFinishHash(BCRYPT_HASH_HANDLE h, uint8_t *out, ULONG n, ULONG f) {
  (void)f;
  return EVP_MD_CTX_get_size(h) == (int)n && EVP_DigestFinal_ex(h, out, NULL) ? 0 : -1;
}
static NTSTATUS BCryptDestroyHash(BCRYPT_HASH_HANDLE h) { EVP_MD_CTX_free(h); return 0; }
static NTSTATUS BCryptImportKeyPair(BCRYPT_ALG_HANDLE a, void *x, const wchar_t *t, BCRYPT_KEY_HANDLE *k, PUCHAR p, ULONG n, ULONG f) {
  BCRYPT_RSAKEY_BLOB b;
  OSSL_PARAM_BLD *bld = OSSL_PARAM_BLD_new();
  EVP_PKEY_CTX *c = EVP_PKEY_CTX_new_from_name(NULL, "RSA", NULL);
  BIGNUM *e, *m;
  OSSL_PARAM *ps;
  int ok;
  (void)a; (void)x; (void)t; (void)n; (void)f;
  memcpy(&b, p, sizeof b);
  e = BN_bin2bn(p + sizeof b, (int)b.cbPublicExp, NULL);
  m = BN_bin2bn(p + sizeof b + b.cbPublicExp, (int)b.cbModulus, NULL);
  OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_RSA_N, m);
  OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_RSA_E, e);
  ps = OSSL_PARAM_BLD_to_param(bld);
  *k = NULL;
  ok = EVP_PKEY_fromdata_init(c) > 0 && EVP_PKEY_fromdata(c, k, EVP_PKEY_PUBLIC_KEY, ps) > 0;
  OSSL_PARAM_free(ps);
  OSSL_PARAM_BLD_free(bld);
  EVP_PKEY_CTX_free(c);
  BN_free(e);
  BN_free(m);
  return ok ? 0 : -1;
}
static NTSTATUS BCryptVerifySignature(BCRYPT_KEY_HANDLE k, const void *pad, PUCHAR sum, ULONG sn, PUCHAR sig, ULONG n, ULONG f) {
  EVP_PKEY_CTX *c = EVP_PKEY_CTX_new(k, NULL);
  int ok = EVP_PKEY_verify_init(c) > 0 && EVP_PKEY_CTX_set_rsa_padding(c, RSA_PKCS1_PADDING) > 0 &&
           EVP_PKEY_CTX_set_signature_md(c, md_of(((const BCRYPT_PKCS1_PADDING_INFO *)pad)->pszAlgId)) > 0 && EVP_PKEY_verify(c, sig, n, sum, sn) == 1;
  (void)f;
  EVP_PKEY_CTX_free(c);
  return ok ? 0 : -1;
}
static NTSTATUS BCryptDestroyKey(BCRYPT_KEY_HANDLE k) { EVP_PKEY_free(k); return 0; }
