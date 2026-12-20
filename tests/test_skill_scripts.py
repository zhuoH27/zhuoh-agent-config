# -*- coding: utf-8 -*-
"""skill 附带脚本与拆层正文的契约测试（page_plan / polish_lint）。"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE_PLAN = REPO / "skills" / "zhuoh-ppt-maker" / "scripts" / "page_plan.py"
POLISH = REPO / "skills" / "zhuoh-paper-writing" / "scripts" / "polish_lint.py"


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", str(script), *args],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    return r.returncode, r.stdout + r.stderr


def test_page_plan_templates_and_check(tmp_path):
    rc, out = run(PAGE_PLAN, "brief")
    assert rc == 0
    for f in ("讲给谁听", "线上/线下", "总时长", "听完带走什么", "最想强调的观点"):
        assert f in out
    rc, out = run(PAGE_PLAN, "plan")
    assert rc == 0 and "页码" in out

    bad = tmp_path / "plan.md"
    bad.write_text("| 页码 | 本页任务 |\n| 1 | 开场 |\n| 3 | 收尾 |\n", encoding="utf-8")
    rc, out = run(PAGE_PLAN, "check", str(bad))
    assert rc == 1 and "页码不连续" in out

    brief = tmp_path / "brief.md"
    brief.write_text("# 任务单\n- 讲给谁听：组会同学\n", encoding="utf-8")
    rc, out = run(PAGE_PLAN, "check", str(brief))
    assert rc == 1  # 其它字段未填

    # 文件名不含「任务单」时，靠必填字段识别 brief（勿误走 plan 校验）
    named = tmp_path / "outline.md"
    named.write_text("- 听完带走什么：复现结论\n", encoding="utf-8")
    rc, out = run(PAGE_PLAN, "check", str(named))
    assert rc == 1 and "缺少字段「讲给谁听」" in out


def test_polish_lint_hits_and_clean(tmp_path):
    bad = tmp_path / "bad.md"
    bad.write_text("首先，我们通过加模块实现提升。\n结果是（95.2%），具有重要意义。\n啊\n",
                   encoding="utf-8")
    rc, out = run(POLISH, str(bad))
    assert rc == 1
    for rule_tag in ("[1.", "[3.", "[4.", "[5.", "[6."):
        assert rule_tag in out, f"缺少命中标记 {rule_tag}: {out!r}"
    assert "共 " in out

    good = tmp_path / "good.md"
    good.write_text("该方法在长尾分布下降低误检率，较基线提升 95.2%。\n", encoding="utf-8")
    rc, out = run(POLISH, str(good))
    assert rc == 0, out


def test_polish_lint_quote_rule_precision(tmp_path):
    """规则 2 只报引号滥用：首现单对放行，同行 ≥2 对或「所谓××」才命中。"""
    first_use = tmp_path / "first.md"
    first_use.write_text('下文简称“注意力机制”。\n他说："hello"。\n「注意力」机制。\n',
                         encoding="utf-8")
    rc, out = run(POLISH, str(first_use))
    assert rc == 0, out
    assert "[2." not in out

    abused = tmp_path / "abused.md"
    abused.write_text('所谓“注意力机制”在此定义。\n我们提出“新方法”，验证“有效性”。\n',
                      encoding="utf-8")
    rc, out = run(POLISH, str(abused))
    assert rc == 1
    assert out.count("[2.") >= 2, out


def test_paper_writing_points_to_polish_and_narrative():
    body = (REPO / "skills" / "zhuoh-paper-writing" / "SKILL.md").read_text(encoding="utf-8")
    assert "scripts/polish_lint.py" in body
    assert "references/polish.md" in body
    tpl = (REPO / "skills" / "zhuoh-paper-writing" / "references" / "templates.md").read_text(encoding="utf-8")
    for phrase in ("叙事角度五方向", "从改进到质疑", "从方法驱动到问题驱动",
                   "从应用到原理", "从结果到解释", "从孤岛到连接"):
        assert phrase in tpl, f"templates.md 缺叙事要素「{phrase}」"
    polish = (REPO / "skills" / "zhuoh-paper-writing" / "references" / "polish.md").read_text(encoding="utf-8")
    for phrase in ("长短句交替", "语气词", "空泛表达", "通过", "术语堆砌"):
        assert phrase in polish, f"polish.md 缺「{phrase}」"


def test_ppt_workflow_gate_documented():
    body = (REPO / "skills" / "zhuoh-ppt-maker" / "SKILL.md").read_text(encoding="utf-8")
    assert "六步生成流程" in body
    assert "scripts/page_plan.py" in body
    assert "references/workflow.md" in body
    wf = (REPO / "skills" / "zhuoh-ppt-maker" / "references" / "workflow.md").read_text(encoding="utf-8")
    for phrase in ("分享任务单", "逐页设计稿", "风格样片", "3–5 页", "硬闸门"):
        assert phrase in wf, f"workflow.md 缺「{phrase}」"
