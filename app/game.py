"""게임 진행자: 엔진 부품들을 묶어서 '한 턴'을 처리한다.

API(main.py)는 이 파일의 함수만 부른다.
  view()       : 지금 폰 화면에 보여줄 것 (먼저 시간 흐름 처리)
  start_talk() : 유저가 화제를 골라 먼저 말 걸기
  choose()     : 유저가 선택지 고르기  ← 핵심 턴
  mark_read()  : 앱 열어서 알림 지우기
  advance()    : (디버그) 시간 이동
"""
import json
import random
import time
import uuid
from pathlib import Path

from .engine import dialogue, logger, rules, timing
from .engine.dialogue import clamp

CONTENT = Path(__file__).resolve().parents[1] / 'content'


def _load(name):
    return json.loads((CONTENT / name).read_text(encoding='utf-8'))


CHARACTER = _load('character.json')
SCENES = {s['id']: s for s in _load('scenes.json')}
RULES = _load('rules.json')
SCHEDULE = _load('schedule.json')

MOOD_RECOVER_H = 3      # 기분은 3시간마다 1씩 0(보통)으로 돌아간다
IGNORE_H = 6            # 세이 질문에 6시간 넘게 답 안 하면 대화가 식는다
MAX_MESSAGES = 200
APPS = ('talk', 'feed', 'timeline', 'memo')
rng = random.Random()


# ---------- 상태 ----------

def new_state(real_now):
    now = real_now
    acc = CHARACTER['accounts']
    feed = [{'id': uuid.uuid4().hex[:8], 'image': p['image'], 'text': p['text'],
             'likes': p['likes'], 'at': now - p['ago_min'] * 60} for p in CHARACTER['seed_feed']]
    timeline = [dict(acc[t['author']], id=uuid.uuid4().hex[:8], text=t['text'], image=t.get('image'),
                     stats=t['stats'], at=now - t['ago_min'] * 60) for t in CHARACTER['seed_timeline']]
    return {
        'affection': 0, 'mood': 0,
        'memories': {}, 'flags': [], 'seen': [], 'seen_at': {},
        'scene': None, 'scene_at': None, 'recent_lines': [],
        'openers': {'slot': None, 'list': []},
        'fired_rules': {}, 'rule_log': [],
        'messages': [], 'feed': feed, 'timeline': timeline, 'notes': [],
        'last_read': {a: now for a in APPS},
        'last_tick': now, 'clock_offset': 0, 'now': now,
    }


def slot_of(now):
    return timing.slot_at(now, SCHEDULE)


def pending_sei(state, now):
    return [m for m in state['messages'] if m['from'] == 'sei' and m['at'] > now]


# ---------- 시간 흐름 ----------

