/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "win.h"
#include "net.h"
#include "../src/os.h"
#include <winhttp.h>
#include <stdlib.h>
#include <string.h>

#ifndef WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_3
#define WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_3 0x00002000
#endif
#ifndef WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY
#define WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 4
#endif

#ifndef WINHTTP_OPTION_REDIRECT_POLICY
#define WINHTTP_OPTION_REDIRECT_POLICY 88
#endif
#ifndef WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP
#define WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP 1
#endif
#ifndef WINHTTP_OPTION_MAX_HTTP_AUTOMATIC_REDIRECTS
#define WINHTTP_OPTION_MAX_HTTP_AUTOMATIC_REDIRECTS 89
#endif
#ifndef ERROR_WINHTTP_REDIRECT_FAILED
#define ERROR_WINHTTP_REDIRECT_FAILED 12156
#endif
#define MOST_STEPS 5            /* a server may send a download on (download.mozilla.org does, to its CDN): at most this often */

typedef struct { HINTERNET session, server, request; DWORD code; uint64_t length, whole; } Answer;

static int answered;            /* the last download that didn't come: 1 = a server did answer, but not with the file */
int net_answered(void) { return answered; }

/* 1 when an address may be used: HTTPS, or the tests' own server on this computer. host gets its name. */
static int secure_address(const wchar_t *url, wchar_t host[256]) {
  URL_COMPONENTS u = { .dwStructSize = sizeof u, .dwHostNameLength = (DWORD)-1, .dwUrlPathLength = (DWORD)-1, .dwExtraInfoLength = (DWORD)-1 };
  host[0] = 0;
  if (!WinHttpCrackUrl(url, 0, 0, &u) || u.dwHostNameLength > 255) return 0;
  memcpy(host, u.lpszHostName, u.dwHostNameLength * sizeof *host);
  host[u.dwHostNameLength] = 0;
  return u.nScheme == INTERNET_SCHEME_HTTPS || !wcscmp(host, L"127.0.0.1");
}

static void hang_up(Answer *a) {
  if (a->request) WinHttpCloseHandle(a->request);
  if (a->server) WinHttpCloseHandle(a->server);
  if (a->session) WinHttpCloseHandle(a->session);
  memset(a, 0, sizeof *a);
}

