"""대화 엔진: 화제 고르기 → 대사 고르기 → 선택지 효과 적용 → 다음 장면.

장면(scene) 구조 (content/scenes.json)
  id        : 장면 이름
  opener    : True면 유저가 '화제'로 고를 수 있는 장면
  user      : opener일 때 유저가 보내는 첫마디 후보 (화제 칩에 보이는 글)
  repeat    : True면 여러 번 나와도 됨 (기본은 한 번 본 장면은 다시 안 나옴)
  cooldown_h: repeat 장면이 다시 나오기까지 최소 시간 (기본 4)
  weight    : 후보가 여러 개일 때 뽑힐 비중
  when      : 이 장면이 나올 수 있는 조건 (conditions.check 문법)
  sei       : 세이 말풍선 목록. 말풍선 하나 = '대사 후보 목록'
              또는 {'if': 조건, 'lines': [...]} → 조건 맞을 때만 보내는 말풍선
  choices   : 유저 선택지 (최대 3개 노출)
  milestone : 지표용 표시 (예: 'invite' = 경기 초대 루트 도달)

선택지(choice) 구조
  text, if(노출 조건), affection, mood, remember{key,value,memo}, flag
  reply : 고른 직후 세이의 짧은 반응 (말풍선 목록). 왜: 모든 선택에 대답이 와야 대화가 안 끊겨 보인다.
  next  : 이어질 장면 id, 또는 [{'if': 조건, 'to': 장면id}, ...] 분기
"""
import random
import re

from .conditions import check

RECENT_LIMIT = 12   # 최근 대사 기억 개수. 이 안에 있는 대사는 다시 안 고른다.
MEM_PATTERN = re.compile(r'\{(\w+)\}')


def weighted_pick(items, rng):
    weights = [it.get('weight', 1) for it in items]
    return rng.choices(items, weights=weights, k=1)[0]


def available(scene, state, slot_name, now):
    """이 장면을 지금 화제로 꺼낼 수 있나."""
    if not scene.get('opener') or not check(scene.get('when'), state, slot_name):
        return False
    if not scene.get('repeat'):
        return scene['id'] not in state['seen']
    last = state['seen_at'].get(scene['id'])
    return last is None or now - last >= scene.get('cooldown_h', 4) * 3600


def pick_openers(state, scenes, slot_name, now, rng=random, k=3):
    """유저에게 보여줄 화제 3개 고르기.

    왜 화제를 유저가 고르게 했나:
      예전엔 유저가 '심심해'라고 보내도 세이가 랜덤 장면(예: 슛 연습 자랑)으로 답해서 대화가 엇나갔다.
      이제 '유저 첫마디'와 '세이 대답'이 한 장면 안에 같이 있어서 앞뒤가 항상 맞는다.
    새 이야기(안 본 장면)를 먼저 채우고, 남는 자리는 잡담(repeat)으로 채운다.
    """
    cands = [s for s in scenes.values() if available(s, state, slot_name, now)]
    fresh = [s for s in cands if not s.get('repeat')]
    small = [s for s in cands if s.get('repeat')]
    out = []
    for pool in (fresh, small):
        pool = list(pool)
        while pool and len(out) < k:
            s = weighted_pick(pool, rng)
            pool.remove(s)
            out.append({'scene': s['id'], 'text': rng.choice(s['user'])})
    return out


def fill_memory(text, memories):
    """대사 속 {키} 자리를 기억 값으로 채운다. '너 {fav_drink} 좋아한다며' → '너 딸기우유 좋아한다며'"""
    return MEM_PATTERN.sub(lambda m: memories.get(m.group(1), {}).get('value', '그거'), text)


def pick_line(variants, state, slot_name, rng=random):
    """말풍선 하나에 대한 대사 후보 중 하나 고르기.

    1) 조건(if) 맞는 후보만
    2) 최근에 쓴 대사는 제외 (전부 최근이면 어쩔 수 없이 허용)
    3) 비중 랜덤
    """
    if isinstance(variants, str):
        variants = [variants]
    norm = [{'text': v} if isinstance(v, str) else v for v in variants]
    ok = [v for v in norm if check(v.get('if'), state, slot_name)] or norm
    fresh = [v for v in ok if v['text'] not in state['recent_lines']]
    chosen = weighted_pick(fresh or ok, rng)

    state['recent_lines'] = (state['recent_lines'] + [chosen['text']])[-RECENT_LIMIT:]
    repeated = not fresh  # 지표: 반복 대사를 쓸 수밖에 없었던 경우
    return fill_memory(chosen['text'], state['memories']), repeated


def render_bubbles(bubbles, state, slot_name, rng=random):
    """말풍선 목록을 실제 문장으로. (텍스트 목록, 반복 횟수) 반환"""
    lines, repeats = [], 0
    for bubble in bubbles or []:
        if isinstance(bubble, dict):
            # 조건부 말풍선: 호감도 높을 때만 한 마디 더 하는 식
            if not check(bubble.get('if'), state, slot_name):
                continue
            bubble = bubble['lines']
        text, rep = pick_line(bubble, state, slot_name, rng)
        lines.append(text)
        repeats += rep
    return lines, repeats


def visible_choices(state, scene, slot_name):
    """지금 보여줄 선택지 (if 조건 통과한 것 최대 3개)."""
    return [c for c in scene.get('choices', []) if check(c.get('if'), state, slot_name)][:3]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def apply_choice(state, choice, now):
    """선택지 효과를 상태에 반영. 바뀐 내용을 dict로 돌려준다(로그용)."""
    da = choice.get('affection', 0)
    dm = choice.get('mood', 0)
    state['affection'] = clamp(state['affection'] + da, 0, 100)
    state['mood'] = clamp(state['mood'] + dm, -5, 5)

    effects = {'affection': da, 'mood': dm}
    rem = choice.get('remember')
    if rem:
        state['memories'][rem['key']] = {'value': rem['value'], 'memo': rem.get('memo', rem['value']), 'at': now}
        effects['remember'] = rem['key']
    if choice.get('flag') and choice['flag'] not in state['flags']:
        state['flags'].append(choice['flag'])
        effects['flag'] = choice['flag']
    return effects


def next_scene_id(choice, state, slot_name):
    nxt = choice.get('next')
    if isinstance(nxt, list):
        for branch in nxt:
            if check(branch.get('if'), state, slot_name):
                return branch['to']
        return None
    return nxt
