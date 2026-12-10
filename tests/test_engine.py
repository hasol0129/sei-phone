import json
import random
from datetime import datetime

from app import game
from app.engine import conditions, dialogue, logger, rules, timing


def fresh():
    return game.new_state(1_700_000_000)


# ---------- 조건 ----------

def test_conditions_basic():
    s = fresh()
    s['affection'] = 30
    s['memories']['fav_drink'] = {'value': '딸기우유', 'memo': '', 'at': 0}
    assert conditions.check({'affection_min': 20}, s, 'night')
    assert not conditions.check({'affection_min': 40}, s, 'night')
    assert conditions.check({'slot': ['night']}, s, 'night')
    assert not conditions.check({'slot': ['free']}, s, 'night')
    assert conditions.check({'memory_is': {'fav_drink': '딸기우유'}}, s, 'x')
    assert not conditions.check({'no_memory': ['fav_drink']}, s, 'x')
    assert conditions.check(None, s, 'x')


# ---------- 대사 ----------

def test_pick_line_avoids_recent():
    s = fresh()
    variants = ['A', 'B']
    rng = random.Random(1)
    first, _ = dialogue.pick_line(variants, s, 'x', rng)
    second, rep = dialogue.pick_line(variants, s, 'x', rng)
    assert first != second and rep is False
    third, rep = dialogue.pick_line(variants, s, 'x', rng)
    assert rep is True  # 둘 다 최근에 써서 어쩔 수 없이 반복


def test_pick_line_respects_condition():
    s = fresh()
    s['affection'] = 60
    variants = [{'text': '음.', 'if': {'affection_max': 19}}, {'text': '왜. 심심했음?', 'if': {'affection_min': 50}}]
    text, _ = dialogue.pick_line(variants, s, 'x')
    assert text == '왜. 심심했음?'


def test_fill_memory():
    mem = {'fav_drink': {'value': '딸기우유'}}
    assert dialogue.fill_memory('너 {fav_drink} 좋아한다며', mem) == '너 딸기우유 좋아한다며'


def test_apply_choice_clamps_and_remembers():
    s = fresh()
    s['affection'] = 95
    eff = dialogue.apply_choice(s, {'affection': 15, 'mood': 9, 'flag': 'praised',
                                    'remember': {'key': 'k', 'value': 'v', 'memo': 'm'}}, 1)
    assert s['affection'] == 100 and s['mood'] == 5
    assert 'praised' in s['flags'] and s['memories']['k']['value'] == 'v'
    assert eff['remember'] == 'k'


def test_first_topic_is_first_meet():
    s = fresh()
    opts = dialogue.pick_openers(s, game.SCENES, 'free', s['now'], random.Random(0))
    assert [o['scene'] for o in opts] == ['first_meet']


def test_openers_match_slot_and_cooldown():
    s = fresh()
    s['flags'].append('met')
    s['affection'] = 20
    ids = {o['scene'] for o in dialogue.pick_openers(s, game.SCENES, 'lunch', 0, random.Random(1), k=10)}
    assert 'lunch' in ids and 'game_night' not in ids
    s['seen_at']['lunch'] = 0
    ids = {o['scene'] for o in dialogue.pick_openers(s, game.SCENES, 'lunch', 3600, random.Random(1), k=10)}
    assert 'lunch' not in ids  # 20시간 쿨다운


def test_conditional_bubble():
    s = fresh()
    bubbles = [['음'], {'if': {'affection_min': 30}, 'lines': ['너한테 들으니까 좋음']}]
    assert dialogue.render_bubbles(bubbles, s, 'x')[0] == ['음']
    s['affection'] = 40
    assert len(dialogue.render_bubbles(bubbles, s, 'x')[0]) == 2


def test_memory_older_condition():
    s = fresh()
    s['memories']['fav_drink'] = {'value': '딸기우유', 'memo': '', 'at': 0}
    s['now'] = 3 * 3600
    assert not conditions.check({'memory_older_h': {'fav_drink': 6}}, s, 'x')
    s['now'] = 7 * 3600
    assert conditions.check({'memory_older_h': {'fav_drink': 6}}, s, 'x')


# ---------- 규칙 ----------

