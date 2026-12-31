import os
import sys

VERSION = '7.0.0'
STAGE = 'Alpha 2'
NAME = f'{VERSION} {STAGE}'.strip()

if sys.platform == 'win32':
    runtime = os.path.join(os.path.dirname(sys.executable), 'runtime')
    if os.path.isdir(runtime):
        os.add_dll_directory(runtime)       # 함께 넣은 Microsoft C++ 런타임. 새 윈도우에는 없다
    try:                                    # 새 윈도우에는 인증서 목록도 거의 비어 있다. 윈도우의 목록에 보탠다
        import certifi
        os.environ.setdefault('SSL_CERT_FILE', certifi.where())
    except ImportError:
        pass
