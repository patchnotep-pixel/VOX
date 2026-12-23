"""대화와 기억. 이 PC의 SQLite 파일에만 저장한다."""
import re
import sqlite3
import threading
import time


SMALL = set('the and you are was were for that this with have has had not but what when where who why how did does can could would should will your '
            'my me is it in on at to of an do be so we he she they them his her its am or as if from about tell said say know like just please'.split())


class Memory:
    keep = True                      # 설정에서 끄면 30분 지난 대화를 남기지 않는다

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.lock = threading.Lock()
        self.db.executescript('''
            pragma journal_mode=wal;
            pragma secure_delete=on;
            create table if not exists turn(id integer primary key, at real, user text, vox text);
            create table if not exists fact(id integer primary key, at real, text text unique);
        ''')
        if 'back' not in [r[1] for r in self.db.execute('pragma table_info(turn)')]:       # 3.0에서 쓰던 기억도 그대로 잇는다
            self.db.execute('alter table turn add column back integer not null default 0')

    def add(self, user, vox, back=False):
        """back: 옛 이야기를 묻고 답한 것. 나중에 다시 떠올릴 때 빼야 "기억 안 나"라는 제 대답을 기억으로 착각하지 않는다."""
        with self.lock:
            self.db.execute('insert into turn(at,user,vox,back) values(?,?,?,?)', (time.time(), user[:1000], vox[:1500], int(back)))
            if not self.keep:
                self.db.execute('delete from turn where at<?', (time.time() - 1800,))

    def remember(self, fact):
        with self.lock:
            self.db.execute('insert into fact(at,text) values(?,?) on conflict(text) do update set at=excluded.at',
                            (time.time(), fact.strip()[:300]))

    def facts(self, limit=40):
        with self.lock:
            return [r[0] for r in self.db.execute('select text from fact order by at desc limit ?', (limit,))]

    def drop(self, fact):
        with self.lock:
            self.db.execute('delete from fact where text=?', (fact,))

    def recent(self, limit=6, within=1800):
        """방금 하던 대화. 오래 쉬었다 오면 새 대화로 본다."""
        with self.lock:
            rows = self.db.execute('select user,vox from turn where at>? order by id desc limit ?',
                                   (time.time() - within, limit)).fetchall()
        return rows[::-1]

    def search(self, text, limit=4, before=None):
        """지난 대화에서 낱말이 겹치는 것을 찾는다."""
        words = [w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}', text) if w.lower() not in SMALL]
        stems = {re.sub(r'(이었지|였지|이었어|였어|이야|에서|한테|에게|으로|이랑|은|는|이|가|을|를|의|에|도|랑|야|로)$', '', w) or w for w in words}
        stems = [w for w in stems if len(w) >= 2][:8]
        if not stems:
            return []
        score = ' + '.join(['(t.user || t.vox like ?)'] * len(stems))
        args = [f'%{w}%' for w in stems]
        with self.lock:
            rows = self.db.execute(f'select t.at,t.user,t.vox,({score}) s from turn t where s>0 and t.back=0 and t.at<? '
                                   'order by s desc, t.id desc limit ?', (*args, before or time.time(), limit)).fetchall()
        return [(time.strftime('%Y-%m-%d', time.localtime(a)), u, v) for a, u, v, _ in rows]

    def forget(self):
        with self.lock:
            self.db.executescript('delete from turn; delete from fact; vacuum;')
