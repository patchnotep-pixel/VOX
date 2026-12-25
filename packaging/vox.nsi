; 윈도우 설치 프로그램. packaging/windows.sh가 부른다.
Unicode true
SetCompressor /SOLID lzma
!include MUI2.nsh
!include FileFunc.nsh
!include x64.nsh

Name "VOX"
OutFile "${OUT}"
InstallDir "$PROGRAMFILES64\VOX"
RequestExecutionLevel admin
BrandingText "VOX ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "VOX"
VIAddVersionKey FileDescription "VOX Setup"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey LegalCopyright "VOX"

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Open
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\VOX"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Korean"
LangString Wipe ${LANG_ENGLISH} "Also delete your settings, memories and the downloaded AI models?"
LangString Wipe ${LANG_KOREAN} "설정과 기억, 받아 둔 AI 모델까지 모두 지울까요?"
LangString Old ${LANG_ENGLISH} "VOX needs 64-bit Windows 10 or later."
LangString Old ${LANG_KOREAN} "VOX는 64비트 윈도우 10 이상에서 돌아가요."

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "$(Old)" /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

; 설치 프로그램은 관리자 권한이지만 VOX는 보통 사용자로 켜야 한다
Function Open
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\VOX.exe"'
FunctionEnd

Var update

Section
  SetRegView 64
  ; VOX가 스스로 부른 업데이트(/UPDATE)면 VOX가 꺼질 때까지 기다린다. 부른 쪽의 자식을 함께 끄면(/T) 이 프로그램까지 꺼진다
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${If} ${Errors}
    StrCpy $update 0
    nsExec::Exec 'taskkill /IM VOX.exe /T /F'
    Pop $0
  ${Else}
    StrCpy $update 1
    StrCpy $2 0
    ${Do}
      ClearErrors
      FileOpen $1 "$INSTDIR\VOX.exe" a
      ${IfNot} ${Errors}
        FileClose $1
        ${ExitDo}
      ${EndIf}
      Sleep 500
      IntOp $2 $2 + 1
    ${LoopUntil} $2 >= 40
    nsExec::Exec 'taskkill /IM VOX.exe /F'
    Pop $0
  ${EndIf}
  Sleep 600
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\runtime"
  SetOutPath "$INSTDIR"
  File /r "${FILES}\*"

  ; 앱 창을 그리는 WebView2. 윈도우 11과 요즘 윈도우 10에는 이미 있다
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    SetOutPath "$PLUGINSDIR"
    File "${WEBVIEW}"
    ExecWait '"$PLUGINSDIR\MicrosoftEdgeWebview2Setup.exe" /silent /install'
    SetOutPath "$INSTDIR"
  ${EndIf}

  ; 방화벽: 폰이 들어올 두 포트만, 이 프로그램에게만
  nsExec::Exec 'netsh advfirewall firewall delete rule name="VOX"'
  Pop $0
  nsExec::Exec 'netsh advfirewall firewall add rule name="VOX" dir=in action=allow protocol=TCP localport=80,1234 program="$INSTDIR\VOX.exe" enable=yes profile=any'
  Pop $0

  CreateShortCut "$SMPROGRAMS\VOX.lnk" "$INSTDIR\VOX.exe"
  CreateShortCut "$DESKTOP\VOX.lnk" "$INSTDIR\VOX.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKLM "${KEY}" "DisplayName" "VOX"
  WriteRegStr HKLM "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${KEY}" "DisplayIcon" "$INSTDIR\VOX.exe"
  WriteRegStr HKLM "${KEY}" "Publisher" "VOX"
  WriteRegStr HKLM "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM "${KEY}" "EstimatedSize" $0
  ${If} $update == 1
    Call Open
  ${EndIf}
SectionEnd

Section Uninstall
  SetRegView 64
  nsExec::Exec 'taskkill /IM VOX.exe /T /F'
  Pop $0
  Sleep 600
  nsExec::Exec 'netsh advfirewall firewall delete rule name="VOX"'
  Pop $0
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\runtime"
  Delete "$INSTDIR\VOX.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\VOX.lnk"
  Delete "$DESKTOP\VOX.lnk"
  DeleteRegKey HKLM "${KEY}"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "VOX"
  MessageBox MB_YESNO|MB_DEFBUTTON2|MB_ICONQUESTION "$(Wipe)" /SD IDNO IDNO keep
  RMDir /r "$LOCALAPPDATA\VOX"
  keep:
SectionEnd
