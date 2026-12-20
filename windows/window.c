/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "win.h"
#include "window.h"
#include "update.h"
#include "../src/os.h"
#include <commctrl.h>
#include <dwmapi.h>
#include <math.h>
#include <shobjidl.h>
#include <stdlib.h>

enum { WIDE = 460, HIGH = 300, ID_AGAIN = 1, ID_CLOSE = 2, WM_STEP = WM_APP + 1, WM_DONE };

typedef struct { COLORREF ground, text, muted, track, line, soft, accent_text; } Colours;
static const Colours LIGHT = { RGB(0xf6, 0xf9, 0xff), RGB(0x14, 0x21, 0x3d), RGB(0x52, 0x61, 0x7f), RGB(0xdb, 0xe5, 0xf8), RGB(0xc4, 0xd2, 0xec), RGB(0xe2, 0xec, 0xfd), RGB(0x15, 0x53, 0xbb) };
static const Colours DARK = { RGB(0x10, 0x1b, 0x38), RGB(0xe9, 0xef, 0xfc), RGB(0xa6, 0xb6, 0xd8), RGB(0x24, 0x36, 0x66), RGB(0x34, 0x49, 0x80), RGB(0x1d, 0x2f, 0x5c), RGB(0x9c, 0xc5, 0xff) };
#define BLUE_A RGB(0x1f, 0x63, 0xe0)
#define BLUE_B RGB(0x0a, 0x8f, 0xd0)

static struct {
  HWND window, again, close;
  UINT dpi;
  HFONT big, normal, small_one;
  Colours c;
  const wchar_t *heading, *only_text;      /* only_text: no work, just something to say */
  int (*job)(void);
  HANDLE thread;
  Progress p;
  CRITICAL_SECTION lock;
  int result, over;
  ITaskbarList3 *bar;
} me;

static int px(double v) { return (int)(v * me.dpi / 96 + .5); }

static int dark_windows(void) {
  DWORD light = 1, n = sizeof light;
  RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", L"AppsUseLightTheme", RRF_RT_REG_DWORD, NULL, &light, &n);
  return !light;
}

/* ---------------------------------------------------- drawing ---------------------------------------------------- */

typedef struct { HDC dc; HBITMAP bmp, was; uint32_t *px; int w, h; } Canvas;

static int canvas(Canvas *c, HDC like, int w, int h) {
  BITMAPINFO b = { .bmiHeader = { .biSize = sizeof b.bmiHeader, .biWidth = w, .biHeight = -h, .biPlanes = 1, .biBitCount = 32 } };
  c->w = w;
  c->h = h;
  c->dc = CreateCompatibleDC(like);
  c->bmp = CreateDIBSection(c->dc, &b, DIB_RGB_COLORS, (void **)&c->px, NULL, 0);
  if (!c->bmp) { DeleteDC(c->dc); return 0; }
  c->was = SelectObject(c->dc, c->bmp);
  SetBkMode(c->dc, TRANSPARENT);
  return 1;
}
static void canvas_free(Canvas *c) { SelectObject(c->dc, c->was); DeleteObject(c->bmp); DeleteDC(c->dc); }

static double mix(double a, double b, double t) { return a + (b - a) * t; }

/* A rounded box with smooth edges, from one colour on the left to another on the right. */
static void slab(Canvas *c, double x, double y, double w, double h, double r, COLORREF a, COLORREF b) {
  GdiFlush();
  if (r > h / 2) r = h / 2;
  if (r > w / 2) r = w / 2;
  for (int j = (int)y - 1; j < y + h + 1; j++) {
    if (j < 0 || j >= c->h) continue;
    for (int i = (int)x - 1; i < x + w + 1; i++) {
      double qx, qy, d, cover, t;
      uint32_t under;
      if (i < 0 || i >= c->w) continue;
      qx = fabs(i + .5 - x - w / 2) - w / 2 + r;
      qy = fabs(j + .5 - y - h / 2) - h / 2 + r;
      d = hypot(qx > 0 ? qx : 0, qy > 0 ? qy : 0) + (qx > qy ? (qx < 0 ? qx : 0) : (qy < 0 ? qy : 0)) - r;
      cover = .5 - d;
      if (cover <= 0) continue;
      if (cover > 1) cover = 1;
      t = w > 0 ? (i + .5 - x) / w : 0;
      under = c->px[j * c->w + i];
      c->px[j * c->w + i] =
        (uint32_t)(mix(under >> 16 & 255, mix(GetRValue(a), GetRValue(b), t), cover) + .5) << 16 |
        (uint32_t)(mix(under >> 8 & 255, mix(GetGValue(a), GetGValue(b), t), cover) + .5) << 8 |
        (uint32_t)(mix(under & 255, mix(GetBValue(a), GetBValue(b), t), cover) + .5);
    }
  }
}