def test_rule_fires_once():
    s = fresh()
    s['flags'].append('praised')
    rs = [r for r in game.RULES if r['id'] == 'praised_tweet']
    assert len(rules.evaluate(s, rs, 'free', 100, True)) == 1
    assert len(rules.evaluate(s, rs, 'free', 200, True)) == 0


def test_start_scene_rule_waits_for_idle():
    s = fresh()
    s['affection'] = 50
    rs = [r for r in game.RULES if r['id'] == 'match_eve']
    assert rules.evaluate(s, rs, 'night', 100, can_start_scene=False) == []
    assert len(rules.evaluate(s, rs, 'night', 100, can_start_scene=True)) == 1


# ---------- 시간 ----------

def test_asleep_defers_until_morning():
    slot = {'asleep': True, 'end': 7}
    ts = datetime(2026, 12, 8, 2, 0, tzinfo=timing.KST).timestamp()
    assert timing.reply_delay(fresh(), slot, ts) == 5 * 3600


def test_sulk_replies_slower():
    slot = {'base_delay': 100}
    ok, sulky = fresh(), fresh()
    sulky['mood'] = -4
    assert timing.reply_delay(sulky, slot, 0) > 2 * timing.reply_delay(ok, slot, 0)


def test_higher_affection_replies_faster():
    slot = {'base_delay': 100}
    low, high = fresh(), fresh()
    high['affection'] = 80
    assert timing.reply_delay(high, slot, 0) < timing.reply_delay(low, slot, 0)


# ---------- 콘텐츠 무결성 ----------

def test_content_links_exist():
    for s in game.SCENES.values():
        assert len(s.get('choices', [])) <= 4, s['id']
        if s.get('opener'):
            assert s.get('user'), f"{s['id']}: 화제 장면은 유저 첫마디가 있어야 함"
        for c in s.get('choices', []):
            # 왜: 선택했는데 세이가 아무 말도 안 하면 대화가 끊긴 느낌 → 콘텐츠 단계에서 막는다
            assert c.get('next') or c.get('reply'), f"{s['id']}: '{c['text']}' 반응 없음"
            nxt = c.get('next')
            targets = [b['to'] for b in nxt] if isinstance(nxt, list) else [nxt] if nxt else []
            for t in targets:
                assert t in game.SCENES, f"{s['id']} → {t}"
    for r in game.RULES:
        for a in r['actions']:
            if a['type'] == 'start_scene':
                assert a['scene'] in game.SCENES, r['id']
            if a['type'] == 'tweet':
                assert a['author'] in game.CHARACTER['accounts'], r['id']


# ---------- 한 턴 전체 ----------

def test_full_turn_writes_log(monkeypatch):
    monkeypatch.setattr(timing, 'reply_delay', lambda *a: 0)
    s = fresh()
    now = datetime(2026, 12, 7, 20, 0, tzinfo=timing.KST).timestamp()
    game.start_talk(s, 'tester-0001', 0, now)
    v = game.view(s, 'tester-0001', now + 30)
    assert v['messages'][0]['text'] == '안녕 세이! 오늘부터 담당 매니저야' and v['choices']
    game.choose(s, 'tester-0001', 2, now + 30)  # '혹시 게임 중이었어?'
    assert s['affection'] == 10 and 'fav_game' in s['memories']

    last = [json.loads(l) for l in logger.LOG_PATH.read_text(encoding='utf-8').splitlines()]
    turn = [r for r in last if r['type'] == 'turn'][-1]
    assert turn['chosen_text'] == '혹시 게임 중이었어?' and turn['sei_reply']
    assert turn['state_before']['affection'] == 0 and turn['state_after']['affection'] == 10


def test_ignored_question_closes_scene(monkeypatch):
    monkeypatch.setattr(timing, 'reply_delay', lambda *a: 0)
    s = fresh()
    now = datetime(2026, 12, 7, 20, 0, tzinfo=timing.KST).timestamp()
    game.start_talk(s, 'tester-0002', 0, now)
    s['affection'] = 30
    v = game.view(s, 'tester-0002', now + 7 * 3600)
    assert v['choices'] is None and v['messages'][-1]['text'] in game.CHARACTER['nudges']
    assert s['mood'] == -1
