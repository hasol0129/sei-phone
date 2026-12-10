"""학습용 로그.

한 줄 = 한 사건(JSON Lines). 종류(type)
  turn : 유저가 선택지를 고른 한 턴. 나중에 모델 학습 데이터의 기본 단위
  rule : 이벤트 규칙 발동
  line : 세이 대사 출력 (반복 여부 포함, 대사 반복률 지표용)

왜 JSON Lines인가: 한 줄씩 덧붙이기만 하면 돼서 쓰기 충돌이 적고,
pandas나 학습 파이프라인에서 바로 읽을 수 있는 표준 형식이다.
"""
import json
import os
import threading
from pathlib import Path

LOG_PATH = Path(os.getenv('SEI_LOG_PATH', Path(__file__).resolve().parents[2] / 'data' / 'turn_logs.jsonl'))
_lock = threading.Lock()


def write(record):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _lock:
        with LOG_PATH.open('a', encoding='utf-8') as f:
            f.write(line + '\n')
