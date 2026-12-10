"""FastAPI 진입점. 화면(static)도 여기서 같이 서빙한다.

실행: uvicorn app.main:app --reload
"""
import re
import threading
import time
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, game

app = FastAPI(title='세이의 폰', version='2.0.0')
STATIC = Path(__file__).resolve().parents[1] / 'static'
USER_ID = re.compile(r'^[A-Za-z0-9-]{8,64}$')

# 유저별 락.
# 왜: 화면은 2초마다 /view를 부르는데, 그 사이 /choose가 들어오면 두 요청이 같은 상태를
#     동시에 읽고 쓰게 된다. 나중에 저장한 쪽이 앞의 변경(호감도 등)을 덮어쓰는 걸 막는다.
_locks = defaultdict(threading.Lock)


class ChoiceIn(BaseModel):
    index: int = Field(ge=0, le=2)


class ReadIn(BaseModel):
    app: str


class AdvanceIn(BaseModel):
    minutes: int = Field(ge=1, le=1440)


def run(user_id, fn):
    """상태 불러오기 → fn 실행 → 저장 → 화면 데이터 반환. 모든 API가 이 순서를 따른다."""
    if not user_id or not USER_ID.match(user_id):
        raise HTTPException(400, 'X-User-Id 헤더가 필요해요')
    with _locks[user_id]:
        now = time.time()
        state = db.load(user_id) or game.new_state(now)
        try:
            fn(state, now)
        except game.TurnError as e:
            raise HTTPException(409, str(e))
        result = game.view(state, user_id, now)
        db.save(user_id, state)
        return result


@app.get('/api/view')
def view(x_user_id: str = Header(None)):
    return run(x_user_id, lambda s, now: None)


@app.post('/api/talk/start')
def talk_start(body: ChoiceIn, x_user_id: str = Header(None)):
    # body.index = 화제 칩 몇 번째를 눌렀는지
    return run(x_user_id, lambda s, now: game.start_talk(s, x_user_id, body.index, now))


@app.post('/api/talk/choose')
def talk_choose(body: ChoiceIn, x_user_id: str = Header(None)):
    return run(x_user_id, lambda s, now: game.choose(s, x_user_id, body.index, now))


@app.post('/api/read')
def read(body: ReadIn, x_user_id: str = Header(None)):
    return run(x_user_id, lambda s, now: game.mark_read(s, body.app, now))


@app.post('/api/debug/advance')
def debug_advance(body: AdvanceIn, x_user_id: str = Header(None)):
    return run(x_user_id, lambda s, now: game.advance(s, x_user_id, body.minutes, now))


@app.post('/api/reset')
def reset(x_user_id: str = Header(None)):
    if not x_user_id or not USER_ID.match(x_user_id):
        raise HTTPException(400, 'X-User-Id 헤더가 필요해요')
    with _locks[x_user_id]:
        db.delete(x_user_id)
    return run(x_user_id, lambda s, now: None)


@app.get('/')
def index():
    return FileResponse(STATIC / 'index.html')


app.mount('/static', StaticFiles(directory=STATIC), name='static')
