/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
#include "shell.h"
#include "update.h"
#include "../src/os.h"
#include <shlobj.h>
#include <shobjidl.h>
#include <propsys.h>
#include <shellapi.h>
#include <stdlib.h>

static const PROPERTYKEY KEY_APP_ID = { { 0x9F4C2855, 0x9F79, 0x4B39, { 0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3 } }, 5 };
static const PROPERTYKEY KEY_TITLE = { { 0xF29F85E0, 0x4FF9, 0x1068, { 0xAB, 0x91, 0x08, 0x00, 0x2B, 0x27, 0xB3, 0xD9 } }, 2 };
#define ENGINE_KEYS L"Software\\Mozilla\\Firefox\\"

/* The engine asks this key which taskbar icon its windows belong to; the name of the value is the engine's folder. */
void shell_app_id(const wchar_t *engine) {
  HKEY k;
  if (RegCreateKeyExW(HKEY_CURRENT_USER, ENGINE_KEYS L"TaskBarIDs", 0, NULL, 0, KEY_WRITE, NULL, &k, NULL)) return;
  RegSetValueExW(k, engine, 0, REG_SZ, (const BYTE *)APP_ID, sizeof APP_ID);
  RegCloseKey(k);
}

/* The engine keeps a few notes under its own name, each starting with the folder it runs from. Only ours are touched: a real
 * Firefox on this computer keeps its own. */
void shell_forget_engine(const wchar_t *folder) {
  static const wchar_t *const keys[] = { L"TaskBarIDs", L"Launcher", L"PreXULSkeletonUISettings", L"DllPrefetchExperiment",
                                         L"Default Browser Agent", L"Installer" };
  size_t n = wcslen(folder);
  for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) {
    wchar_t *path = wfmt(ENGINE_KEYS L"%ls", keys[i]), name[2048];
    HKEY k;
    if (!RegOpenKeyExW(HKEY_CURRENT_USER, path, 0, KEY_READ | KEY_WRITE, &k)) {
      DWORD len = 2048, values = 1, subs = 1;
      for (DWORD at_value = 0; !RegEnumValueW(k, at_value, name, &len, NULL, NULL, NULL, NULL); len = 2048) {
        if (!_wcsnicmp(name, folder, n) && (!name[n] || name[n] == L'\\' || name[n] == L'|') && !RegDeleteValueW(k, name)) continue;
        at_value++;
      }
      RegQueryInfoKeyW(k, NULL, NULL, NULL, &subs, NULL, NULL, &values, NULL, NULL, NULL, NULL);
      RegCloseKey(k);
      if (!values && !subs) RegDeleteKeyW(HKEY_CURRENT_USER, path);
    }
    free(path);
  }
}

static int set_text(IShellLinkW *link, const PROPERTYKEY *key, const wchar_t *text) {
  IPropertyStore *store;
  PROPVARIANT v;
  int ok = 0;
  if (FAILED(IShellLinkW_QueryInterface(link, &IID_IPropertyStore, (void **)&store))) return 0;
  PropVariantInit(&v);
  v.vt = VT_LPWSTR;
  v.pwszVal = CoTaskMemAlloc((wcslen(text) + 1) * sizeof *text);
  if (v.pwszVal) {
    wcscpy(v.pwszVal, text);
    ok = SUCCEEDED(IPropertyStore_SetValue(store, key, &v)) && SUCCEEDED(IPropertyStore_Commit(store));
  }
  PropVariantClear(&v);
  IPropertyStore_Release(store);
  return ok;
}

static IShellLinkW *link_to_us(const wchar_t *args, const wchar_t *words, int icon) {
  IShellLinkW *link;
  if (FAILED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&link))) return NULL;
  IShellLinkW_SetPath(link, at.exe);
  IShellLinkW_SetWorkingDirectory(link, at.app);
  IShellLinkW_SetArguments(link, args);
  IShellLinkW_SetDescription(link, words);
  IShellLinkW_SetIconLocation(link, at.exe, icon);
  return link;
}

static int save(const KNOWNFOLDERID *where, const wchar_t *name, const wchar_t *args, const wchar_t *words) {
  IShellLinkW *link = link_to_us(args, words, 0);
  IPersistFile *file;
  PWSTR folder = NULL;
  int ok = 0;
  if (!link) return 0;
  set_text(link, &KEY_APP_ID, APP_ID);          /* so that a pinned icon and the open window are one and the same */
  if (SUCCEEDED(SHGetKnownFolderPath(where, KF_FLAG_CREATE, NULL, &folder)) &&
      SUCCEEDED(IShellLinkW_QueryInterface(link, &IID_IPersistFile, (void **)&file))) {
    wchar_t *path = wfmt(L"%ls\\%ls.lnk", folder, name);
    ok = SUCCEEDED(IPersistFile_Save(file, path, TRUE));
    free(path);
    IPersistFile_Release(file);
  }
  CoTaskMemFree(folder);
  IShellLinkW_Release(link);
  return ok;
}

