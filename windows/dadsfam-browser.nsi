; This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
; distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
;
; DadsFam Browser for Windows 10 and 11 - installer. packaging/build-windows.sh makes it.
; Installs for the signed-in person only, so it never asks for an administrator password.
;   DadsFam-Browser-Setup-VERSION.exe /S     without any window (for many computers at once)
; The engine itself isn't in here: "DadsFam Browser.exe --setup" fetches it from Mozilla and checks Mozilla's signature.

Unicode true
Target amd64-unicode
SetCompressor /SOLID lzma
SetCompressorDictSize 32
ManifestDPIAware true
ManifestSupportedOS Win10
RequestExecutionLevel user

!define APPNAME "DadsFam Browser"
!define EXE "DadsFam Browser.exe"
!define UNINSTALLER "Uninstall DadsFam Browser.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\DadsFamBrowser"
!define CLIENT_KEY "Software\Clients\StartMenuInternet\DadsFamBrowser"
!define PAGE_ID "DadsFamBrowserHTML"
!define LINK_ID "DadsFamBrowserURL"

Name "${APPNAME}"
Caption "${APPNAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\${APPNAME}"
BrandingText "${APPNAME} ${VERSION}"
ShowInstDetails nevershow
ShowUninstDetails nevershow

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "FileDescription" "${APPNAME} installer"
VIAddVersionKey "CompanyName" "DadsFam"
VIAddVersionKey "LegalCopyright" "DadsFam. Mozilla Public License 2.0"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"
!include "x64.nsh"

Var Before          ; the version that was here, "" on a first install
Var Ready           ; 0 = the engine is in place

!define MUI_ICON "${PICTURES}\app.ico"
!define MUI_UNICON "${PICTURES}\app.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${PICTURES}\welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${PICTURES}\welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${PICTURES}\header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "${PICTURES}\header.bmp"
!define MUI_ABORTWARNING
!define MUI_ABORTWARNING_TEXT "Stop installing ${APPNAME}?"

!define MUI_WELCOMEPAGE_TITLE "$(WelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW WelcomeShow
!insertmacro MUI_PAGE_WELCOME
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Ready"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT "${APPNAME} is on this computer."
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "$(FinishTitle)"
!define MUI_FINISHPAGE_TEXT "$(FinishText)"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open ${APPNAME} now"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenBrowser
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Choose it as my main browser"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION MainBrowser
!insertmacro MUI_PAGE_FINISH

!define MUI_WELCOMEPAGE_TITLE "Remove ${APPNAME}"
!define MUI_WELCOMEPAGE_TEXT "This takes ${APPNAME} off this computer.$\r$\n$\r$\nYou are asked in a moment whether your bookmarks, passwords and history should stay for later or go as well.$\r$\n$\r$\nPress Remove to go on."
!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.WelcomeShow
!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "${APPNAME} is removed"
!define MUI_FINISHPAGE_TEXT "Thank you for trying it. You can install it again at any time."
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"
LangString WelcomeTitle ${LANG_ENGLISH} "$1"
LangString WelcomeText ${LANG_ENGLISH} "$2"
LangString FinishTitle ${LANG_ENGLISH} "$3"
LangString FinishText ${LANG_ENGLISH} "$4"

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONINFORMATION "${APPNAME} needs a 64-bit version of Windows 10 or 11." /SD IDOK
    SetErrorLevel 3
    Abort
  ${EndIf}
  ReadRegStr $Before HKCU "${UNINST_KEY}" "DisplayVersion"
  StrCpy $Ready 1
  ${If} $Before == ""
    StrCpy $1 "Welcome to ${APPNAME}"
    StrCpy $2 "Fast, private and secure browsing, with the DadsFam Shield built in.$\r$\n$\r$\nIt is installed for your Windows account only and doesn't need an administrator password. Your other browsers stay as they are.$\r$\n$\r$\nThe engine (about 100 MB) comes straight from Mozilla, and Mozilla's signature is checked before it is used.$\r$\n$\r$\nPress Install to start."
  ${Else}
    StrCpy $1 "${APPNAME} ${VERSION}"
    StrCpy $2 "You have version $Before. This puts version ${VERSION} in its place.$\r$\n$\r$\nYour bookmarks, passwords, history, tabs and settings stay exactly as they are.$\r$\n$\r$\nYou can leave the browser open: the new version is there the next time you open it.$\r$\n$\r$\nPress Install to start."
  ${EndIf}
FunctionEnd

Function WelcomeShow
  ; the first page's button installs straight away
  GetDlgItem $0 $HWNDPARENT 1
  SendMessage $0 ${WM_SETTEXT} 0 "STR:&Install"
FunctionEnd
Function un.WelcomeShow
  GetDlgItem $0 $HWNDPARENT 1
  SendMessage $0 ${WM_SETTEXT} 0 "STR:&Remove"
