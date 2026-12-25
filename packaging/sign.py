"""새 버전의 update.json을 만든다. 비밀 열쇠는 개발자 PC에만 있다.
python3 packaging/sign.py <비밀 열쇠 파일> <버전> <설치 파일이 있는 폴더> <나올 파일>   (cryptography 필요)"""
import base64
import hashlib
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vox import signed  # noqa: E402

key, version, folder, out = load_pem_private_key(Path(sys.argv[1]).read_bytes(), None), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
base = (Path(__file__).resolve().parent.parent / 'repo.txt').read_text().strip() + f'/releases/download/v{version}/'
files = {}
for kind, name in (('windows', f'VOX-Setup-{version}.exe'), ('deb', f'vox_{version}_amd64.deb')):
    data = (folder / name).read_bytes()
    files[kind] = {'url': base + name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
text = json.dumps({'v': version, 'files': files})
raw = json.dumps({'signed': text, 'sig': base64.b64encode(key.sign(signed.HEAD + text.encode())).decode()})
signed.opened(raw)                          # 앱이 알아보는지 그 자리에서 확인
out.write_text(raw + '\n')
print(version, {k: (f['size'], f['sha256'][:12]) for k, f in files.items()})
