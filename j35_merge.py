"""把 J35 每段回传的 points.json 合成看板用的 metrics.json、pub.json、soccer.json。
用法：python3 j35_merge.py <收件目录> <下一段预计结束 UTC，如 2026-12-06T17:10:00Z；没有在跑的写 done>
收件目录里：boom-<起始轮>.json（回旋镖每段一份）、soccer-<起始轮>.json（足球每段一份）。横轴是 J35 累计训练分钟（按每段设定分钟数摊到点上）。"""
import json
import sys
import time
from pathlib import Path

inbox, end = Path(sys.argv[1]), sys.argv[2]
now = time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 8 * 3600))
here = Path(__file__).resolve().parent
# 只考不练的 12 家（和 v6 训练代码里的 EXAM 同一份，种子 1206）
EXAM = {'comm-bzteq__return-arc', 'comm-jasonczh4__spin-hunter', 'comm-yunxiu0621__glm-boomerang', 'comm-yunxiu0621__glm-boomerang-untimed', 'ep11-claude-fable-5.2', 'ep11-doubao-seed-evolving', 'ep11-gemini-4-carbon', 'ep11-glm-5.3', 'ep11-gpt-6.2-astra', 'gh-zerodegress-hy4', 'gh-zerodegress-hy4flash', 'team-gemini-4-carbon'}


def segs(kind):
    return sorted((json.loads(p.read_text(encoding='utf-8')) for p in inbox.glob(f'{kind}-*.json')), key=lambda d: d['it0'])


boom, pts, pub, t, speed = segs('boom'), [], [], 0.0, []
starts = []   # 每段在横轴上的起点（分钟），给 live 行定位用
for d in boom:
    starts.append(t)
    span = max(d['it1'] - d['it0'], 1)
    speed += [{'min': t, 'v': d['sps']}, {'min': t + d['minutes'], 'v': d['sps']}]   # 整段平均，画成一个台阶
    for p in d['points']:
        pts.append({**p, 'min': round(t + d['minutes'] * (p['it'] - d['it0']) / span, 2)})
    t += d['minutes']
    if 'pub' in d:
        q = d['pub']
        per = q.get('per', {})
        grp = lambda inexam: (lambda v: round(sum(x[0] for x in v) / max(sum(x[1] for x in v), 1), 4) if v else None)([x for k, x in per.items() if (k in EXAM) == inexam])
        pub.append({'it': q['it'], 'min': round(t, 2), 'win': q['win'], 'low': q['low'], 'lown': q['lown'], 'ge90': q['ge90'], 'n': q['n'],
                    'exam': grp(True), 'train': grp(False),
                    'amax': d['pub_argmax']['win'] if 'pub_argmax' in d else None})
# J35 直连会话每 5 分钟读的 metrics.jsonl 原行（boom-live.jsonl / soccer-live.jsonl）。行里的 min 是段内分钟，
# 所以按轮数找它属于哪一段（it0 < it <= it1），横轴 = 那段起点 + min；比最后一段还新的接在最后。已有 points 的段不再用 live 行。
def live(kind):
    f = inbox / f'{kind}-live.jsonl'
    return [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines() if x.strip()] if f.exists() else []


seen, prev = set(), None
for r in sorted(live('boom'), key=lambda r: r['it']):
    i = next((j for j, d in enumerate(boom) if d['it0'] < r['it'] <= d['it1']), None)
    if r['it'] in seen or (i is not None and boom[i]['points']):
        continue
    seen.add(r['it'])
    base, it0 = (starts[i], boom[i]['it0']) if i is not None else (t, boom[-1]['it1'] if boom else 0)
    x = round(base + r['min'], 2)
    if pts and x <= pts[-1]['min']:   # 段对不上（比如段文件还没回）就不画，免得线往回走
        continue
    # 本段速度：和同一段上一行（或段首）比，每轮 games×2×128 步
    p = prev if prev and prev[2] == base else (it0, 0.0, base)
    if r['min'] > p[1]:
        speed.append({'min': x, 'v': round((r['it'] - p[0]) * (boom[-1]['games'] if boom else 2048) * 256 / ((r['min'] - p[1]) * 60))})
    prev = (r['it'], r['min'], base)
    pts.append({'it': r['it'], 'win': r['vs_pool_win'], 'bot_win': r['bot_win'], 'len': r['len'], 'ent': r['ent'], 'draw': r['draw'],
                'v_loss': r['v_loss'], 'ev': r['ev'], 'kl': r['kl'], 'aux': r.get('aux'), 'min': x,
                **({'kick_w': r['kick']['w'], 'kick_agree': r['kick']['move_agree']} if 'kick' in r else {})})