static int call(const wchar_t *url, uint64_t from, Answer *a) {
  URL_COMPONENTS u = { .dwStructSize = sizeof u, .dwHostNameLength = (DWORD)-1, .dwUrlPathLength = (DWORD)-1, .dwExtraInfoLength = (DWORD)-1 };
  DWORD tls = WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_2 | WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_3, n = sizeof a->code;
  wchar_t host[256], text[128];
  memset(a, 0, sizeof *a);
  if (!WinHttpCrackUrl(url, 0, 0, &u) || u.dwHostNameLength > 255) return 0;
  if (!secure_address(url, host)) { note(L"refused: %ls isn't a secure address", url); return 0; }
  a->session = WinHttpOpen(L"WinHTTP", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
  if (!a->session) a->session = WinHttpOpen(L"WinHTTP", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
  if (!a->session) return 0;
  WinHttpSetTimeouts(a->session, 20000, 20000, 30000, 60000);
  if (!WinHttpSetOption(a->session, WINHTTP_OPTION_SECURE_PROTOCOLS, &tls, sizeof tls)) {
    tls = WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_2;         /* Windows 10 doesn't know the newer one here */
    WinHttpSetOption(a->session, WINHTTP_OPTION_SECURE_PROTOCOLS, &tls, sizeof tls);
  }
  a->server = WinHttpConnect(a->session, host, u.nPort, 0);
  if (a->server)
    a->request = WinHttpOpenRequest(a->server, L"GET", u.lpszUrlPath, NULL, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                    u.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0);
  if (a->request) {
    /* Steps on to another address are followed by WinHTTP itself, but never from HTTPS to plain HTTP, and only so often.
     * Where the answer finally came from is checked below as well. */
    DWORD policy = WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP, most = MOST_STEPS;
    WinHttpSetOption(a->request, WINHTTP_OPTION_REDIRECT_POLICY, &policy, sizeof policy);
    WinHttpSetOption(a->request, WINHTTP_OPTION_MAX_HTTP_AUTOMATIC_REDIRECTS, &most, sizeof most);
  }
  if (a->request && from) {
    wchar_t *range = wfmt(L"Range: bytes=%I64u-", from);
    WinHttpAddRequestHeaders(a->request, range, (DWORD)-1, WINHTTP_ADDREQ_FLAG_ADD);
    free(range);
  }
  if (!a->request || !WinHttpSendRequest(a->request, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0) ||
      !WinHttpReceiveResponse(a->request, NULL) ||
      !WinHttpQueryHeaders(a->request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &a->code, &n, WINHTTP_NO_HEADER_INDEX)) {
    DWORD e = GetLastError();
    answered = e == ERROR_WINHTTP_REDIRECT_FAILED;
    if (answered) note(L"refused: %ls sent the download on more than %d times, or to an address that isn't secure", host, MOST_STEPS);
    else note(L"can't reach %ls (%lu)", host, e);
    hang_up(a);
    return 0;
  }
  /* the address the answer came from, after any steps on */
  DWORD size = 0;
  wchar_t *final = NULL, there[256];
  WinHttpQueryOption(a->request, WINHTTP_OPTION_URL, NULL, &size);
  if (size && size < 65536 && (final = xmalloc(size + sizeof *final)) && WinHttpQueryOption(a->request, WINHTTP_OPTION_URL, final, &size)) {
    final[size / sizeof *final] = 0;
    if (!secure_address(final, there)) {
      note(L"refused: %ls sent the download on to %ls, which isn't a secure address", host, final);
      answered = 1;
      free(final);
      hang_up(a);
      return 0;
    }
  }
  free(final);
  n = sizeof text;
  if (WinHttpQueryHeaders(a->request, WINHTTP_QUERY_CONTENT_LENGTH, WINHTTP_HEADER_NAME_BY_INDEX, text, &n, WINHTTP_NO_HEADER_INDEX))
    a->length = _wcstoui64(text, NULL, 10);
  a->whole = a->code == 200 ? a->length : 0;
  n = sizeof text;
  if (a->code == 206 && WinHttpQueryHeaders(a->request, WINHTTP_QUERY_CONTENT_RANGE, WINHTTP_HEADER_NAME_BY_INDEX, text, &n, WINHTTP_NO_HEADER_INDEX)) {
    wchar_t *slash = wcschr(text, L'/'), *digits = wcspbrk(text, L"0123456789");
    if (slash) a->whole = _wcstoui64(slash + 1, NULL, 10);
    if (!digits || _wcstoui64(digits, NULL, 10) != from) a->code = 0;         /* not the part that was asked for */
  }
  return 1;
}

/* 1 = everything came, 0 = it broke off, -1 = we were asked to stop */
static int pour(Answer *a, HANDLE f, uint64_t have, uint64_t most, NetStep step, void *ctx) {
  uint8_t *buf = xmalloc(1 << 17);
  uint64_t came = 0;
  int ok = step && !step(ctx, have, a->whole) ? -1 : 1;
  while (ok > 0) {
    DWORD n = 0, done = 0;
    if (!WinHttpReadData(a->request, buf, 1 << 17, &n)) { note(L"the connection broke off (%lu)", GetLastError()); ok = 0; break; }
    if (!n) break;
    came += n;
    if (most && have + came > most) { ok = 0; break; }
    if (!WriteFile(f, buf, n, &done, NULL) || done != n) { note(L"can't write the download (%lu)", GetLastError()); ok = 0; break; }
    if (step && !step(ctx, have + came, a->whole)) ok = -1;
  }
  if (ok > 0 && a->length && came != a->length) ok = 0;
  free(buf);
  return ok;
}

int net_get(const wchar_t *url, const wchar_t *to) {
  for (int i = 0; i < 3; i++) {
    Answer a;
    int ok = 0;
    if (i) Sleep(2000 * i);
    answered = 0;
    if (!call(url, 0, &a)) continue;
    if (a.code == 200) {
      HANDLE f = CreateFileW(to, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
      if (f != INVALID_HANDLE_VALUE) {
        ok = pour(&a, f, 0, 16 << 20, NULL, NULL) > 0;
        CloseHandle(f);
      }
    } else {
      note(L"%ls answered %lu", url, a.code);
      answered = 1;
    }
    hang_up(&a);
    if (ok) return 1;
    DeleteFileW(to);
  }
  return 0;
}

int net_get_big(const wchar_t *url, const wchar_t *to, NetStep step, void *ctx) {
  wchar_t *part = wfmt(L"%ls.part", to);
  int ok = 0;
  for (int i = 1; i <= 6 && ok == 0; i++) {
    uint64_t have = file_size(part);
    Answer a;
    if (i > 1) { Sleep(3000 * (i - 1)); if (step && !step(ctx, have, 0)) { ok = -1; break; } }
    if (!call(url, have, &a)) continue;
    if (a.code == 200 || a.code == 206) {
      HANDLE f = CreateFileW(part, GENERIC_WRITE, FILE_SHARE_READ, NULL, a.code == 200 ? CREATE_ALWAYS : OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
      if (f != INVALID_HANDLE_VALUE) {
        LARGE_INTEGER end = { .QuadPart = 0 };
        if (a.code == 200) have = 0;
        SetFilePointerEx(f, end, NULL, FILE_END);
        ok = pour(&a, f, have, a.whole, step, ctx);
        CloseHandle(f);
      }
    } else {
      /* 416: the part is complete already (the checksum will tell), or it isn't a part of this file: start again. The
       * same when the server sent another part than the one asked for (0). After any other answer (the server is busy)
       * what came is kept, and the next try goes on from there; a server that sends the whole file again instead of the
       * rest (200, above) starts it again by itself. */
      note(L"%ls answered %lu", url, a.code);
      if (a.code == 416 && i == 1) ok = 1;
      else if (a.code == 416 || !a.code) DeleteFileW(part);
    }
    hang_up(&a);
  }
  if (ok > 0) ok = MoveFileExW(part, to, MOVEFILE_REPLACE_EXISTING) ? 1 : 0;
  free(part);
  return ok > 0;
}