def tick(state, user_id, real_now):
    """마지막 처리 이후 흐른 시간을 한 번에 반영한다.

    왜 백그라운드 스케줄러가 아니라 '요청 올 때 계산'인가:
      서버가 24시간 돌며 유저마다 타이머를 들고 있을 필요가 없어서 단순하고,
      무료 호스팅처럼 서버가 잠드는 환경에서도 결과가 같다.
    """
    now = timing.now_of(state, real_now)
    state['now'] = now  # 조건 검사(memory_older_h)가 '지금'을 알아야 해서 저장
    steps = int((now - state['last_tick']) // (MOOD_RECOVER_H * 3600))
    if steps > 0:
        m = state['mood']
        state['mood'] = max(0, m - steps) if m > 0 else min(0, m + steps)
        state['last_tick'] += steps * MOOD_RECOVER_H * 3600
    check_ignored(state, user_id, now)
    run_rules(state, user_id, now)
    return now


def check_ignored(state, user_id, now):
    """세이가 물어본 걸 유저가 오래 안 읽고/안 답하면 대화를 닫는다.

    왜: 선택지가 영원히 떠 있으면 다음 날 들어와도 어제 질문에 답해야 해서 어색하다.
    친해진 상태면 '…답 안 함?' 한 마디 남기고 살짝 삐진다(기분 -1).
    """
    if not state['scene'] or state['scene_at'] is None or now - state['scene_at'] < IGNORE_H * 3600:
        return
    if pending_sei(state, now):
        return
    if state['affection'] >= 20:
        text = rng.choice(CHARACTER['nudges'])
        state['messages'].append({'from': 'sei', 'text': text, 'at': state['scene_at'] + IGNORE_H * 3600})
        state['mood'] = clamp(state['mood'] - 1, -5, 5)
    logger.write({'type': 'ignored', 'user': user_id, 'ts': now, 'scene': state['scene']})
    state['scene'] = None
    state['scene_at'] = None


def run_rules(state, user_id, now):
    slot = slot_of(now)
    can_start = state['scene'] is None and not pending_sei(state, now)
    for fired in rules.evaluate(state, RULES, slot['name'], now, can_start):
        for a in fired['actions']:
            apply_action(state, a, now, slot, user_id)
        state['rule_log'] = (state['rule_log'] + [{'rule': fired['rule'], 'clock': timing.clock_text(now)}])[-20:]
        logger.write({'type': 'rule', 'user': user_id, 'ts': now, 'rule': fired['rule'],
                      'affection': state['affection'], 'mood': state['mood']})


def apply_action(state, a, now, slot, user_id=None):
    t = a['type']
    if t == 'feed':
        state['feed'].append({'id': uuid.uuid4().hex[:8], 'image': a['image'], 'text': a['text'],
                              'likes': rng.randint(1800, 5200), 'at': now})
    elif t == 'tweet':
        acc = CHARACTER['accounts'][a['author']]
        stats = [rng.randint(5, 300), rng.randint(20, 2000), rng.randint(500, 20000), rng.randint(5000, 200000)]
        state['timeline'].append(dict(acc, id=uuid.uuid4().hex[:8], text=a['text'], image=a.get('image'),
                                      stats=stats, at=now))
    elif t == 'note':
        state['notes'].append({'text': a['text'], 'at': now})
    elif t == 'mood':
        state['mood'] = clamp(state['mood'] + a['delta'], -5, 5)
    elif t == 'flag':
        if a['name'] not in state['flags']:
            state['flags'].append(a['name'])
    elif t == 'start_scene':
        start_scene(state, a['scene'], now, slot, user_id)


# ---------- 대화 ----------

def start_scene(state, scene_id, now, slot, user_id=None, lead=None):
    """장면 시작: 세이 대사를 뽑아서 '도착 시간'을 붙여 메시지 큐에 넣는다.

    lead: 장면 앞에 붙일 말(선택지에 대한 즉석 반응). scene_id 없이 lead만 보낼 수도 있다.
    왜 메시지에 도착 시간(at)을 붙이나:
      서버는 답장을 미리 다 만들어두고, 화면은 at이 지난 메시지만 보여준다.
      그래서 '입력 중…', 답장 지연, 새벽 읽씹이 타이머 없이 자연스럽게 된다.
    """
    scene = SCENES[scene_id] if scene_id else None
    lines, repeats = list(lead or []), 0
    if scene:
        if scene_id not in state['seen']:
            state['seen'].append(scene_id)
        state['seen_at'][scene_id] = now
        more, repeats = dialogue.render_bubbles(scene.get('sei'), state, slot['name'], rng)
        lines += more

    at = now + timing.reply_delay(state, slot, now)
    for text in lines:
        state['messages'].append({'from': 'sei', 'text': text, 'at': at})
        at += timing.bubble_gap(text)
    state['messages'] = state['messages'][-MAX_MESSAGES:]

    if scene:
        logger.write({'type': 'line', 'user': user_id, 'ts': now, 'scene': scene_id,
                      'count': len(lines), 'repeats': repeats, 'milestone': scene.get('milestone')})

    # 선택지가 있으면 대화가 이어지고, 없으면 세이 말로 끝난다
    if scene and dialogue.visible_choices(state, scene, slot['name']):
        state['scene'] = scene_id
        state['scene_at'] = at
    else:
        state['scene'] = None
        state['scene_at'] = None
    return lines


def openers(state, now):
    """지금 고를 수 있는 화제 3개. 시간대가 바뀌면 새로 뽑는다(점심엔 점심 얘기)."""
    slot = slot_of(now)
    box = state['openers']
    still = [o for o in box['list'] if dialogue.available(SCENES[o['scene']], state, slot['name'], now)]
    if box['slot'] != slot['name'] or not still:
        still = dialogue.pick_openers(state, SCENES, slot['name'], now, rng)
        box['slot'] = slot['name']
    box['list'] = still
    return still


def start_talk(state, user_id, index, real_now):
    now = tick(state, user_id, real_now)
    if state['scene'] or pending_sei(state, now):
        raise TurnError('세이랑 대화 중이에요')
    opts = openers(state, now)
    if not 0 <= index < len(opts):
        raise TurnError('없는 화제예요')
    pick = opts[index]
    slot = slot_of(now)
    state['messages'].append({'from': 'me', 'text': pick['text'], 'at': now})
    state['openers']['list'] = []  # 한 번 쓴 화제 목록은 버리고 다음에 새로 뽑는다
    start_scene(state, pick['scene'], now, slot, user_id)
    logger.write({'type': 'open', 'user': user_id, 'ts': now, 'slot': slot['name'],
                  'options': [o['scene'] for o in opts], 'chosen': pick['scene']})


class TurnError(Exception):
    pass


def choose(state, user_id, index, real_now):
    """핵심 턴: 선택 → 상태 변경 → 로그 → 다음 장면 → 규칙 검사."""
    t0 = time.perf_counter()
    now = tick(state, user_id, real_now)
    if not state['scene']:
        raise TurnError('진행 중인 대화가 없어요')
    if pending_sei(state, now):
        raise TurnError('세이가 아직 답장 중이에요')

    slot = slot_of(now)
    scene = SCENES[state['scene']]
    shown = dialogue.visible_choices(state, scene, slot['name'])
    if not 0 <= index < len(shown):
        raise TurnError('없는 선택지예요')
    choice = shown[index]

    before = snapshot(state)
    effects = dialogue.apply_choice(state, choice, now)
    state['messages'].append({'from': 'me', 'text': choice['text'], 'at': now})

    nxt = dialogue.next_scene_id(choice, state, slot['name'])
    lead, _ = dialogue.render_bubbles(choice.get('reply'), state, slot['name'], rng)
    reply = start_scene(state, nxt, now, slot, user_id, lead=lead) if (nxt or lead) else []
    if not reply:
        state['scene'] = None
        state['scene_at'] = None

    run_rules(state, user_id, now)

    # 학습 데이터 한 줄: '이 상태에서, 이 선택지들 중, 이걸 골랐고, 캐릭터는 이렇게 반응했다'
    logger.write({
        'type': 'turn', 'user': user_id, 'ts': now, 'slot': slot['name'],
        'scene': scene['id'], 'state_before': before,
        'choices': [c['text'] for c in shown], 'chosen': index, 'chosen_text': choice['text'],
        'effects': effects, 'next_scene': nxt, 'sei_reply': reply,
        'state_after': snapshot(state),
        'ms': round((time.perf_counter() - t0) * 1000, 2),
    })


def snapshot(state):
    return {'affection': state['affection'], 'mood': state['mood'],
            'memories': {k: v['value'] for k, v in state['memories'].items()},
            'flags': list(state['flags'])}


def mark_read(state, app, real_now):
    if app in APPS:
        state['last_read'][app] = timing.now_of(state, real_now)


def advance(state, user_id, minutes, real_now):
    """디버그: 가상 시계를 앞으로 돌린다. 시연 때 '밤이 되면 선톡 오는지' 바로 보여주기용."""
    state['clock_offset'] += max(0, min(minutes, 24 * 60)) * 60
    tick(state, user_id, real_now)


# ---------- 화면용 ----------

def mood_word(m):
    if m >= 3:
        return '기분 좋음'
    if m >= 1:
        return '기분 조금 좋음'
    if m > -1:
        return '보통'
    if m > -3:
        return '조금 별로'
    return '기분 안 좋음'


def view(state, user_id, real_now):
    now = tick(state, user_id, real_now)
    slot = slot_of(now)
    delivered = [m for m in state['messages'] if m['at'] <= now]
    pending = pending_sei(state, now)
    next_in = min(m['at'] for m in pending) - now if pending else None

    choices = None
    if state['scene'] and not pending:
        choices = [c['text'] for c in dialogue.visible_choices(state, SCENES[state['scene']], slot['name'])]
    can_start = state['scene'] is None and not pending
    topics = [o['text'] for o in openers(state, now)] if can_start else []

    lr = state['last_read']
    memo_items = ([{'text': v['memo'], 'at': v['at'], 'kind': 'memory'} for v in state['memories'].values()]
                  + [{'text': n['text'], 'at': n['at'], 'kind': 'note'} for n in state['notes']])
    unread = {
        'talk': sum(1 for m in delivered if m['from'] == 'sei' and m['at'] > lr['talk']),
        'feed': sum(1 for p in state['feed'] if p['at'] > lr['feed']),
        'timeline': sum(1 for p in state['timeline'] if p['at'] > lr['timeline']),
        'memo': sum(1 for x in memo_items if x['at'] > lr['memo']),
    }
    return {
        'clock': timing.clock_text(now),
        'character': {k: CHARACTER[k] for k in ('name', 'handle', 'avatar', 'bio', 'number')},
        'status': f"{slot['label']} · {mood_word(state['mood'])}",
        'messages': [{'from': m['from'], 'text': m['text'], 'clock': timing.clock_text(m['at'])} for m in delivered[-60:]],
        'typing': bool(pending) and next_in is not None and next_in < 3.5,
        'next_reply_in': round(next_in) if next_in is not None else None,
        'choices': choices,
        'can_start': can_start,
        'topics': topics,
        'feed': sorted(state['feed'], key=lambda p: -p['at']),
        'timeline': sorted(state['timeline'], key=lambda p: -p['at']),
        'memo': sorted(memo_items, key=lambda x: x['at']),
        'unread': unread,
        'debug': {
            'affection': state['affection'], 'mood': state['mood'], 'slot': slot['label'],
            'scene': state['scene'], 'flags': state['flags'],
            'memories': {k: v['value'] for k, v in state['memories'].items()},
            'rules': state['rule_log'][-8:], 'seen': len(state['seen']), 'total_scenes': len(SCENES),
        },
    }