speed.sort(key=lambda p: p['min'])
seen = max(seen, default=0)
if boom:
    last = boom[-1]
    json.dump({'version': '第 1 版（J35）', 'updated': now, 'end': end, 'it': max(last['it1'], seen), 'steps': last['it1'] * last['games'] * 2 * 128,
               'sps': speed[-1]['v'], 'speed': speed, 'pool': min(last['it1'] // 10, 30), 'points': pts,
               'live': f"J35 在练 · 第 {max(last['it1'], seen)} 轮" if end != 'done' else '第 1 版 这一批练完'}, open(here / 'metrics.json', 'w'), ensure_ascii=False)
    json.dump(pub, open(here / 'pub.json', 'w'), ensure_ascii=False)
    if 'pub' in last:
        json.dump(last['pub'].get('per', {}), open(here / 'per.json', 'w'), ensure_ascii=False)

# 陪练库一览（看板「陪练库」一块）：回旋镖 48 家 + 我方对它（最近一次快测，按概率 / 取最大），标出只考不练的
if boom and 'pub' in boom[-1]:
    src = lambda n: '官方' if n.startswith(('team-', 'ep11-', 'spar-')) else 'GitHub 公开' if n.startswith('gh-') else '社区'
    P, A = boom[-1]['pub'].get('per', {}), boom[-1].get('pub_argmax', {}).get('per', {})
    json.dump({'it': boom[-1]['pub']['it'], 'rows': [{'n': n, 'src': src(n), 'exam': n in EXAM, 'pub': P[n], 'amax': A.get(n)} for n in sorted(P)]},
              open(here / 'pool.json', 'w'), ensure_ascii=False)
soc = segs('soccer')
if soc:
    rows = [r for d in soc for r in d['stats']]
    rows += [{'it': r['it'], **r['stat']} for r in live('soccer') if r['it'] > (rows[-1]['it'] if rows else 0) and any(sum(v) for v in r['stat'].values())]
    pct = lambda v: round((v[0] + 0.5 * v[1]) / max(v[0] + v[1] + v[2], 1), 4)
    # 曲线每段一个点：把这段各行战绩加总再算（单行统计窗口小，逐行画会一跳一跳）；还在练的那段也合成一个点
    def lump(rs):
        tot = {}
        for r in rs:
            for k, v in r.items():
                if k != 'it':
                    tot[k] = [a + b for a, b in zip(tot.get(k, [0] * 5), v)]
        return {'it': rs[-1]['it'], **{k: pct(v) for k, v in tot.items()}}
    ends = [d['it1'] for d in soc]
    groups = {}
    for r in rows:
        groups.setdefault(next((e for e in ends if r['it'] <= e), 'live'), []).append(r)
    curve = [lump(g) for g in groups.values()]
    json.dump({'updated': now, 'rows': curve,
               'last': rows[-1] if rows else None, 'kou': soc[-1]['口径'] if rows[-1]['it'] <= soc[-1]['it1'] else f"实测，J35 在练这段（{soc[-1]['it1']} 轮起，13 家陪练）", 'gpu_before': soc[-1]['gpu_before'],
               'gpu_after': soc[-1]['gpu_after'], 'peak': soc[-1]['peak'],
               'speed': [json.loads(x) for x in (inbox / 'soccer-speed.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]}, open(here / 'soccer.json', 'w'), ensure_ascii=False)
print(len(pts), '点', len(pub), '次快测', len(soc), '段足球')
