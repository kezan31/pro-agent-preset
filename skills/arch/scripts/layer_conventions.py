#!/usr/bin/env python3
"""分层惯例侦察：按顶层目录（层）归纳文件形态，输出 markdown 简报到 stdout。

只读侦察：不写任何文件。统计命名高频词、声明风格、装饰器/导出风格、内外部导入比。
用法：python layer_conventions.py <项目根目录> [--max-layers 12]
"""
import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'out', 'target',
             'coverage', '__pycache__', '.venv', 'venv', 'env', '.idea', '.vscode',
             'vendor', 'migrations', '.dsh'}
PY_EXT = {'.py'}
JS_EXT = {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'}
EXTS = PY_EXT | JS_EXT

CAMEL = re.compile(r'[A-Z][a-z0-9]+|^[a-z0-9]+')
SNAKE_TOKEN = re.compile(r'[a-z][a-z0-9]+')

PY_CLASS = re.compile(r'^\s*class\s', re.M)
PY_DEF = re.compile(r'^\s*(async\s+)?def\s', re.M)
PY_DECOR = re.compile(r'^\s*@[\w.]+', re.M)
PY_EXT_IMP = re.compile(r'^\s*(?:from|import)\s+([.\w]+)', re.M)

JS_CLASS = re.compile(r'^\s*class\s', re.M)
JS_FUNC = re.compile(r'(function\s+\w+|const\s+\w+\s*=\s*(async\s*)?\()', re.M)
JS_EXPORT = re.compile(r'^\s*export\s+(default\s+)?(class|function|const|type|interface)', re.M)
JS_EXT_IMP = re.compile(r"""(?:from|require\()\s*['"]([^'".][^'"]*)['"]""")

NAME_SPLIT = re.compile(r'[-_.]+')

STDLIB = set(getattr(sys, 'stdlib_module_names', ()))


def list_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if Path(fn).suffix.lower() in EXTS:
                out.append(Path(dirpath) / fn)
    return sorted(out)


def name_tokens(stem):
    tokens = []
    for part in NAME_SPLIT.split(stem):
        if part.islower() or part.isupper():
            tokens.extend(t.lower() for t in SNAKE_TOKEN.findall(part) or [part.lower()])
        else:
            tokens.extend(t.lower() for t in CAMEL.findall(part))
    return tokens


def resolve_py(dotted, importer, root):
    seg = dotted.strip('.').replace('.', '/')
    cand = [root / (seg + '.py'), root / seg / '__init__.py',
            root / importer.relative_to(root).parts[0] / (seg + '.py'),
            root / importer.relative_to(root).parts[0] / seg / '__init__.py']
    for c in cand:
        try:
            c.relative_to(root)
        except ValueError:
            continue
        if c.is_file():
            return c
    return None


def analyze_layer(files, root):
    lines_per_file = []
    tokens = Counter()
    stat = Counter()
    ext_imps = Counter()
    int_imps = 0
    for p in files:
        try:
            text = p.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        lines_per_file.append(text.count('\n') + 1)
        tokens.update(name_tokens(p.stem))
        if p.suffix in PY_EXT:
            stat['class'] += len(PY_CLASS.findall(text))
            stat['def'] += len(PY_DEF.findall(text))
            stat['decorator'] += len(PY_DECOR.findall(text))
            for m in PY_EXT_IMP.finditer(text):
                d = m.group(1)
                if d.startswith('.') or resolve_py(d, p, root):
                    int_imps += 1
                elif d.split('.')[0] in STDLIB:
                    stat['stdlib'] += 1
                else:
                    ext_imps[d.split('.')[0]] += 1
        else:
            stat['class'] += len(JS_CLASS.findall(text))
            stat['function'] += len(JS_FUNC.findall(text))
            stat['export'] += len(JS_EXPORT.findall(text))
            for m in JS_EXT_IMP.finditer(text):
                ext_imps[m.group(1).split('/')[0]] += 1
    total_int = int_imps + sum(ext_imps.values())
    return {
        'count': len(files),
        'median': int(median(lines_per_file)) if lines_per_file else 0,
        'total': sum(lines_per_file),
        'tokens': tokens,
        'stat': stat,
        'ext': ext_imps,
        'int': int_imps,
        'total_imp': total_int,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('--max-layers', type=int, default=12)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        sys.exit(f'not a directory: {root}')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    files = list_files(root)
    layers = {}
    for p in files:
        rel = p.relative_to(root)
        layer = rel.parts[0] if len(rel.parts) > 1 else '(root)'
        layers.setdefault(layer, []).append(p)

    print(f'# 分层惯例简报 · {root.name}')
    print(f'共 {len(layers)} 层 / {len(files)} 文件（按顶层目录分层）\n')
    for layer, fs in sorted(layers.items(), key=lambda kv: -len(kv[1]))[:args.max_layers]:
        r = analyze_layer(fs, root)
        std = r['stat'].pop('stdlib', 0)
        top_tokens = ' '.join(f'{t}({c})' for t, c in r['tokens'].most_common(6))
        style = ' '.join(f'{k}×{v}' for k, v in r['stat'].most_common())
        ratio = f"内部:{r['int']} 外部:{r['total_imp'] - r['int']}" + (f' 标准库:{std}' if std else '')
        print(f'## {layer} — {r["count"]} 文件，中位 {r["median"]} 行，共 {r["total"]} 行')
        print(f'- 命名高频词: {top_tokens or "-"}')
        print(f'- 声明风格: {style or "-"}')
        print(f'- 导入: {ratio}')
        if r['ext']:
            top_ext = ', '.join(f'{k}({v})' for k, v in r['ext'].most_common(5))
            print(f'- 外部依赖 TOP: {top_ext}')
        print()


if __name__ == '__main__':
    main()
