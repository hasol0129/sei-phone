"""API 응답 시간 측정 (DB 저장까지 포함한 실제 요청 기준).

사용: python scripts/bench_api.py --n 300
"""
import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp()
os.environ['SEI_DB_PATH'] = str(Path(_tmp) / 'bench.db')
os.environ['SEI_LOG_PATH'] = str(Path(_tmp) / 'bench_logs.jsonl')

from fastapi.testclient import TestClient  # noqa: E402

from app.engine import timing  # noqa: E402
from app.main import app  # noqa: E402

timing.reply_delay = lambda *a: 0  # 답장 지연 없이 API 처리 시간만 잰다


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=300)
    n = ap.parse_args().n
    c = TestClient(app)
    h = {'X-User-Id': 'bench-user-0001'}
    view_ms, choose_ms = [], []
    for _ in range(n):
        t = time.perf_counter(); v = c.get('/api/view', headers=h).json(); view_ms.append((time.perf_counter() - t) * 1000)
        if v['choices']:
            t = time.perf_counter(); c.post('/api/talk/choose', headers=h, json={'index': 0}); choose_ms.append((time.perf_counter() - t) * 1000)
        elif v['topics']:
            c.post('/api/talk/start', headers=h, json={'index': 0})
        else:
            c.post('/api/debug/advance', headers=h, json={'minutes': 30})
    for name, xs in (('GET /api/view', view_ms), ('POST /api/talk/choose', choose_ms)):
        xs.sort()
        print(f'{name:22s} n={len(xs):4d}  평균 {statistics.mean(xs):.2f}ms  p95 {xs[int(len(xs)*0.95)-1]:.2f}ms')


if __name__ == '__main__':
    main()
