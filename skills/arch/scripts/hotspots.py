#!/usr/bin/env python3
"""变更热区侦察：按模块/文件统计 git 提交频率与最近改动时间（寄生稳定度判据）。

只读侦察：不写任何文件，结果打印到 stdout。需要项目根是 git 仓库。
用法：python hotspots.py <项目根> [--since 6.months] [--top 20]
"""
import argparse
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'out', 'target',
             'coverage', '__pycache__', '.venv', 'venv', 'env', '.idea', '.vscode',
             'vendor', 'migrations'}


def git_name_only(root, since):
    cmd = ['git', '-c', 'core.quotepath=false', 'log', '--name-only', '--pretty=format:@%ct']
    if since:
        cmd.insert(2, f'--since={since}')
    try:
        r = subprocess.run(cmd, cwd=root, capture_output=True, timeout=120)
    except FileNotFoundError:
        sys.exit('git not found in PATH')
    except subprocess.TimeoutExpired:
        sys.exit('git log timed out (repo too large?)')
    if r.returncode != 0:
        sys.exit('git log failed: ' + r.stderr.decode('utf-8', errors='replace')[:200])
    return r.stdout.decode('utf-8', errors='replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('--since', default=None, help='如 6.months / 2025-01-01')
    ap.add_argument('--top', type=int, default=20)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not (root / '.git').exists():
        sys.exit(f'not a git repo: {root}')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    file_churn = Counter()
    file_last = {}
    module_churn = Counter()
    module_last = {}
    commits = 0
    cur_ts = None
    for line in git_name_only(root, args.since).splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('@'):
            cur_ts = int(line[1:])
            commits += 1
            continue
        parts = Path(line).parts
        if not parts or any(p in SKIP_DIRS for p in parts[:-1]):
            continue
        mod = parts[0] if len(parts) > 1 else '(root)'
        if mod.startswith('.') or mod.endswith('.egg-info'):
            continue
        file_churn[line] += 1
        if cur_ts and cur_ts > file_last.get(line, 0):
            file_last[line] = cur_ts
        mod = parts[0] if len(parts) > 1 else '(root)'
        module_churn[mod] += 1
        if cur_ts and cur_ts > module_last.get(mod, 0):
            module_last[mod] = cur_ts

    if not commits:
        sys.exit('no commits matched (empty history or --since too narrow)')
    total = sum(module_churn.values())
    fmt = lambda ts: datetime.fromtimestamp(ts).strftime('%Y-%m-%d') if ts else '-'
    print(f'# 变更热区 · {root.name}'
          f'（since={args.since or "全部历史"}，commits={commits}）\n')
    print('## 模块热度（文件次序=被改动次数，% 为占全部改动比重）')
    for mod, c in module_churn.most_common(args.top):
        print(f'- {mod}: {c} 次 ({c * 100 // total}%)，最近 {fmt(module_last[mod])}')
    print(f'\n## 文件热度 TOP {args.top}')
    for f, c in file_churn.most_common(args.top):
        print(f'- {f}: {c} 次，最近 {fmt(file_last[f])}')


if __name__ == '__main__':
    main()
