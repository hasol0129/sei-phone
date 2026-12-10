"""이벤트 규칙 엔진: '이 조건이면 → 이걸 한다'.

규칙 구조 (content/rules.json)
  id        : 규칙 이름
  when      : 조건 (conditions.check 문법)
  once      : True면 평생 한 번만 (기본 True)
  cooldown_h: once=False일 때 다시 발동하기까지 최소 시간
  actions   : 할 일 목록
     feed      {image, text}          피드에 게시물
     tweet     {author, text}         타임라인에 글 (author는 character.json의 accounts 키)
     note      {text}                 메모 앱에 한 줄
     mood      {delta}                기분 변화
     flag      {name}                 플래그 추가
     start_scene {scene}              세이가 먼저 말 걸기(선톡). 진행 중 대화가 없을 때만

왜 규칙을 코드가 아니라 데이터로 두나:
  '호감도 40 넘으면 경기 초대' 같은 기획 변경이 생겨도 JSON만 고치면 되고,
  나중에 이 규칙들 자체가 모델에게 줄 '캐릭터 행동 정책'이 된다.
"""
from .conditions import check
from .dialogue import fill_memory


def due(rule, state, now):
    fired = state['fired_rules'].get(rule['id'])
    if fired is None:
        return True
    if rule.get('once', True):
        return False
    return now - fired >= rule.get('cooldown_h', 24) * 3600


def evaluate(state, rules, slot_name, now, can_start_scene):
    """발동할 규칙을 찾아 액션 목록을 돌려준다.

    실제 적용(게시물 추가, 선톡 큐잉)은 game.py가 한다.
    왜 나눴나: 규칙 판단(순수 로직)과 상태 변경을 분리해야 테스트가 쉽다.
    """
    out = []
    for rule in rules:
        if not due(rule, state, now) or not check(rule.get('when'), state, slot_name):
            continue
        actions = rule['actions']
        # 선톡은 이미 대화 중이면 미룬다 (대화 중에 갑자기 다른 얘기 하면 어색하니까)
        if any(a['type'] == 'start_scene' for a in actions) and not can_start_scene:
            continue
        state['fired_rules'][rule['id']] = now
        if any(a['type'] == 'start_scene' for a in actions):
            can_start_scene = False
        filled = []
        for a in actions:
            a = dict(a)
            if 'text' in a:
                a['text'] = fill_memory(a['text'], state['memories'])
            filled.append(a)
        out.append({'rule': rule['id'], 'actions': filled})
    return out
