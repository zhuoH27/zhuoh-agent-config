# -*- coding: utf-8 -*-
"""学术文稿润色机械检查（zhuoh-paper-writing）。

扫描 Markdown/纯文本，命中「润色九条」中可机械判定的项并打印行号清单。
语义类（主语缺失、术语堆砌、论据是否充分）不在此判定，由人工/agent 按
references/polish.md 复核。

用法: python polish_lint.py <文件>...
退出码: 0=无命中 1=有命中 2=用法/读取错误
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower().replace("-", "") != "utf8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

# 规则编号对应 references/polish.md「润色九条」
RULES = {
    1: ("语气词", re.compile(r"[啊吧呢嗯哦呀嘛啦](?=[。！？；，、\s]|$)")),
    2: ("引号滥用", re.compile(
        r"所谓\s*[“\"]"  # “所谓××”式借引号造词
        r"|“[^”]*”[^“]*“[^”]*”"  # 同行弯引号 ≥2 对（首现单对术语不报）
    )),
    3: ("首先类衔接词", re.compile(r"^(首先|其次|再次|最后|第一[，、]|第二[，、]|第三[，、]|第四[，、]|第五[，、])")),
    4: ("结果被括号框定", re.compile(r"（[^（）]*%[^（）]*）|\([^()]*%[^()]*\)")),
    5: ("空泛表达", re.compile(
        r"具有重要意义|提供有力支撑|具有重要的理论意义|具有重要的实践意义|"
        r"具有深远影响|产生了深远的影响|为[^。；]{0,12}提供了?有力|奠定了[^。；]{0,8}基础"
    )),
    6: ("固定句式", re.compile(r"通过[^。；\n]{2,24}实现|不仅[^。；\n]{2,24}而且|不但[^。；\n]{2,24}而且")),
}


def scan_line(line: str) -> list[tuple[int, str]]:
    hits = []
    for no, (name, pat) in RULES.items():
        if pat.search(line):
            hits.append((no, name))
    return hits


def lint_file(path: Path) -> list[str]:
    out = []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        return [f"无法读取 {path}: {e}"]
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("|"):
            continue  # 标题与表格行不计（表格多为术语/引文转录）
        for no, name in scan_line(stripped):
            out.append(f"{path}:{i}: [{no}.{name}] {stripped[:60]}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    total = 0
    err = False
    for arg in argv[1:]:
        p = Path(arg)
        if not p.is_file():
            print(f"错误: 文件不存在 {p}", file=sys.stderr)
            err = True
            continue
        hits = lint_file(p)
        total += len(hits)
        for h in hits:
            print(h)
    if err:
        return 2
    if total:
        print(f"共 {total} 项命中，请按 references/polish.md 逐条决定改写或保留")
        return 1
    print("通过：未命中可机械判定的润色项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
