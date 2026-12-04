Unicode true
RequestExecutionLevel user
SetCompressor /FINAL zlib
!include "MUI2.nsh"
!include "LogicLib.nsh"
!define VERSION "0.1.0"
!define MUI_ICON "..\studio\icons\manbolize.ico"
!define MUI_UNICON "${MUI_ICON}"
!define MUI_WELCOMEFINISHPAGE_BITMAP "manbolize-wizard.bmp"
OutFile "${OUTPUT}"
!ifdef MAMBO
!define PRODUCT "Manbolize（曼波话）"
!define EDITION "Mambo"
!define SHORTCUTS "Manbolize"
InstallDir "$LOCALAPPDATA\Manbolize\Mambo"
!else
!define PRODUCT "Manbolize（曼波话预览版）"
!define EDITION "Preview"
!define SHORTCUTS "Manbolize Preview"
InstallDir "$LOCALAPPDATA\Manbolize\Preview"
!endif
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Manbolize-${EDITION}"
Name "${PRODUCT}"
BrandingText "Manbolize"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName" "Manbolize"
VIAddVersionKey /LANG=1033 "FileDescription" "Manbolize Setup"
VIAddVersionKey /LANG=1033 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "CompanyName" "Manbolize"
VIAddVersionKey /LANG=1033 "LegalCopyright" ""
ShowInstDetails nevershow
!define MUI_WELCOMEPAGE_TITLE "$(WelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!ifdef STUDIO
!define MUI_FINISHPAGE_RUN "$INSTDIR\ManbolizeStudio.exe"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(OpenInstallFolder)"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!else
!define MUI_FINISHPAGE_RUN "$INSTDIR\Manbolize.exe"
!endif
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"
LangString WelcomeTitle ${LANG_SIMPCHINESE} "安装曼波话"
LangString WelcomeTitle ${LANG_ENGLISH} "Install Manbolize"
LangString WelcomeText ${LANG_SIMPCHINESE} "此向导将安装曼波话及离线语音合成所需的文件。$\r$\n$\r$\n点击「下一步」选择安装位置。"
LangString WelcomeText ${LANG_ENGLISH} "Setup installs Manbolize and the files it needs for offline speech synthesis.$\r$\n$\r$\nClick Next to choose an installation folder."
LangString OpenInstallFolder ${LANG_SIMPCHINESE} "打开曼波话安装文件夹"
LangString OpenInstallFolder ${LANG_ENGLISH} "Open Manbolize installation folder"

Section
    SetShellVarContext current
    ; Install into an empty directory. Preserve previous versions and user exports.
    FindFirst $0 $1 "$INSTDIR\*"
    scan:
        StrCmp $1 "" empty
        StrCmp $1 "." next
        StrCmp $1 ".." next
        FindClose $0
        MessageBox MB_ICONSTOP|MB_OK "请选择一个空目录，原有文件将保留。 / Choose an empty installation directory." /SD IDOK
        SetErrorLevel 2
        Abort
    next:
        FindNext $0 $1
        Goto scan
    empty:
        FindClose $0
    SetOutPath "$INSTDIR"
    File /r "${PACKAGE}\*"
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    CreateDirectory "$SMPROGRAMS\${SHORTCUTS}"
    CreateShortCut "$SMPROGRAMS\${SHORTCUTS}\Manbolize.lnk" "$INSTDIR\Manbolize.exe" "" "$INSTDIR\Manbolize.exe" 0
!ifdef STUDIO
    CreateShortCut "$SMPROGRAMS\${SHORTCUTS}\Manbolize Studio.lnk" "$INSTDIR\ManbolizeStudio.exe" "" "$INSTDIR\ManbolizeStudio.exe" 0
!else
    Delete "$SMPROGRAMS\${SHORTCUTS}\Manbolize Studio.lnk"
!endif
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${PRODUCT}"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "Manbolize"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\Manbolize.exe,0"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    ; A later installation of this edition may own the registered entries.
    ReadRegStr $0 HKCU "${UNINSTALL_KEY}" "InstallLocation"
    ${If} $0 == "$INSTDIR"
        Delete "$SMPROGRAMS\${SHORTCUTS}\Manbolize.lnk"
        Delete "$SMPROGRAMS\${SHORTCUTS}\Manbolize Studio.lnk"
        RMDir "$SMPROGRAMS\${SHORTCUTS}"
        DeleteRegKey HKCU "${UNINSTALL_KEY}"
    ${EndIf}
    !include "${OWNED}"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
