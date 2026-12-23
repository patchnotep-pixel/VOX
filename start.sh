#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
umask 077
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export VOX_HOME="${VOX_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/vox}"
mkdir -p "$VOX_HOME"
export VOX_MODEL="${VOX_MODEL:-gemma3:4b}" OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
export PATH="$VOX_HOME/ollama/bin:$PATH"
if [[ "$EUID" == 0 ]]; then echo 'sudo 없이 로그인한 데스크톱 사용자로 실행해 줘.'; exit 1; fi
exec 9>"$VOX_HOME/start.lock"
flock -n 9 || { echo '이미 VOX가 실행 중이야.'; exit 1; }
trap 'echo "준비 실패 (줄 $LINENO). 위 오류를 확인한 후 다시 실행해 줘."' ERR
py=python3
if [[ "${VOX_LITE:-0}" != 1 ]]; then
  echo 'VOX  /  Ubuntu 패키지 확인'
  pkgs=(python3-venv python3-gi gir1.2-glib-2.0 curl ca-certificates zstd iproute2 libsndfile1 xdotool xclip wl-clipboard xdg-user-dirs xdg-utils libglib2.0-bin scrot tesseract-ocr tesseract-ocr-kor tesseract-ocr-eng xdg-desktop-portal)
  need=()
  for p in "${pkgs[@]}"; do
    [[ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)" == 'install ok installed' ]] || need+=("$p")
  done
  if (( ${#need[@]} )); then
    sudo apt-get update
    sudo apt-get install -y "${need[@]}"
  fi
  if [[ "${VOX_LOCAL_ONLY:-0}" != 1 ]] && ! /usr/bin/python3 -c 'import miniupnpc' 2>/dev/null; then
    if apt-cache show python3-miniupnpc >/dev/null 2>&1; then
      sudo apt-get install -y python3-miniupnpc || echo '자동 포트 설정 패키지를 설치할 수 없어. 수동 설정을 사용해 줘.'
    fi
  fi
  py=/usr/bin/python3
  "$py" -c 'import sys; assert sys.version_info >= (3,10), "Ubuntu 22.04 이상이 필요해."'
  venv="$VOX_HOME/venv"
  if ! "$venv/bin/python" -m pip --version >/dev/null 2>&1; then "$py" -m venv "$venv"; fi
  py="$venv/bin/python"
  hash=$(sha256sum requirements.txt voice.txt | sha256sum | cut -c1-16)
  if [[ ! -f "$venv/.ready-$hash" ]]; then
    "$py" -m pip install -q --upgrade pip
    "$py" -m pip install -r requirements.txt
    if "$py" -m pip install -r voice.txt; then
      touch "$venv/.ready-$hash"
    else
      echo '음성 패키지 일부 설치 실패. 기본 음성 인식을 별도로 설치할게.'
      "$py" -m pip install 'faster-whisper>=1.1,<2' || echo '텍스트 모드로 시작해.'
    fi
  fi
  if ! command -v ollama >/dev/null; then
    echo 'Ollama를 사용자 폴더에 설치 중…'
    mkdir -p "$VOX_HOME/ollama"
    curl -fSL --retry 3 https://ollama.com/download/ollama-linux-amd64.tar.zst -o "$VOX_HOME/ollama.tar.zst"
    tar --zstd -xf "$VOX_HOME/ollama.tar.zst" -C "$VOX_HOME/ollama"
    rm -f "$VOX_HOME/ollama.tar.zst"
  fi
  if ! curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    ollama serve >"$VOX_HOME/ollama.log" 2>&1 9>&- &
    ollama_pid=$!
    trap 'kill "$ollama_pid" 2>/dev/null || true' EXIT
    for i in {1..60}; do curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 1; done
  fi
  if ! ollama show "$VOX_MODEL" >/dev/null 2>&1; then
    echo 'AI 모델을 받는 동안에도 VOX 접속이 가능해. 모델 준비 중에는 기본 명령만 사용할 수 있어.'
    ollama pull "$VOX_MODEL" >"$VOX_HOME/pull.log" 2>&1 9>&- &
    pull_pid=$!
    trap 'kill "$pull_pid" 2>/dev/null || true; if [[ -n "${ollama_pid:-}" ]]; then kill "$ollama_pid" 2>/dev/null || true; fi' EXIT
  fi
fi
"$py" server.py "$@"