static int words(Canvas *c, HFONT f, COLORREF colour, const wchar_t *s, double x, double y, double w, double h, UINT how) {
  RECT r = { px(x), px(y), px(x + w), px(y + h) };
  HFONT was = SelectObject(c->dc, f);
  int high;
  SetTextColor(c->dc, colour);
  high = DrawTextW(c->dc, s, -1, &r, how | DT_NOPREFIX);
  SelectObject(c->dc, was);
  return high;
}

static const wchar_t *step_words(const Progress *p) {
  if (!wcscmp(p->step, L"downloading")) return L"Fetching the secure engine from Mozilla. This happens once.";
  if (!wcscmp(p->step, L"looking")) return L"Looking for the newest version\x2026";
  if (!wcscmp(p->step, L"unpacking")) return L"Unpacking\x2026";
  return L"Nearly there: checking that everything works\x2026";
}

static void draw(HDC to) {
  Canvas c;
  RECT all;
  Progress p;
  int bad, right;
  HICON logo = NULL;
  EnterCriticalSection(&me.lock);
  p = me.p;
  LeaveCriticalSection(&me.lock);
  bad = me.only_text || (me.over && !me.result);
  GetClientRect(me.window, &all);
  if (!canvas(&c, to, all.right, all.bottom)) return;
  slab(&c, -4, -4, all.right + 8, all.bottom + 8, 0, me.c.ground, me.c.ground);
  if (SUCCEEDED(LoadIconWithScaleDown(GetModuleHandleW(NULL), MAKEINTRESOURCEW(1), px(64), px(64), &logo))) {
    DrawIconEx(c.dc, (all.right - px(64)) / 2, px(30), logo, px(64), px(64), 0, NULL, DI_NORMAL);
    DestroyIcon(logo);
  }
  words(&c, me.big, me.c.text, bad && !me.only_text ? L"That didn\x2019t work yet" : me.heading, 24, 108, WIDE - 48, 32, DT_CENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
  if (bad) {
    words(&c, me.normal, me.c.muted, me.only_text ? me.only_text : p.message, 36, 146, WIDE - 72, 76, DT_CENTER | DT_WORDBREAK | DT_END_ELLIPSIS);
  } else {
    double full = WIDE - 96, share = p.percent < 2 ? 2 : p.percent > 100 ? 100 : p.percent;
    words(&c, me.normal, me.c.muted, step_words(&p), 24, 144, WIDE - 48, 24, DT_CENTER | DT_SINGLELINE);
    slab(&c, px(48), px(186), px(full), px(10), px(5), me.c.track, me.c.track);
    slab(&c, px(48), px(186), px(full * share / 100), px(10), px(5), BLUE_A, BLUE_B);
    if (!wcscmp(p.step, L"downloading") && p.total) {
      wchar_t *got = wfmt(L"%u of %u MB", (unsigned)(p.got >> 20), (unsigned)(p.total >> 20));
      words(&c, me.small_one, me.c.muted, got, 48, 203, 200, 20, DT_LEFT | DT_SINGLELINE);
      free(got);
    }
    right = p.percent > 100 ? 100 : p.percent;
    if (right > 0) {
      wchar_t *percent = wfmt(L"%d%%", right);
      words(&c, me.small_one, me.c.muted, percent, WIDE - 148, 203, 100, 20, DT_RIGHT | DT_SINGLELINE);
      free(percent);
    }
    words(&c, me.small_one, me.c.muted, L"Every part is checked for Mozilla\x2019s signature before it is used.", 24, 256, WIDE - 48, 20, DT_CENTER | DT_SINGLELINE);
  }
  BitBlt(to, 0, 0, c.w, c.h, c.dc, 0, 0, SRCCOPY);
  canvas_free(&c);
}

static void draw_button(const DRAWITEMSTRUCT *d) {
  int w = d->rcItem.right, h = d->rcItem.bottom, first = d->CtlID == ID_AGAIN || me.only_text, down = d->itemState & ODS_SELECTED;
  wchar_t text[64];
  Canvas c;
  RECT r = d->rcItem;
  HFONT was;
  if (!canvas(&c, d->hDC, w, h)) return;
  slab(&c, -4, -4, w + 8, h + 8, 0, me.c.ground, me.c.ground);
  if ((d->itemState & ODS_FOCUS) && !(d->itemState & ODS_NOFOCUSRECT)) {
    slab(&c, 0, 0, w, h, h / 2., me.c.accent_text, me.c.accent_text);
    slab(&c, px(2), px(2), w - 2 * px(2), h - 2 * px(2), h / 2., me.c.ground, me.c.ground);
  }
  if (first) slab(&c, px(3), px(3), w - 2 * px(3), h - 2 * px(3), h / 2., down ? RGB(0x18, 0x57, 0xca) : BLUE_A, down ? RGB(0x08, 0x66, 0x9f) : RGB(0x0a, 0x74, 0xb5));
  else slab(&c, px(3), px(3), w - 2 * px(3), h - 2 * px(3), h / 2., down ? me.c.line : me.c.soft, down ? me.c.line : me.c.soft);
  GetWindowTextW(d->hwndItem, text, 64);
  was = SelectObject(c.dc, me.normal);
  SetTextColor(c.dc, first ? RGB(255, 255, 255) : me.c.accent_text);
  DrawTextW(c.dc, text, -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
  SelectObject(c.dc, was);
  BitBlt(d->hDC, 0, 0, w, h, c.dc, 0, 0, SRCCOPY);
  canvas_free(&c);
}

/* ---------------------------------------------------- the window ---------------------------------------------------- */

static HFONT font(double size, int weight) {
  return CreateFontW(-px(size), 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
}

static void arrange(void) {
  int both = !me.only_text, w = px(128), h = px(42), y = px(236), gap = px(10), total = both ? 2 * w + gap : w, x = (px(WIDE) - total) / 2;
  int bad = me.only_text || (me.over && !me.result);
  if (me.big) { DeleteObject(me.big); DeleteObject(me.normal); DeleteObject(me.small_one); }
  me.big = font(21, 600);
  me.normal = font(14.5, 400);
  me.small_one = font(12.5, 400);
  SetWindowPos(me.again, NULL, x, y, w, h, SWP_NOZORDER | (bad && both ? SWP_SHOWWINDOW : SWP_HIDEWINDOW));
  SetWindowPos(me.close, NULL, both ? x + w + gap : x, y, w, h, SWP_NOZORDER | (bad ? SWP_SHOWWINDOW : SWP_HIDEWINDOW));
  InvalidateRect(me.window, NULL, FALSE);
}

static void told(const Progress *p) {                 /* from the thread that works */
  EnterCriticalSection(&me.lock);
  me.p = *p;
  LeaveCriticalSection(&me.lock);
  PostMessageW(me.window, WM_STEP, 0, 0);
}

static DWORD WINAPI worker(void *unused) {
  int ok;
  (void)unused;
  CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
  ok = me.job();
  CoUninitialize();
  PostMessageW(me.window, WM_DONE, ok, 0);
  return 0;
}
static void begin(void) {
  me.over = me.result = 0;
  me.p = (Progress){ .step = L"looking" };
  update_stop = 0;
  arrange();
  if (me.thread) CloseHandle(me.thread);
  me.thread = CreateThread(NULL, 0, worker, NULL, 0, NULL);
}

static LRESULT CALLBACK handle(HWND w, UINT m, WPARAM a, LPARAM b) {
  switch (m) {
  case WM_PAINT: {
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(w, &ps);
    draw(dc);
    EndPaint(w, &ps);
    return 0;
  }
  case WM_ERASEBKGND: return 1;
  case WM_DRAWITEM: draw_button((const DRAWITEMSTRUCT *)b); return TRUE;
  case WM_DPICHANGED: {
    const RECT *r = (const RECT *)b;
    me.dpi = HIWORD(a);
    SetWindowPos(w, NULL, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
    arrange();
    return 0;
  }
  case WM_STEP: {
    int percent;
    wchar_t *title;
    EnterCriticalSection(&me.lock);
    percent = me.p.percent;
    LeaveCriticalSection(&me.lock);
    title = percent > 0 ? wfmt(L"%d%% \x2013 " APP_NAME, percent) : wfmt(APP_NAME);
    SetWindowTextW(w, title);
    free(title);
    if (me.bar) ITaskbarList3_SetProgressValue(me.bar, w, percent < 1 ? 1 : percent, 100);
    InvalidateRect(w, NULL, FALSE);
    return 0;
  }
  case WM_DONE:
    me.over = 1;
    me.result = (int)a;
    if (me.result || update_stop) { DestroyWindow(w); return 0; }
    SetWindowTextW(w, APP_NAME);
    if (me.bar) ITaskbarList3_SetProgressState(me.bar, w, TBPF_ERROR);
    arrange();
    SetFocus(me.again);
    return 0;
  case WM_COMMAND:
    if (LOWORD(a) == ID_AGAIN && me.over && !me.only_text) { if (me.bar) ITaskbarList3_SetProgressState(me.bar, w, TBPF_NORMAL); begin(); }
    else if (LOWORD(a) == ID_CLOSE || LOWORD(a) == ID_AGAIN) SendMessageW(w, WM_CLOSE, 0, 0);
    return 0;
  case WM_CLOSE:
    if (!me.only_text && !me.over) {                  /* what was downloaded so far is kept */
      update_stop = 1;
      ShowWindow(w, SW_HIDE);
      return 0;
    }
    DestroyWindow(w);
    return 0;
  case WM_DESTROY: PostQuitMessage(0); return 0;
  }
  return DefWindowProcW(w, m, a, b);
}

static int show(void) {
  static int known;
  HINSTANCE us = GetModuleHandleW(NULL);
  MONITORINFO screen = { .cbSize = sizeof screen };
  BOOL dark = dark_windows();
  RECT r = { 0, 0, 0, 0 };
  DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
  MSG m;
  if (!known) {
    INITCOMMONCONTROLSEX c = { sizeof c, ICC_STANDARD_CLASSES };
    WNDCLASSEXW k = { .cbSize = sizeof k, .lpfnWndProc = handle, .hInstance = us, .hCursor = LoadCursorW(NULL, IDC_ARROW),
                      .hIcon = LoadIconW(us, MAKEINTRESOURCEW(1)), .lpszClassName = L"DadsFamBrowserWindow" };
    InitCommonControlsEx(&c);
    RegisterClassExW(&k);
    InitializeCriticalSection(&me.lock);
    known = 1;
  }
  me.c = dark ? DARK : LIGHT;
  me.dpi = 96;
  me.window = CreateWindowExW(0, L"DadsFamBrowserWindow", APP_NAME, style, CW_USEDEFAULT, CW_USEDEFAULT, WIDE, HIGH, NULL, NULL, us, NULL);
  if (!me.window) return 0;
  me.dpi = GetDpiForWindow(me.window);
  if (!me.dpi) me.dpi = 96;
  me.again = CreateWindowExW(0, L"BUTTON", L"Try again", WS_CHILD | WS_TABSTOP | BS_OWNERDRAW, 0, 0, 1, 1, me.window, (HMENU)ID_AGAIN, us, NULL);
  me.close = CreateWindowExW(0, L"BUTTON", me.only_text ? L"OK" : L"Close", WS_CHILD | WS_TABSTOP | BS_OWNERDRAW, 0, 0, 1, 1, me.window, (HMENU)ID_CLOSE, us, NULL);
  DwmSetWindowAttribute(me.window, 20 /* dark title bar */, &dark, sizeof dark);
  DwmSetWindowAttribute(me.window, 35 /* its colour, Windows 11 */, &me.c.ground, sizeof me.c.ground);
  r.right = px(WIDE);
  r.bottom = px(HIGH);
  AdjustWindowRectExForDpi(&r, style, FALSE, 0, me.dpi);
  GetMonitorInfoW(MonitorFromWindow(me.window, MONITOR_DEFAULTTOPRIMARY), &screen);
  SetWindowPos(me.window, NULL, (screen.rcWork.left + screen.rcWork.right - (r.right - r.left)) / 2,
               (screen.rcWork.top + screen.rcWork.bottom - (r.bottom - r.top)) / 2, r.right - r.left, r.bottom - r.top, SWP_NOZORDER);
  if (SUCCEEDED(CoCreateInstance(&CLSID_TaskbarList, NULL, CLSCTX_INPROC_SERVER, &IID_ITaskbarList3, (void **)&me.bar))) ITaskbarList3_HrInit(me.bar);
  if (me.job) { update_progress = told; begin(); } else arrange();
  ShowWindow(me.window, SW_SHOWNORMAL);
  SetForegroundWindow(me.window);
  if (me.only_text) SetFocus(me.close);
  while (GetMessageW(&m, NULL, 0, 0) > 0)
    if (!IsDialogMessageW(me.window, &m)) { TranslateMessage(&m); DispatchMessageW(&m); }
  update_progress = NULL;
  if (me.thread) { WaitForSingleObject(me.thread, 15000); CloseHandle(me.thread); me.thread = NULL; }
  if (me.bar) { ITaskbarList3_Release(me.bar); me.bar = NULL; }
  return me.result;
}

int window_run(const wchar_t *heading, int (*job)(void)) {
  me.heading = heading;
  me.only_text = NULL;
  me.job = job;
  return show();
}
void window_say(const wchar_t *heading, const wchar_t *text) {
  me.heading = heading;
  me.only_text = text;
  me.job = NULL;
  show();
}
