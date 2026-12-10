"""가상 유저 시뮬레이션: 사람 대신 봇 유저 N명이 며칠 동안 세이랑 대화한다.

왜 필요한가:
  실사용자를 모으기 전에도 '엔진이 의도대로 도는지'를 숫자로 확인할 수 있다.
  예) 친절하게 답하는 유저는 초대 루트에 몇 %나 도달하나? 대사 반복률은 몇 %인가?

사용: python scripts/simulate.py --users 200 --days 3
결과 로그: data/sim_logs.jsonl (실제 로그와 섞이지 않게 분리)
"""
import argparse
import os
import random
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('SEI_LOG_PATH', str(ROOT / 'data' / 'sim_logs.jsonl'))

from app import game  # noqa: E402
from app.engine import logger, timing  # noqa: E402
from scripts.metrics import load, summarize  # noqa: E402

# 성향별 선택 방식: kind=호감도 오르는 선택 선호, random=아무거나, rude=깎이는 선택 선호
POLICIES = ('kind', 'random', 'rude')


def pick(state, policy, now, rng):
    slot = game.slot_of(timing.now_of(state, now))
    scene = game.SCENES[state['scene']]
    shown = game.dialogue.visible_choices(state, scene, slot['name'])
    if policy == 'random':
        return rng.randrange(len(shown))
    key = (lambda c: c.get('affection', 0)) if policy == 'kind' else (lambda c: -c.get('affection', 0))
    best = max(range(len(shown)), key=lambda i: key(shown[i]) + rng.random())  # 동점이면 랜덤
    return best


def run_user(uid, policy, days, rng):
    start = datetime(2026, 12, 7, 18, 0, tzinfo=timing.KST).timestamp()
    now = start
    state = game.new_state(now)
    end = start + days * 86400
    while now < end:
        v = game.view(state, uid, now)
        if v['choices']:
            if policy == 'random' and rng.random() < 0.1:
                now += rng.uniform(6, 10) * 3600  # 가끔 읽씹 (대화 식는 로직 확인용)
                continue
            game.choose(state, uid, pick(state, policy, now, rng), now)
            now += rng.uniform(5, 60)            # 답장 고르는 데 걸리는 시간
        elif v['topics'] and rng.random() < 0.3:
            game.start_talk(state, uid, rng.randrange(len(v['topics'])), now)
            now += 1
        elif v['next_reply_in'] is not None:
            now += v['next_reply_in'] + 1         # 답장 올 때까지 기다림
        else:
            now += rng.uniform(1, 4) * 3600       # 폰 내려놓고 몇 시간 뒤 다시 봄


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--users', type=int, default=150)
    ap.add_argument('--days', type=int, default=3)
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()

    logger.LOG_PATH.unlink(missing_ok=True)
    rng = random.Random(args.seed)
    game.rng.seed(args.seed)
    by_policy = {}
    for i in range(args.users):
        policy = POLICIES[i % 3]
        uid = f'sim-{policy}-{i:04d}'
        by_policy.setdefault(policy, []).append(uid)
        run_user(uid, policy, args.days, rng)

    records = load(logger.LOG_PATH)
    print('[전체]')
    for k, v in summarize(records).items():
        if k not in ('선택 분포(장면별)',):
            print(f'  {k}: {v}')
    print('\n[성향별]')
    for policy, uids in by_policy.items():
        sub = summarize([r for r in records if r.get('user') in set(uids)])
        print(f"  {policy:6s} 초대 도달 {sub['경기 초대 도달률(%)']}% · 수락 {sub['초대 수락률(%)']}% · "
              f"엔딩 {sub['엔딩 도달률(%)']}% · 대사 반복률 {sub['대사 반복률(%)']}% · 턴 {sub['턴 수']}")


if __name__ == '__main__':
    main()
