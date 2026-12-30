#!/usr/bin/env python3
"""架构图侦察：输出 mermaid 模块依赖图（箭头 = 依赖方向，A -->|N| B 表示 A 依赖 B，权重 N）。

只读侦察：不写任何文件，结果全部打印到 stdout。
用法：python module_graph.py <项目根目录> [--max-nodes 20]
支持 Python / JS-TS 系；import 解析为启发式（模块级，非语法级）。
"""
import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'out', 'target',
             'coverage', '__pycache__', '.venv', 'venv', 'env', '.idea', '.vscode',
             'vendor', 'migrations', '.dsh'}
PY_EXT = {'.py'}
JS_EXT = {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'}
EXTS = PY_EXT | JS_EXT

PY_FROM = re.compile(r'^\s*from\s+([.\w]+)\s+import', re.M)
PY_IMPORT = re.compile(r'^\s*import\s+([\w.]+(?:\s*,\s*[\w.]+)*)', re.M)
JS_FROM = re.compile(r"""(?:import\s+[^'"\n]*?from|export\s+[^'"\n]*?from)\s*['"]([^'"]+)['"]""")
JS_DYNAMIC = re.compile(r"""(?:import|require)\(\s*['"]([^'"]+)['"]\s*\)""")


def list_files(root):
    files = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if Path(fn).suffix.lower() in EXTS:
                files.append(Path(dirpath) / fn)
    return sorted(files)


def group_key(root, p, dominant):
    parts = p.relative_to(root).with_suffix('').as_posix().split('/')
    if parts[-1] == '__init__':
        parts = parts[:-1] or ['(pkg)']
        return '/'.join(parts[:2])
    if len(parts) == 1:
        return parts[0]
    return '/'.join(parts[:2]) if parts[0] == dominant else parts[0]


def resolve_py(dotted, importer, root):
    if not dotted:
        return None

    if dotted.startswith('.'):
        level = len(dotted) - len(dotted.lstrip('.'))
        module = dotted[level:]
        base = importer.parent
        for _ in range(level - 1):
            base = base.parent
        roots = [base]
    else:
        module = dotted
        roots = [root / 'src', root]
        try:
            top = importer.relative_to(root).parts[0]
        except ValueError:
            top = ''
        if top:
            roots.append(root / top)

    candidates = []
    if module:
        segment = module.replace('.', '/')
        for base in roots:
            candidates.extend((base / (segment + '.py'),
                               base / segment / '__init__.py'))
    else:
        candidates.extend(base / '__init__.py' for base in roots)

    for candidate in candidates:
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    return None


def resolve_js(spec, importer, root):
    if spec.startswith('@/') and (root / 'src').is_dir():
        spec = 'src/' + spec[2:]
    if not spec.startswith('.'):
        return None
    base = importer.parent / spec
    for cand in (base, base / 'index'):
        for ext in ('',) + tuple(sorted(JS_EXT)):
            full = Path(str(cand) + ext)
            try:
                full.relative_to(root)
            except ValueError:
                continue
            if full.is_file():
                return full
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('--max-nodes', type=int, default=20)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        sys.exit(f'not a directory: {root}')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    files = list_files(root)
    if not files:
        sys.exit('no source files found')

    tops = Counter(p.relative_to(root).parts[0] for p in files if len(p.relative_to(root).parts) > 1)
    dominant = tops.most_common(1)[0][0] if tops else ''
    key_of = lambda p: group_key(root, p, dominant)

    edges = Counter()
    externals = Counter()
    scanned = 0
    all_keys = set()
    for p in files:
        all_keys.add(key_of(p))
        try:
            text = p.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        scanned += 1
        targets = []
        if p.suffix in PY_EXT:
            for m in PY_FROM.finditer(text):
                targets.append(m.group(1))
            for m in PY_IMPORT.finditer(text):
                targets.extend(t.strip() for t in m.group(1).split(','))
            resolve = lambda d: resolve_py(d, p, root)
        else:
            for m in JS_FROM.finditer(text):
                targets.append(m.group(1))
            for m in JS_DYNAMIC.finditer(text):
                targets.append(m.group(1))
            resolve = lambda s: resolve_js(s, p, root)
        for t in targets:
            if not t:
                continue
            r = resolve(t)
            if r is None:
                if p.suffix not in PY_EXT and not t.startswith('.'):
                    externals[t.split('/')[0]] += 1
                continue
            a, b = key_of(p), key_of(r)
            if a != b:
                edges[(a, b)] += 1

    degree = Counter()
    for (a, b), w in edges.items():
        degree[a] += w
        degree[b] += w
    nodes = sorted(all_keys | set(degree), key=lambda n: -degree[n])
    truncated = len(nodes) > args.max_nodes
    ordered = sorted(nodes[:args.max_nodes])
    ids = {n: f'n{i}' for i, n in enumerate(ordered)}

    print('```mermaid')
    print('flowchart TD')
    for n in ordered:
        print(f'  {ids[n]}["{n}"]')
    shown = 0
    for (a, b), w in sorted(edges.items(), key=lambda kv: (-kv[1], kv[0])):
        if a in ids and b in ids:
            print(f'  {ids[a]} -->|{w}| {ids[b]}')
            shown += 1
    print('```')
    print(f'<!-- files={scanned} nodes={len(nodes)} edges={len(edges)} '
          f'shown={shown} truncated={"yes" if truncated else "no"} -->')
    if externals:
        top = ', '.join(f'{k}({v})' for k, v in externals.most_common(8))
        print(f'外部依赖 TOP: {top}')


if __name__ == '__main__':
    main()
