#!/usr/bin/env bash
# VOX 실행. 처음에는 필요한 것을 모두 설치하고, 다음부터는 바로 켠다.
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
command -v apt-get >/dev/null || die 'Run this on Ubuntu.' 'Ubuntu에서 실행해 줘.'
export PYTHONWARNINGS=ignore::UserWarning
mkdir -p "$VOX_HOME"
exec 9>"$VOX_HOME/start.lock"
flock -n 9 || die 'VOX is already running.' 'VOX가 이미 켜져 있어.'

# ── 1. 우분투 패키지
need=()
for p in python3-venv python3-gi gir1.2-glib-2.0 gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-pipewire \
         python3-miniupnpc wireplumber libglib2.0-bin xdg-user-dirs curl ca-certificates zstd iproute2 tmux; do
  [[ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)" == 'install ok installed' ]] || need+=("$p")
done
if (( ${#need[@]} )); then
  say "Installing the Ubuntu packages I need (this asks for the PC password): ${need[*]}" "필요한 우분투 패키지를 설치할게 (PC 암호가 필요해): ${need[*]}"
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

# ── 3. 파이썬 환경
env="$VOX_HOME/env"
gpu=()
if nvidia-smi >/dev/null 2>&1; then gpu=('nvidia-cublas-cu12>=12.9,<13' 'nvidia-cudnn-cu12>=9.1,<10'); fi
mark="$env/.ok-$( { cat requirements.txt; echo "${gpu[*]}"; /usr/bin/python3 -V; } | sha256sum | cut -c1-12)"
if [[ ! -f "$mark" ]]; then
  say 'Setting up Python. This takes a few minutes the first time.' '파이썬 환경을 만드는 중이야. 처음 한 번만 몇 분 걸려.'
  /usr/bin/python3 -m venv --clear --system-site-packages "$env"
  "$env/bin/python" -m pip install -q --disable-pip-version-check -r requirements.txt "${gpu[@]}"
  touch "$mark"
fi

# ── 4. 로컬 AI (모델은 VOX가 켜지면서 알아서 받는다)
want=0.30.9
have=$( (PATH="$VOX_HOME/ollama/bin:$PATH" ollama --version 2>/dev/null || true) | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | tail -1 || true)
if [[ -z "$have" || "$(printf '%s\n' "$want" "$have" | sort -V | head -1)" != "$want" ]]; then
  say 'Downloading Ollama into the VOX folder.' 'Ollama를 VOX 폴더에 받는 중이야.'
  rm -rf "$VOX_HOME/ollama.new"; mkdir -p "$VOX_HOME/ollama.new"
  curl -fL --retry 3 --progress-bar https://ollama.com/download/ollama-linux-amd64.tar.zst | tar --zstd -xf - -C "$VOX_HOME/ollama.new"
  rm -rf "$VOX_HOME/ollama"; mv "$VOX_HOME/ollama.new" "$VOX_HOME/ollama"
fi

trap - ERR
exec "$env/bin/python" -m vox "$@"
