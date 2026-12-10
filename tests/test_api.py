from fastapi.testclient import TestClient

from app.engine import timing
from app.main import app

client = TestClient(app)
H = {'X-User-Id': 'api-tester-0001'}


def test_requires_user_id():
    assert client.get('/api/view').status_code == 400


def test_talk_flow(monkeypatch):
    monkeypatch.setattr(timing, 'reply_delay', lambda *a: 0)
    client.post('/api/reset', headers=H)
    v = client.get('/api/view', headers=H).json()
    assert v['topics'] == ['안녕 세이! 오늘부터 담당 매니저야']
    client.post('/api/talk/start', headers=H, json={'index': 0})
    # 말풍선 간격 때문에 바로는 일부만 도착할 수 있음 → 시간을 조금 넘겨서 확인
    v = client.post('/api/debug/advance', headers=H, json={'minutes': 1}).json()
    assert v['choices'], v
    v = client.post('/api/talk/choose', headers=H, json={'index': 0}).json()
    assert v['debug']['affection'] == 5


def test_choose_without_talk_is_409():
    client.post('/api/reset', headers=H)
    r = client.post('/api/talk/choose', headers=H, json={'index': 0})
    assert r.status_code == 409


def test_bad_topic_is_409():
    client.post('/api/reset', headers=H)
    assert client.post('/api/talk/start', headers=H, json={'index': 2}).status_code == 409


def test_static_index():
    assert client.get('/').status_code == 200
