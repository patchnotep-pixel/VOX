"""앱 창(host.py)과 서버가 주고받는 말. 서버는 표준 출력에 표시(\\x1e)를 붙인 JSON 한 줄로 알리고, 창은 표준 입력으로 시킨다."""
import json
import sys
import threading

APP = '--app' in sys.argv
_lock = threading.Lock()


def tell(ev, **more):
    if APP:
        with _lock:
            sys.stdout.write('\x1e' + json.dumps({'ev': ev, **more}) + '\n')
            sys.stdout.flush()


def listen(heard, gone):
    """창이 시킨 것을 heard(딕셔너리)로 넘긴다. 창이 사라지면 gone()."""
    def read():
        for line in sys.stdin:
            try:
                said = json.loads(line)
            except ValueError:
                continue
            if isinstance(said, dict):
                heard(said)
        gone()
    if APP:
        threading.Thread(target=read, daemon=True).start()
