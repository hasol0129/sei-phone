"""학습 로그(JSON Lines)에서 지표 뽑기.

사용: python scripts/metrics.py data/turn_logs.jsonl
"""
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load(path):
    with Path(path).open(encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def summarize(records):
    turns = [r for r in records if r['type'] == 'turn']
    lines = [r for r in records if r['type'] == 'line']
    rules = [r for r in records if r['type'] == 'rule']
    ignored = [r for r in records if r['type'] == 'ignored']
    opens = [r for r in records if r['type'] == 'open']
    users = {r['user'] for r in records if r.get('user')}

    total_lines = sum(r['count'] for r in lines)
    repeats = sum(r['repeats'] for r in lines)
    reached = defaultdict(set)
    for r in lines:
        if r.get('milestone'):
            reached[r['milestone']].add(r['user'])

    choice_dist = defaultdict(Counter)
    for t in turns:
        choice_dist[t['scene']][t['chosen_text']] += 1

    ms = sorted(t['ms'] for t in turns)
    return {
        '유저 수': len(users),
        '턴 수': len(turns),
        '대사 반복률(%)': round(repeats / total_lines * 100, 2) if total_lines else 0,
        '무반응 턴 비율(%)': round(sum(1 for t in turns if not t['sei_reply']) / len(turns) * 100, 1) if turns else 0,
        '경기 초대 도달률(%)': round(len(reached['invite']) / len(users) * 100, 1) if users else 0,
        '초대 수락률(%)': round(len(reached['invite_yes']) / max(1, len(reached['invite'])) * 100, 1),
        '엔딩 도달률(%)': round(len(reached['ending']) / len(users) * 100, 1) if users else 0,
        '대화 식음(읽씹) 횟수': len(ignored),
        '화제 선택 분포': dict(Counter(r['chosen'] for r in opens).most_common(8)),
        '턴 처리 시간 평균(ms)': round(statistics.mean(ms), 2) if ms else 0,
        '턴 처리 시간 p95(ms)': ms[int(len(ms) * 0.95) - 1] if ms else 0,
        '규칙 발동 횟수': dict(Counter(r['rule'] for r in rules)),
        '선택 분포(장면별)': {k: dict(v) for k, v in choice_dist.items()},
    }


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else 'data/turn_logs.jsonl'
    print(json.dumps(summarize(load(path)), ensure_ascii=False, indent=2))
