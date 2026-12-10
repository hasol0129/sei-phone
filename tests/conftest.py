import os
import sys
import tempfile
from pathlib import Path

# 테스트는 진짜 DB/로그를 건드리지 않게 임시 경로를 쓴다 (모듈 import 전에 설정해야 함)
_tmp = tempfile.mkdtemp()
os.environ['SEI_DB_PATH'] = str(Path(_tmp) / 'test.db')
os.environ['SEI_LOG_PATH'] = str(Path(_tmp) / 'test_logs.jsonl')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
