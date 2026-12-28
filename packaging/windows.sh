#!/usr/bin/env bash
# 윈도우용 설치 파일 VOX-Setup-<버전>.exe를 리눅스에서 만든다.  ./packaging/windows.sh [나올 폴더]
# 필요한 것: nsis(makensis), zig(python -m ziglang 또는 zig), pip, curl, unzip
set -Eeuo pipefail
umask 022
cd -- "$(dirname -- "$(readlink -f -- "$0")")/.."
out=$(readlink -f -- "${1:-.}"); version=$(sed -n "s/VERSION = '\(.*\)'/\1/p" vox/__init__.py)
cache=${VOX_BUILD:-$HOME/.cache/vox-build}; mkdir -p "$cache/wheels"
python=3.13.11; zig=${ZIG:-zig}; pip=${PIP:-python3 -m pip}
get() { [[ -s $cache/$1 ]] || curl -fsSL --retry 3 -o "$cache/$1" "$2"; }
get "python-$python.zip" "https://www.python.org/ftp/python/$python/python-$python-embed-amd64.zip"
get MicrosoftEdgeWebview2Setup.exe 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'

work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT; files=$work/files
mkdir -p "$files"/{runtime,lib,app/vox,app/web}
unzip -q "$cache/python-$python.zip" -d "$files/runtime"
printf 'python313.zip\r\n.\r\n..\\lib\r\n..\\app\r\n' > "$files/runtime/python313._pth"
rm -f "$files"/runtime/python{,w}.exe

# proxy_tools는 소스로만 나와 있어서 따로 바퀴로 만든다
$pip wheel -q --no-deps -w "$cache/wheels" proxy_tools
$pip install -q --disable-pip-version-check --no-compile --upgrade --target "$files/lib" --platform win_amd64 --python-version 3.13 --implementation cp --only-binary=:all: --find-links "$cache/wheels" ${WHEELS:+--find-links "$WHEELS"} -r requirements.txt -r packaging/windows.txt
rm -rf "$files"/lib/bin "$files"/lib/webview/lib/*.jar "$files"/lib/numpy/{f2py,_core/include,_core/lib} "$files"/lib/numpy/tests "$files"/lib/*/tests
find "$files/lib" -name '*.pyi' -delete

# Microsoft C++ 런타임. 한 묶음이어야 해서 파이썬에 딸린 것도 같은 판으로 바꾼다
$pip download -q --disable-pip-version-check --no-deps -d "$work" --platform win_amd64 --python-version 3.13 --implementation cp --only-binary=:all: ${WHEELS:+--find-links "$WHEELS"} msvc-runtime==14.51.36231
echo "$(sed -n 's/^# msvc-runtime //p' packaging/windows.txt)  $(echo "$work"/msvc_runtime-*.whl)" | sha256sum -c --quiet
unzip -qjo "$work"/msvc_runtime-*.whl '*/data/Scripts/msvcp140*.dll' '*/data/Scripts/vcruntime140*.dll' '*/data/Scripts/concrt140.dll' -d "$files/runtime"

install -m644 vox/*.py "$files/app/vox/"; rm -f "$files/app/vox/linux.py"
install -d "$files/app/vox/ready"; install -m644 vox/ready/*.html "$files/app/vox/ready/"; install -m644 web/* "$files/app/web/"; install -m644 requirements.txt repo.txt "$files/app/"
install -d "$files/app/skills"; install -m644 skills/*.voxskill "$files/app/skills/"
install -d "$files/app/voice"; install -m644 voice/*.voice voice/LICENSES.txt "$files/app/voice/"
if [[ -f voice/voxvoice.exe ]]; then install -m755 voice/voxvoice.exe "$files/app/voice/"; else echo '목소리 프로그램이 없어 가벼운 목소리만 넣는다 (voice/build/build.sh windows)' >&2; fi

cp packaging/launcher.c packaging/icons/vox.ico "$work/"
cat > "$work/vox.rc" <<E
#include <winver.h>
1 ICON "vox.ico"
1 24 "vox.manifest"
1 VERSIONINFO
FILEVERSION ${version//./,},0
PRODUCTVERSION ${version//./,},0
BEGIN
 BLOCK "StringFileInfo" BEGIN BLOCK "040904b0" BEGIN
  VALUE "FileDescription", "VOX"
  VALUE "FileVersion", "$version"
  VALUE "ProductName", "VOX"
  VALUE "ProductVersion", "$version"
  VALUE "OriginalFilename", "VOX.exe"
 END END
 BLOCK "VarFileInfo" BEGIN VALUE "Translation", 0x409, 1200 END
END
E
cat > "$work/vox.manifest" <<'E'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
 <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
 <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
 <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness><longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware></windowsSettings></application>
 <dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency>
</assembly>
E
(cd "$work" && $zig rc -- vox.rc vox.res && $zig cc -target x86_64-windows-gnu -O2 -s -municode -Wl,--subsystem,windows launcher.c vox.res -o "$files/VOX.exe" -lshell32 -luser32)

makensis -V2 -DVERSION="$version" -DOUT="$out/VOX-Setup-$version.exe" -DFILES="$files" -DICON="$work/vox.ico" -DWEBVIEW="$cache/MicrosoftEdgeWebview2Setup.exe" packaging/vox.nsi
if [[ -n ${KEEP:-} ]]; then rm -rf "$KEEP"; cp -a "$files" "$KEEP"; fi
ls -l "$out/VOX-Setup-$version.exe"
