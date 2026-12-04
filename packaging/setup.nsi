Unicode true
RequestExecutionLevel user
SetCompressor /FINAL zlib
!include "MUI2.nsh"
!include "LogicLib.nsh"
OutFile "${OUTPUT}"
!ifdef MAMBO
Name "EasyManbo 曼波本地语音"
InstallDir "$LOCALAPPDATA\EasyManbo\Mambo"
!else
Name "EasyManbo 本地语音（预览版）"
InstallDir "$LOCALAPPDATA\EasyManbo\Preview"
!endif
ShowInstDetails nevershow
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!ifdef STUDIO
!define MUI_FINISHPAGE_RUN "$INSTDIR\EasyManboStudio.exe"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Open EasyManbo installation folder"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!else
!define MUI_FINISHPAGE_RUN "$INSTDIR\EasyManbo.exe"
!endif
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

Section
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
SectionEnd

Section "Uninstall"
    !include "${OWNED}"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
