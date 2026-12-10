"""조건 검사기.

장면, 대사, 선택지, 이벤트 규칙이 전부 같은 조건 문법을 쓴다.
왜: 조건 문법을 하나로 통일해야 콘텐츠(JSON)를 쓰는 사람이 규칙 하나만 외우면 되고,
    엔진 쪽도 검사 함수를 하나만 테스트하면 된다.

지원 키
  affection_min / affection_max : 호감도 범위
  mood_min / mood_max           : 기분 범위
  slot / not_slot               : 하루 스케줄 구간 이름 목록 (예: ['night', 'free'])
  memory / no_memory            : 기억 키가 있어야 함 / 없어야 함
  memory_is                     : 기억 값이 정확히 일치 (예: {'fav_drink': '딸기우유'})
  memory_older_h                : 기억이 생긴 지 N시간 지남 (예: {'fav_drink': 6})
                                  왜: 방금 알려준 걸 바로 '기억났다'고 하면 어색해서.
  flag / no_flag                : 진행 플래그가 있어야 함 / 없어야 함
"""


def check(cond, state, slot_name):
    if not cond:
        return True

    a = state['affection']
    m = state['mood']
    mem = state['memories']
    flags = state['flags']

    if a < cond.get('affection_min', -999) or a > cond.get('affection_max', 999):
        return False
    if m < cond.get('mood_min', -999) or m > cond.get('mood_max', 999):
        return False
    if 'slot' in cond and slot_name not in cond['slot']:
        return False
    if slot_name in cond.get('not_slot', []):
        return False
    if any(k not in mem for k in cond.get('memory', [])):
        return False
    if any(k in mem for k in cond.get('no_memory', [])):
        return False
    for k, v in cond.get('memory_is', {}).items():
        if mem.get(k, {}).get('value') != v:
            return False
    for k, h in cond.get('memory_older_h', {}).items():
        if k not in mem or state.get('now', 0) - mem[k]['at'] < h * 3600:
            return False
    if any(f not in flags for f in cond.get('flag', [])):
        return False
    if any(f in flags for f in cond.get('no_flag', [])):
        return False
    return True
