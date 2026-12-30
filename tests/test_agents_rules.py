# -*- coding: utf-8 -*-
"""全局指令结构与补丁边界守卫：按已知字面标题切片，不做状态机解析。"""
from pathlib import Path

TEXT = (Path(__file__).resolve().parent.parent / "AGENTS.md").read_text(encoding="utf-8")

MARKS = [
    "<!-- iron:confirm -->",
    "<!-- iron:recoverable -->",
    "<!-- iron:fact-source -->",
    "<!-- iron:verify-first -->",
    "<!-- iron:task-grades -->",
    "<!-- iron:first-principles -->",
    "<!-- iron:report-four -->",
    "<!-- iron:fuse -->",
    "<!-- iron:handoff -->",
    "<!-- iron:priority -->",
    "11. **讲解与可视化表达偏好**",
    "<!-- iron:prompt-rewrite -->",
    "## 代码与前端工程规范",
]


def block(i: int) -> str:
    start, end = TEXT.index(MARKS[i]), TEXT.index(MARKS[i + 1])
    assert start < end
    return TEXT[start:end]


def test_rule_numbers_complete_before_code_section():
    iron_part = TEXT[: TEXT.index("## 代码与前端工程规范")]
    for n in range(1, 13):
        assert f"\n{n}. **" in "\n" + iron_part
    assert "8–10 条各档适用" not in iron_part


def test_local_patch_rules_applied():
    r1, r2, r5 = block(0), block(1), block(4)
    r9, r10, r12 = block(8), block(9), block(11)
    assert "备份不豁免覆盖" in r1 and "无需重复追问" in r1
    assert "~/.zhuoh-backup/" in r2 and "不在项目仓库内新建 `_backup/`" in r2
    assert "最多追问一轮" in r5
    assert "O_APPEND" in r9 and "豁免第 2 条" not in r9
    assert "用户显式范围 > 可恢复" in r10
    assert "默认不重写" in r12 and "每次在用户发提示词后" not in r12
    assert "2–3 个最小原型" in r12 and "给出默认倾向与理由直接推进" in r12


def test_rule_11_kept_upstream_verbatim():
    expected = (
        "11. **讲解与可视化表达偏好**：回答末尾加一段极简总结，假定用户对该主题一无所知，"
        "用一句话（必要时分点）讲清回答内容；纯命令执行、一两句能答清的问答豁免。"
        "用户要求进一步或更深入的解释时，用大图少字的 HTML 讲解。风格让位于第 7 条汇报格式。"
    )
    assert block(10).strip() == expected
