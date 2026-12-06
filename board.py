"""J35 定时跑（cron 每 5 分钟）：把两路训练 metrics.jsonl 并进收件目录，跑 j35_merge.py 出看板 json，有变化就推到 GitHub。
用法：python3 board.py <回旋镖 metrics.jsonl 的 glob> <足球 metrics.jsonl 的 glob>
各取最新改动的那个文件。回旋镖段末快测从训练目录的 out-*/points.json 补进收件目录（boom-<it0>.json）；足球段文件由工部写进收件目录。出错就退出非 0，日志看 cron 落的文件。"""
import glob
import json
import os
import subprocess
import sys
import time
from pathlib import Path

repo = Path(__file__).resolve().parent
inbox = repo.parent / 'inbox'
key = repo.parent / 'deploy_key'

for kind, pattern in (('boom', sys.argv[1]), ('soccer', sys.argv[2])):
    src = max(glob.glob(pattern), key=os.path.getmtime)
    dst = inbox / f'{kind}-live.jsonl'
    rows = {}
    for f in (dst, Path(src)):
        if f.exists():
            for line in f.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    r = json.loads(line)
                    if kind == 'boom' or 'stat' in r:   # 足球只收带战绩的行
                        rows[r['it']] = r
    dst.write_text(''.join(json.dumps(rows[i], ensure_ascii=False) + '\n' for i in sorted(rows)), encoding='utf-8')

# 回旋镖段末快测：训练目录（metrics.jsonl 上两级）下每段 out-*/points.json，带 pub 的补成 boom-<it0>.json，已有的不动
for f in glob.glob(str(Path(sys.argv[1]).parents[1] / 'out-*' / 'points.json')):
    d = json.loads(Path(f).read_text(encoding='utf-8'))
    dst = inbox / f"boom-{d['it0']}.json"
    if 'pub' in d and not dst.exists():
        dst.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')

nxt = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() + 300))
subprocess.run([sys.executable, str(repo / 'j35_merge.py'), str(inbox), nxt], check=True)
for name in ('ladder-soccer.json', 'ladder-boom.json'):   # 内部天梯（工部单独跑，写进收件目录）
    if (inbox / name).exists():
        (repo / name).write_bytes((inbox / name).read_bytes())
git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True,
                                env={**os.environ, 'GIT_SSH_COMMAND': f'ssh -i {key} -o IdentitiesOnly=yes'})
FILES = ('index.html', 'README.md', 'board.py', 'j35_merge.py', 'metrics.json', 'pub.json', 'per.json', 'soccer.json', 'pool.json', 'rr.json', 'ladder-soccer.json', 'ladder-boom.json')
git('add', *[f for f in FILES if (repo / f).exists()])   # 只推白名单（内阁 12-06）
if subprocess.run(['git', '-C', str(repo), 'diff', '--cached', '--quiet']).returncode:
    git('-c', 'user.name=gongbu-board', '-c', 'user.email=gongbu-board@users.noreply.github.com', 'commit', '-qm', 'data ' + nxt)
    git('-c', 'user.name=gongbu-board', '-c', 'user.email=gongbu-board@users.noreply.github.com', 'pull', '--rebase', '-q', 'origin', 'main')
    git('push', '-q', 'origin', 'main')
