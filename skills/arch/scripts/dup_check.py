#!/usr/bin/env python3
"""重复/镜像检测：内容完全重复（hash 分组）+ 同名跨层（镜像嫌疑）。

镜像副本必然漂移——侦察到就必须点名，处置只有收编或出仓。
只读侦察：不写任何文件，结果打印到 stdout。
用法：python dup_check.py <项目根> [--min-lines 10]
"""
import argparse
import hashlib
import os
import sys
from collections import defaultdict
from pathlib import Path

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'out', 'target',
             'coverage', '__pycache__', '.venv', 'venv', 'env', '.idea', '.vscode',
             'vendor', 'migrations'}
EXTS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'}
GENERIC_STEMS = {'__init__', 'index', 'mod', 'main', 'setup', 'conftest', 'app'}


def list_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if Path(fn).suffix.lower() in EXTS:
                out.append(Path(dirpath) / fn)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('--min-lines', type=int, default=10)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        sys.exit(f'not a directory: {root}')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    by_hash = defaultdict(list)
    by_stem = defaultdict(set)
    stem_paths = defaultdict(list)
    n_files = 0
    for p in list_files(root):
        try:
            raw = p.read_bytes()
        except OSError:
            continue
        n_files += 1
        lines = raw.count(b'\n') + 1
        if lines >= args.min_lines:
            h = hashlib.md5(raw).hexdigest()
            by_hash[h].append((p, lines))
        stem = p.stem.lower()
        if stem in GENERIC_STEMS:
            continue
        layer = p.relative_to(root).parts[0] if len(p.relative_to(root).parts) > 1 else '(root)'
        by_stem[stem].add(layer)
        stem_paths[stem].append(p.relative_to(root).as_posix())

    dup_groups = [v for v in by_hash.values() if len(v) > 1]
    print(f'# 重复检测 · {root.name}（{n_files} 文件，内容重复阈值 ≥{args.min_lines} 行）\n')

    print(f'## 内容完全重复：{len(dup_groups)} 组')
    for group in sorted(dup_groups, key=lambda g: -g[0][1])[:15]:
        lines = group[0][1]
        paths = ' == '.join(p.relative_to(root).as_posix() for p, _ in sorted(group))
        print(f'- [{lines} 行] {paths}')
    if not dup_groups:
        print('- 无')

    mirror_groups = {s: v for s, v in by_stem.items() if len(v) > 1}
    print(f'\n## 同名跨层（镜像嫌疑）：{len(mirror_groups)} 组')
    for stem in sorted(mirror_groups):
        paths = ' | '.join(stem_paths[stem])
        print(f'- {stem}: {paths}')
    if not mirror_groups:
        print('- 无')


if __name__ == '__main__':
    main()