#define PRIVATE_LINK APP_NAME L" Private Browsing"
static int is_link(const KNOWNFOLDERID *where, const wchar_t *name) {
  PWSTR folder = NULL;
  int yes = 0;
  if (SUCCEEDED(SHGetKnownFolderPath(where, 0, NULL, &folder))) {
    wchar_t *path = wfmt(L"%ls\\%ls.lnk", folder, name);
    yes = GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES;
    free(path);
  }
  CoTaskMemFree(folder);
  return yes;
}
int shell_shortcuts(int desktop) {
  int ok = save(&FOLDERID_Programs, APP_NAME, L"", L"Fast, private and secure web browser") &
           save(&FOLDERID_Programs, L"Make DadsFam Browser my default browser", L"--make-default", L"Opens Windows Settings so you can pick DadsFam Browser for web links");
  if (desktop) ok &= save(&FOLDERID_Desktop, APP_NAME, L"", L"Fast, private and secure web browser");
  /* Version 1's engine put this one in the Start menu by itself, for a program in a folder that goes away now. */
  if (is_link(&FOLDERID_Programs, PRIVATE_LINK)) ok &= save(&FOLDERID_Programs, PRIVATE_LINK, L"-private-window", L"Open a window that keeps no history");
  return ok;
}

void shell_tasks(void) {
  static const struct { const wchar_t *title, *args, *words; } TASKS[] = {
    { L"New window", L"-browser", L"Open a new window" },
    { L"New private window", L"-private-window", L"Open a window that keeps no history" },
  };
  ICustomDestinationList *list;
  IObjectCollection *all;
  IObjectArray *gone, *array;
  UINT slots;
  if (FAILED(CoCreateInstance(&CLSID_DestinationList, NULL, CLSCTX_INPROC_SERVER, &IID_ICustomDestinationList, (void **)&list))) return;
  ICustomDestinationList_SetAppID(list, APP_ID);
  if (SUCCEEDED(ICustomDestinationList_BeginList(list, &slots, &IID_IObjectArray, (void **)&gone))) {
    if (gone) IObjectArray_Release(gone);
    if (SUCCEEDED(CoCreateInstance(&CLSID_EnumerableObjectCollection, NULL, CLSCTX_INPROC_SERVER, &IID_IObjectCollection, (void **)&all))) {
      for (size_t i = 0; i < sizeof TASKS / sizeof *TASKS; i++) {
        IShellLinkW *link = link_to_us(TASKS[i].args, TASKS[i].words, 0);
        if (!link) continue;
        set_text(link, &KEY_TITLE, TASKS[i].title);
        IObjectCollection_AddObject(all, (IUnknown *)link);
        IShellLinkW_Release(link);
      }
      if (SUCCEEDED(IObjectCollection_QueryInterface(all, &IID_IObjectArray, (void **)&array))) {
        if (SUCCEEDED(ICustomDestinationList_AddUserTasks(list, array))) ICustomDestinationList_CommitList(list);
        IObjectArray_Release(array);
      }
      IObjectCollection_Release(all);
    }
  }
  ICustomDestinationList_Release(list);
}

/* Windows only lets people choose their main browser in its own Settings. This opens them at the right place. */
void shell_make_default(void) {
  if ((INT_PTR)ShellExecuteW(NULL, L"open", L"ms-settings:defaultapps?registeredAppUser=DadsFam%20Browser", NULL, NULL, SW_SHOWNORMAL) <= 32)
    ShellExecuteW(NULL, L"open", L"ms-settings:defaultapps", NULL, NULL, SW_SHOWNORMAL);
}

static BOOL CALLBACK ask_to_close(HWND w, LPARAM ctx) {
  wchar_t class[64] = L"", path[4096], *inside = (wchar_t *)ctx;
  DWORD pid = 0, len = 4096;
  HANDLE p;
  GetClassNameW(w, class, 64);
  if (wcscmp(class, L"MozillaWindowClass") || !IsWindowVisible(w)) return TRUE;
  GetWindowThreadProcessId(w, &pid);
  if (!(p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid))) return TRUE;
  if (QueryFullProcessImageNameW(p, 0, path, &len) && !_wcsnicmp(path, inside, wcslen(inside))) PostMessageW(w, WM_CLOSE, 0, 0);
  CloseHandle(p);
  return TRUE;
}
int shell_close_browser(DWORD most) {
  ULONGLONG start = GetTickCount64();
  wchar_t *inside = wfmt(L"%ls\\engine", at.app);       /* "engines" of this version and "engine" of version 1 */
  int open;
  struct { const wchar_t *a, *b; } places = { at.engines, at.old };
  EnumWindows(ask_to_close, (LPARAM)inside);
  while ((open = folder_in_use(places.a) || folder_in_use(places.b)) && GetTickCount64() - start < most) Sleep(300);
  free(inside);
  return !open;
}
