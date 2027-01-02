# -*- coding: utf-8 -*-
"""全局指令结构与关键语义守卫：按标题锚点切片，只锁结构与核心语义，不锁整句措辞。"""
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


def test_rule_numbers_and_anchors_complete_before_code_section():
    iron_part = TEXT[: TEXT.index("## 代码与前端工程规范")]
    for n in range(1, 13):
        assert f"\n{n}. **" in "\n" + iron_part
    positions = [TEXT.index(m) for m in MARKS]
    assert positions == sorted(positions)


def test_key_semantic_boundaries_preserved():
    r1, r2, r4, r5 = block(0), block(1), block(3), block(4)
    r9, r10, r12 = block(8), block(9), block(11)
    assert "备份" in r1 and "确认" in r1
    assert "~/.zhuoh-backup/" in r2 and "cp -P" in r2
    assert "换视角自审" in r4
    assert "第一版初稿" in r4 and "无先前上下文" in r4
    assert "一轮为限" in r4 and "不得自行降级" in r4
    assert "最多追问一轮" in r5 and "严禁自问自答" in r5
    assert "专家复审" in r5
    assert "O_APPEND" in r9 and "完整路径" in r9 and "展示" in r9
    assert "第 2、4、5、11、12 条" in r10
    assert "默认不重写" in r12 and "原型" in r12


def test_rule_11_core_semantics_present():
    # 只锁第 11 条核心语义，允许正常润色措辞，不逐字锁死
    r11 = block(10)
    for token in ("极简总结", "一无所知", "HTML", "豁免"):
        assert token in r11


def test_update_selfcheck_section_present():
    sec_start = TEXT.index("## 配置更新自检")
    assert sec_start > TEXT.index("## 代码与前端工程规范")
    assert sec_start < TEXT.index("<!-- END: global-iron-rules -->")
    sec = TEXT[sec_start:]
    for token in ("update-check", "24 小时节流", "manifest", "跳过"):
        assert token in sec


def test_version_comment_matches_changelog():
    """AGENTS.md 版本注释须与 CHANGELOG.md 最新条目一致（发版三件事：版本注释 + CHANGELOG + tag）。"""
    import re

    m = re.search(r"global-iron-rules version: (\d+\.\d+\.\d+)", TEXT)
    assert m, "AGENTS.md 缺少 global-iron-rules version 注释"
    changelog = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = re.findall(r"^## (\d+\.\d+\.\d+) - ", changelog, re.M)
    assert entries, "CHANGELOG.md 无可识别的版本条目"
    assert entries[0] == m.group(1)
