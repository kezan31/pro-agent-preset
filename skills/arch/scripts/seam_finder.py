#!/usr/bin/env python3
"""接缝侦察：按领域关键词给候选宿主模块排序，并展示其公开面（签名级）。

寄生决策工具——"找最像的现有模块照抄骨架"的定位器。
只读侦察：不写任何文件，结果打印到 stdout。
用法：python seam_finder.py <项目根> <关键词...> [--max 12]
"""
import argparse
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'out', 'target',
             'coverage', '__pycache__', '.venv', 'venv', 'env', '.idea', '.vscode',
             'vendor', 'migrations'}
PY_EXT = {'.py'}
JS_EXT = {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'}
EXTS = PY_EXT | JS_EXT

PY_CLASS = re.compile(r'^\s*class\s+(\w+)', re.M)
PY_DEF = re.compile(r'^\s*(?:async\s+)?def\s+(\w+)\s*\(([^)]*)', re.M)
JS_SURF = re.compile(r'^\s*(?:export\s+)?(?:default\s+)?class\s+(\w+)', re.M)
JS_FUNC = re.compile(r'^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)', re.M)
JS_EXPORT = re.compile(r'^\s*export\s+(?:const|let|var|type|interface)\s+(\w+)', re.M)

MAX_FILE_BYTES = 1_000_000
MAX_SURFACE_LINES = 12


def list_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if Path(fn).suffix.lower() in EXTS:
                out.append(Path(dirpath) / fn)
    return sorted(out)


def surface_of(p, text):
    lines = []
    if p.suffix in PY_EXT:
        for m in PY_CLASS.finditer(text):
            lines.append(f'class {m.group(1)}')
        for m in PY_DEF.finditer(text):
            args = re.sub(r'\s+', ' ', m.group(2)).strip()
            if len(args) > 72:
                args = args[:69] + '...'
            lines.append(f'def {m.group(1)}({args})')
    else:
        for m in JS_SURF.finditer(text):
            lines.append(f'class {m.group(1)}')
        for m in JS_FUNC.finditer(text):
            args = re.sub(r'\s+', ' ', m.group(2)).strip()
            if len(args) > 72:
                args = args[:69] + '...'
            lines.append(f'function {m.group(1)}({args})')
        for m in JS_EXPORT.finditer(text):
            lines.append(f'export {m.group(1)}')
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('keywords', nargs='+')
    ap.add_argument('--max', type=int, default=12)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        sys.exit(f'not a directory: {root}')
    kws = [k.lower() for k in args.keywords]
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    scored = []
    for p in list_files(root):
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
            text = p.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        low = text.lower()
        rel = p.relative_to(root).as_posix().lower()
        name_hits = sum(2 for k in kws if k in Path(rel).stem.lower())
        path_hits = sum(1 for k in kws if k in rel)
        content_hits = sum(min(low.count(k), 30) for k in kws)
        score = name_hits * 8 + path_hits * 4 + content_hits
        if score:
            scored.append((score, name_hits, content_hits, p, text))

    scored.sort(key=lambda t: (-t[0], str(t[3])))
    print(f'# 接缝侦察 · 关键词: {" ".join(args.keywords)}（候选 {len(scored)}，显示 TOP {args.max}）\n')
    for score, name_hits, content_hits, p, text in scored[:args.max]:
        rel = p.relative_to(root).as_posix()
        print(f'## {rel}（得分 {score}：文件名×{name_hits}，内容×{content_hits}，'
              f'{text.count(chr(10)) + 1} 行）')
        for s in surface_of(p, text)[:MAX_SURFACE_LINES]:
            print(f'- {s}')
        total = len(surface_of(p, text))
        if total > MAX_SURFACE_LINES:
            print(f'- ...（公开面共 {total} 项）')
        print()
    if not scored:
        print('无命中——关键词可能超出当前架构词汇，需队员人工侦察。')


if __name__ == '__main__':
    main()
