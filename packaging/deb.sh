#!/usr/bin/env bash
# 데비안·우분투용 vox_<버전>_amd64.deb를 만든다.  ./packaging/deb.sh [나올 폴더]
set -Eeuo pipefail
umask 022
cd -- "$(dirname -- "$(readlink -f -- "$0")")/.."
out=$(readlink -f -- "${1:-.}"); version=$(sed -n "s/VERSION = '\(.*\)'/\1/p" vox/__init__.py)
root=$(mktemp -d); trap 'rm -rf -- "$root"' EXIT; chmod 755 "$root"
lib=$root/usr/lib/vox
install -d "$lib/vox" "$lib/web" "$root/usr/bin" "$root/DEBIAN" "$root/usr/share/doc/vox" "$root/usr/lib/sysctl.d"
install -m644 vox/*.py "$lib/vox/"; rm -f "$lib/vox/"{windows,console,corner,speaker}.py
install -d "$lib/vox/ready"; install -m644 vox/ready/*.html "$lib/vox/ready/"; install -m644 web/* "$lib/web/"; install -m644 requirements.txt repo.txt "$lib/"
install -d "$lib/skills"; install -m644 skills/*.voxskill "$lib/skills/"
install -d "$lib/voice"; install -m644 voice/*.voice voice/LICENSES.txt "$lib/voice/"
if [[ -f voice/voxvoice ]]; then install -m755 voice/voxvoice "$lib/voice/"; else echo '목소리 프로그램이 없어 가벼운 목소리만 넣는다 (voice/build/build.sh linux)' >&2; fi
install -Dm644 packaging/app.vox.VOX.desktop "$root/usr/share/applications/app.vox.VOX.desktop"
for s in 512 256 128 64 48 32 24 16; do install -Dm644 "packaging/icons/$s.png" "$root/usr/share/icons/hicolor/${s}x$s/apps/vox.png"; done
install -m644 README.md README.ko.md "$root/usr/share/doc/vox/"

cat > "$root/usr/bin/vox" <<'E'
#!/bin/sh
# VOX 앱을 연다. 창 없이 켜려면: vox --terminal
cd /usr/lib/vox && exec /usr/bin/python3 -m vox.host "$@"
E
chmod 755 "$root/usr/bin/vox"

# 원버튼 업데이트를 설치하는 관리자 쪽 도우미. 서명이 맞는 VOX만 설치한다
cat > "$lib/update-helper" <<'E'
#!/usr/bin/python3 -I
import sys
sys.path.insert(0, '/usr/lib/vox')
sys.dont_write_bytecode = True
from vox.update import helper
helper(sys.argv[1:])
E
chmod 755 "$lib/update-helper"
install -d "$root/usr/share/polkit-1/actions"
cat > "$root/usr/share/polkit-1/actions/app.vox.update.policy" <<'E'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN" "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <vendor>VOX</vendor>
  <icon_name>vox</icon_name>
  <action id="app.vox.update">
    <description>Update VOX</description>
    <description xml:lang="ko">VOX 업데이트</description>
    <message>Enter your password to update VOX</message>
    <message xml:lang="ko">VOX를 업데이트하려면 비밀번호를 입력하세요</message>
    <defaults><allow_any>auth_admin</allow_any><allow_inactive>auth_admin</allow_inactive><allow_active>auth_admin</allow_active></defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/vox/update-helper</annotate>
  </action>
</policyconfig>
E

# 인증서를 받으려면 관리자 권한 없이 80번 포트를 열 수 있어야 한다
printf '# VOX: Let\x27s Encrypt checks the PC through port 80\nnet.ipv4.ip_unprivileged_port_start=80\n' > "$root/usr/lib/sysctl.d/60-vox.conf"

cat > "$root/DEBIAN/control" <<E
Package: vox
Version: $version
Architecture: amd64
Maintainer: VOX <noreply@users.noreply.github.com>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Section: utils
Priority: optional
Homepage: $(cat repo.txt)
Depends: python3 (>= 3.11), poppler-utils, python3-venv, python3-gi, gir1.2-glib-2.0, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, gir1.2-gstreamer-1.0, gstreamer1.0-plugins-base, gstreamer1.0-pipewire, wireplumber, libglib2.0-bin, pkexec | policykit-1, xdg-user-dirs, xdg-utils, ca-certificates, zstd, tar, iproute2, tmux
Recommends: gnome-shell, fonts-noto-cjk, libvulkan1
Description: AI character you talk to from your iPhone
 VOX runs on your own PC. Open its address in Safari on your iPhone, talk to it,
 and it answers, sees the screen, opens apps and works on the PC for you.
 .
 The first start downloads the speech tools and AI models (about 12 GB).
E

cat > "$root/DEBIAN/postinst" <<'E'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    py3compile -p vox /usr/lib/vox || true
    sysctl -q -p /usr/lib/sysctl.d/60-vox.conf || true
    # 방화벽을 켜 둔 PC에서만, VOX가 쓰는 두 포트를 연다
    if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf; then
        ufw allow 80/tcp comment VOX >/dev/null || true
        ufw allow 1234/tcp comment VOX >/dev/null || true
    fi
fi
E
cat > "$root/DEBIAN/prerm" <<'E'
#!/bin/sh
set -e
py3clean -p vox /usr/lib/vox 2>/dev/null || true
E
cat > "$root/DEBIAN/postrm" <<'E'
#!/bin/sh
set -e
if [ "$1" = remove ]; then
    if [ ! -e /etc/sysctl.d/60-vox.conf ]; then sysctl -q -w net.ipv4.ip_unprivileged_port_start=1024 || true; fi
    if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf; then
        ufw delete allow 80/tcp >/dev/null || true
        ufw delete allow 1234/tcp >/dev/null || true
    fi
fi
E
chmod 755 "$root/DEBIAN/"p*
dpkg-deb --root-owner-group -Zxz --build "$root" "$out/vox_${version}_amd64.deb"
