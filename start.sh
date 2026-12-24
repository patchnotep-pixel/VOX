#!/usr/bin/env bash
# 받은 폴더에서 바로 VOX 앱을 켠다. 처음에는 필요한 패키지를 설치한다.
# 데비안·우분투에서는 vox_<버전>_amd64.deb를 설치하는 쪽이 더 쉽다.
set -Eeuo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
umask 077
export VOX_HOME="${VOX_HOME:-$HOME/.local/share/vox}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ko=0; if grep -qs '"lang": *"ko"' "$VOX_HOME/settings.json"; then ko=1; fi      # 앱의 설정에서 고른 언어
t() { if (( ko )); then printf '%s' "$2"; else printf '%s' "$1"; fi; }
say() { printf '· %s\n' "$(t "$@")"; }
die() { printf '\n✗ %s\n' "$(t "$@")" >&2; exit 1; }
trap 'printf "\n✗ $(t "Setup stopped (start.sh line %s). Check the error just above and run it again." "준비하다가 멈췄어 (start.sh %s번째 줄). 바로 위 오류를 확인하고 다시 실행해 줘.")\n" "$LINENO" >&2' ERR

[[ $EUID != 0 ]] || die 'Run it without sudo: ./start.sh' 'sudo 없이 ./start.sh 로 실행해 줘.'
[[ $(uname -m) == x86_64 ]] || die 'This only runs on a 64-bit Intel/AMD PC.' '64비트 인텔/AMD PC에서만 돌아가.'
command -v apt-get >/dev/null || die 'Run this on Debian or Ubuntu.' '데비안이나 우분투에서 실행해 줘.'
export PYTHONWARNINGS=ignore::UserWarning
mkdir -p "$VOX_HOME"

# ── 1. 패키지
need=()
for p in python3-venv python3-gi gir1.2-glib-2.0 gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base \
         gstreamer1.0-pipewire wireplumber libglib2.0-bin xdg-user-dirs ca-certificates zstd iproute2 tmux; do
  [[ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)" == 'install ok installed' ]] || need+=("$p")
done
if (( ${#need[@]} )); then
  say "Installing the packages I need (this asks for the PC password): ${need[*]}" "필요한 패키지를 설치할게 (PC 암호가 필요해): ${need[*]}"
  sudo apt-get update -qq
  sudo apt-get install -y -qq "${need[@]}"
fi

# ── 2. 아이폰에서 들어올 문 (PC에서 한 번만)
if [[ " $* " != *' --local '* ]]; then
  if (( $(< /proc/sys/net/ipv4/ip_unprivileged_port_start) > 80 )); then
    say 'Getting a security certificate needs port 80. Enter the PC password once.' '보안 인증서를 받으려면 80번 포트를 열 수 있어야 해. 처음 한 번만 PC 암호를 입력해 줘.'
    echo 'net.ipv4.ip_unprivileged_port_start=80' | sudo tee /etc/sysctl.d/60-vox.conf >/dev/null
    sudo sysctl -q -p /etc/sysctl.d/60-vox.conf
  fi
  if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf && [[ ! -f "$VOX_HOME/.ufw" ]]; then
    say 'Opening only ports 80 and 1234 in the firewall for VOX.' '방화벽에서 VOX가 쓰는 80, 1234번만 열게.'
    sudo ufw allow 80/tcp comment VOX >/dev/null
    sudo ufw allow 1234/tcp comment VOX >/dev/null
    touch "$VOX_HOME/.ufw"
  fi
fi

trap - ERR
# ── 3. 나머지(파이썬 환경, AI 엔진, 인증서)는 앱이 알아서 준비한다
exec /usr/bin/python3 -m vox.host "$@"
