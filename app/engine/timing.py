"""시간 관련 계산: 지금이 하루 중 어느 구간인지, 답장을 얼마나 늦게 보낼지.

왜 실제 시간(한국 시간)을 쓰나: 밤에 들어가면 세이도 밤 모드라서 '진짜 폰'처럼 느껴진다.
데모할 때는 clock_offset(디버그 시간 이동)으로 원하는 시간대를 만들 수 있다.
"""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo('Asia/Seoul')

# 전체 지연에 곱하는 값. 데모 때 SEI_DELAY_SCALE=0.2 처럼 줄일 수 있다.
DELAY_SCALE = float(os.getenv('SEI_DELAY_SCALE', '1'))
TYPE_SPEED = 0.09   # 글자당 타이핑 시간(초)
MIN_GAP = 0.9       # 말풍선 사이 최소 간격(초)


def now_of(state, real_now):
    return real_now + state.get('clock_offset', 0)


def slot_at(ts, schedule):
    hour = datetime.fromtimestamp(ts, KST).hour
    for s in schedule:
        if s['start'] <= hour < s['end']:
            return s
    return schedule[-1]


def seconds_until_hour(ts, hour):
    """ts 이후 처음 오는 hour시 정각까지 남은 초."""
    dt = datetime.fromtimestamp(ts, KST)
    target = dt.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= dt:
        target += timedelta(days=1)
    return (target - dt).total_seconds()


def reply_delay(state, slot, ts):
    """첫 답장까지 걸리는 시간(초).

    자는 시간: 아예 답이 없다가 일어나는 시간에 몰아서 온다(읽씹 느낌).
    그 외: 구간 기본값 × 호감도/기분 보정.
      호감도가 높을수록, 기분이 좋을수록 빨리 답한다.
      기분이 -3 이하면 '삐짐' → 2.5배 느리게. 숫자를 안 보여줘도 유저가 눈치챈다.
    """
    if slot.get('asleep'):
        return seconds_until_hour(ts, slot['end'])

    factor = 1.6 - state['affection'] / 100 - state['mood'] * 0.06
    factor = max(0.3, min(2.0, factor))
    if state['mood'] <= -3:
        factor *= 2.5
    return slot['base_delay'] * factor * DELAY_SCALE


def bubble_gap(text):
    """다음 말풍선까지 간격. 긴 말일수록 치는 데 오래 걸린다.
    왜: 간격이 전부 똑같으면 기계가 보내는 티가 난다."""
    return max(MIN_GAP, len(text) * TYPE_SPEED) * min(1.0, DELAY_SCALE * 5)


def clock_text(ts):
    return datetime.fromtimestamp(ts, KST).strftime('%H:%M')
