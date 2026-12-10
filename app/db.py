"""SQLite 저장소. 유저 한 명 = 상태 문서(JSON) 한 개.

왜 테이블을 잘게 안 쪼개고 JSON 한 덩어리로 두나:
  한 턴마다 호감도·기분·기억·메시지가 같이 바뀌어서 항상 '통째로 읽고 통째로 쓰는' 패턴이다.
  이 규모에선 문서 하나가 제일 단순하고, 트랜잭션 한 번으로 저장이 끝난다.
  유저가 많아지면 messages/feed만 별도 테이블로 빼면 된다(README 확장 계획 참고).
"""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(os.getenv('SEI_DB_PATH', Path(__file__).resolve().parents[1] / 'data' / 'sei.db'))
_lock = threading.Lock()
_conn = None


def conn():
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        # FastAPI 동기 엔드포인트는 스레드풀에서 돌아서 여러 스레드가 같은 연결을 쓴다 → 락으로 직렬화
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.execute('CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, state TEXT NOT NULL, updated REAL NOT NULL)')
        _conn.commit()
    return _conn


def load(user_id):
    with _lock:
        row = conn().execute('SELECT state FROM users WHERE id = ?', (user_id,)).fetchone()
    return json.loads(row[0]) if row else None


def save(user_id, state):
    data = json.dumps(state, ensure_ascii=False)
    with _lock:
        c = conn()
        c.execute('INSERT INTO users (id, state, updated) VALUES (?, ?, ?) '
                  'ON CONFLICT(id) DO UPDATE SET state = excluded.state, updated = excluded.updated',
                  (user_id, data, time.time()))
        c.commit()


def delete(user_id):
    with _lock:
        c = conn()
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))
        c.commit()
