# -*- coding: utf-8 -*-
"""分享任务单 / 逐页设计稿：脚手架生成与结构校验（zhuoh-ppt-maker）。

生成整套 PPT 前的六步流程中，第 1 步产出「分享任务单」、第 4 步产出「逐页设计稿」。
本脚本只做可靠机械部分：打印模板、校验必填字段与页任务表，不参与内容生成。

用法:
  python page_plan.py brief          # 打印分享任务单模板
  python page_plan.py plan           # 打印逐页设计稿模板
  python page_plan.py check <文件>   # 校验任务单或逐页稿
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

BRIEF_FIELDS = (
    "讲给谁听",
    "线上/线下",
    "总时长",
    "听完带走什么",
    "最想强调的观点",
)

BRIEF_TEMPLATE = """# 分享任务单

- 讲给谁听：
- 线上/线下：
- 总时长：
- 听完带走什么：
- 最想强调的观点：
"""

PLAN_TEMPLATE = """# 逐页设计稿

| 页码 | 本页任务 | 核心信息（标题句） | 视觉主体 | 备注 |
|---|---|---|---|---|
| 1 |  |  |  |  |
"""

PLAN_HEADER_RE = re.compile(r"^\|\s*页码\s*\|", re.M)
PLAN_ROW_RE = re.compile(r"^\|\s*(\d+)\s*\|(.+)\|\s*$", re.M)


def check_brief(text: str) -> list[str]:
    """任务单：五个必填字段都得在，且至少一处已填内容。"""
    issues = []
    for f in BRIEF_FIELDS:
        if f not in text:
            issues.append(f"缺少字段「{f}」")
    filled = re.findall(r"[-*]\s*[^：:\n]+[：:]\s*(\S+)", text)
    if not any(filled):
        issues.append("五个字段均为空，至少填写一项后再出大纲")
    return issues


def check_plan(text: str) -> list[str]:
    """逐页稿：表头含页码列，页码从 1 连续递增，每页有任务描述。"""
    issues = []
    if not PLAN_HEADER_RE.search(text):
        return ["缺少「| 页码 |」表头，无法识别逐页稿"]
    rows = PLAN_ROW_RE.findall(text)
    if not rows:
        return ["表中无数据行"]
    seen = [int(n) for n, _ in rows]
    if seen[0] != 1:
        issues.append(f"首页页码应为 1，实际 {seen[0]}")
    for i, n in enumerate(seen):
        if i and n != seen[i - 1] + 1:
            issues.append(f"页码不连续：{seen[i - 1]} → {n}")
    for n, rest in rows:
        cells = [c.strip() for c in rest.split("|")]
        task = cells[0] if cells else ""
        if len(task) < 2:
            issues.append(f"第 {n} 页「本页任务」为空")
    return issues


def check_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    is_brief = (
        "任务单" in path.name
        or (any(f in text for f in BRIEF_FIELDS) and not PLAN_HEADER_RE.search(text))
    )
    if is_brief:
        return check_brief(text)
    return check_plan(text)


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "brief":
        sys.stdout.write(BRIEF_TEMPLATE)
        return 0
    if len(argv) == 2 and argv[1] == "plan":
        sys.stdout.write(PLAN_TEMPLATE)
        return 0
    if len(argv) == 3 and argv[1] == "check":
        p = Path(argv[2])
        if not p.is_file():
            print(f"错误: 文件不存在 {p}", file=sys.stderr)
            return 2
        issues = check_file(p)
        for it in issues:
            print(f"[命中] {it}")
        print(f"{'有 ' + str(len(issues)) + ' 项待改' if issues else '通过'}: {p}")
        return 1 if issues else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