FunctionEnd

Function OpenBrowser
  Exec '"$INSTDIR\${EXE}"'
FunctionEnd
Function MainBrowser
  Exec '"$INSTDIR\${EXE}" --make-default'
FunctionEnd

Section "Install"
  SetShellVarContext current
  SetDetailsPrint textonly
  DetailPrint "Copying ${APPNAME}…"
  SetDetailsPrint none

  ; an engine update that runs now stops first, and keeps what it has downloaded
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "${STAGE}\${EXE}"
  ExecWait '"$PLUGINSDIR\${EXE}" --stop'

  ; a program that runs can't be replaced, but it can be put aside. The updater clears it away later.
  SetOutPath "$INSTDIR"
  ${If} ${FileExists} "$INSTDIR\${EXE}"
    Delete "$INSTDIR\${EXE}"
    ${If} ${FileExists} "$INSTDIR\${EXE}"
      System::Call 'kernel32::GetTickCount()i.r0'
      Rename "$INSTDIR\${EXE}" "$INSTDIR\old-launcher-$0.exe"
    ${EndIf}
  ${EndIf}
  RMDir /r "$INSTDIR\layer"
  File "${STAGE}\${EXE}"
  File "${STAGE}\LICENSE.txt"
  SetOutPath "$INSTDIR\layer"
  File /r "${STAGE}\layer\*.*"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\${UNINSTALLER}"

  ; Settings > Apps > Installed apps, where it can be removed
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "DadsFam"
  WriteRegStr HKCU "${UNINST_KEY}" "URLInfoAbout" "https://www.dadsfam.co.za"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\${UNINSTALLER}"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\${UNINSTALLER}" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" 400000

  ; what Windows needs to offer it as a browser. It doesn't change which one people use; they choose that themselves.
  !macro Kind ID WORDS
    WriteRegStr HKCU "Software\Classes\${ID}" "" "${WORDS}"
    WriteRegStr HKCU "Software\Classes\${ID}\Application" "ApplicationName" "${APPNAME}"
    WriteRegStr HKCU "Software\Classes\${ID}\Application" "ApplicationDescription" "Fast, private and secure web browser by DadsFam."
    WriteRegStr HKCU "Software\Classes\${ID}\Application" "ApplicationIcon" "$INSTDIR\${EXE},0"
    WriteRegStr HKCU "Software\Classes\${ID}\Application" "ApplicationCompany" "DadsFam"
    WriteRegStr HKCU "Software\Classes\${ID}\Application" "AppUserModelID" "DadsFam.Browser"
    WriteRegStr HKCU "Software\Classes\${ID}\DefaultIcon" "" "$INSTDIR\${EXE},1"
    WriteRegStr HKCU "Software\Classes\${ID}\shell\open\command" "" '"$INSTDIR\${EXE}" -osint -url "%1"'
  !macroend
  !insertmacro Kind "${PAGE_ID}" "DadsFam Browser web page"
  !insertmacro Kind "${LINK_ID}" "DadsFam Browser web link"
  WriteRegStr HKCU "Software\Classes\${LINK_ID}" "URL Protocol" ""
  WriteRegStr HKCU "Software\Classes\Applications\${EXE}\shell\open\command" "" '"$INSTDIR\${EXE}" -osint -url "%1"'
  WriteRegStr HKCU "${CLIENT_KEY}" "" "${APPNAME}"
  WriteRegStr HKCU "${CLIENT_KEY}\DefaultIcon" "" "$INSTDIR\${EXE},0"
  WriteRegStr HKCU "${CLIENT_KEY}\shell\open\command" "" '"$INSTDIR\${EXE}"'
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities" "ApplicationName" "${APPNAME}"
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities" "ApplicationDescription" "Fast, private and secure web browser by DadsFam."
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities" "ApplicationIcon" "$INSTDIR\${EXE},0"
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities\StartMenu" "StartMenuInternet" "DadsFamBrowser"
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities\URLAssociations" "http" "${LINK_ID}"
  WriteRegStr HKCU "${CLIENT_KEY}\Capabilities\URLAssociations" "https" "${LINK_ID}"
  !macro Opens TYPE
    WriteRegStr HKCU "${CLIENT_KEY}\Capabilities\FileAssociations" "${TYPE}" "${PAGE_ID}"
    WriteRegStr HKCU "Software\Classes\${TYPE}\OpenWithProgids" "${PAGE_ID}" ""
  !macroend
  !insertmacro Opens ".htm"
  !insertmacro Opens ".html"
  !insertmacro Opens ".xhtml"
  !insertmacro Opens ".pdf"
  !insertmacro Opens ".svg"
  WriteRegStr HKCU "Software\RegisteredApplications" "${APPNAME}" "${CLIENT_KEY}\Capabilities"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\App Paths\${EXE}" "" "$INSTDIR\${EXE}"

  ; the shortcuts, and the engine. On the desktop only the first time, or where it still is.
  StrCpy $5 ""
  ${If} $Before == ""
  ${OrIf} ${FileExists} "$DESKTOP\${APPNAME}.lnk"
    StrCpy $5 " --desktop"
  ${EndIf}
  ${If} ${Silent}
    StrCpy $5 "$5 --quiet"
  ${EndIf}
  SetDetailsPrint textonly
  ${If} $Before == ""
    DetailPrint "Getting the engine from Mozilla…"
  ${Else}
    DetailPrint "Putting the new version on your browser…"
  ${EndIf}
  SetDetailsPrint none
  ; the browser's own window shows how far it is, in the place of this one
  ${IfNot} ${Silent}
    ShowWindow $HWNDPARENT ${SW_HIDE}
  ${EndIf}
  ExecWait '"$INSTDIR\${EXE}" --setup$5' $Ready
  ${IfNot} ${Silent}
    ShowWindow $HWNDPARENT ${SW_SHOW}
    BringToFront
  ${EndIf}
  ${If} $Ready == 0
    StrCpy $3 "${APPNAME} is ready"
    ${If} $Before == ""
      StrCpy $4 "You'll find it in the Start menu and on your desktop."
    ${Else}
      StrCpy $4 "Everything of yours is still there. If the browser was open, close it and open it again to see the new version."
    ${EndIf}
  ${Else}
    SetErrorLevel 2
    StrCpy $3 "Almost there"
    StrCpy $4 "${APPNAME} is installed, but its engine isn't here yet. Open the browser when the internet is on: it goes on where it stopped."
  ${EndIf}
SectionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Section "Uninstall"
  SetShellVarContext current
  SetDetailsPrint textonly
  DetailPrint "Removing ${APPNAME}…"
  SetDetailsPrint none
  ; only ever remove our own folder
  ${IfNot} ${FileExists} "$INSTDIR\${EXE}"
    SetErrorLevel 2
    Abort
  ${EndIf}
  again:
  ExecWait '"$INSTDIR\${EXE}" --close' $0
  ${If} $0 != 0
    MessageBox MB_RETRYCANCEL|MB_ICONINFORMATION "${APPNAME} is still open. Close its windows, then press Retry." /SD IDCANCEL IDRETRY again
    SetErrorLevel 2
    Abort
  ${EndIf}
  ExecWait '"$INSTDIR\${EXE}" --stop'
  ExecWait '"$INSTDIR\${EXE}" --forget'

  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete your bookmarks, saved passwords, history and settings from this computer?$\r$\n$\r$\nNo keeps them, so that they are there if you install ${APPNAME} again.$\r$\nYes deletes them for good." /SD IDNO IDNO keep
    RMDir /r "$LOCALAPPDATA\${APPNAME}\Profile"
  keep:
  RMDir /r "$LOCALAPPDATA\${APPNAME}\download"
  Delete "$LOCALAPPDATA\${APPNAME}\update.log"
  Delete "$LOCALAPPDATA\${APPNAME}\last-update-check"
  RMDir "$LOCALAPPDATA\${APPNAME}"

  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\Make DadsFam Browser my default browser.lnk"
  Delete "$SMPROGRAMS\${APPNAME} Private Browsing.lnk"
  Delete "$DESKTOP\${APPNAME}.lnk"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\Classes\${PAGE_ID}"
  DeleteRegKey HKCU "Software\Classes\${LINK_ID}"
  DeleteRegKey HKCU "Software\Classes\Applications\${EXE}"
  DeleteRegKey HKCU "Software\Classes\AppUserModelId\DadsFam.Browser"
  !macro OpensNoMore TYPE
    DeleteRegValue HKCU "Software\Classes\${TYPE}\OpenWithProgids" "${PAGE_ID}"
  !macroend
  !insertmacro OpensNoMore ".htm"
  !insertmacro OpensNoMore ".html"
  !insertmacro OpensNoMore ".xhtml"
  !insertmacro OpensNoMore ".pdf"
  !insertmacro OpensNoMore ".svg"
  DeleteRegKey HKCU "${CLIENT_KEY}"
  DeleteRegValue HKCU "Software\RegisteredApplications" "${APPNAME}"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\App Paths\${EXE}"

  RMDir /r "$INSTDIR\engines"
  RMDir /r "$INSTDIR\engine"
  RMDir /r "$INSTDIR\layer"
  Delete "$INSTDIR\current"
  Delete "$INSTDIR\status"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\old-launcher*.exe"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\${UNINSTALLER}"
  RMDir "$INSTDIR"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
