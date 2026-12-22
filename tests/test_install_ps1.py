# -*- coding: utf-8 -*-
"""install.ps1 裸机兜底路径黑盒测试 + 字节契约。

PATH 清空强迫 Get-Command 找不到 Python，必然进入裸机兜底分支；
全部隔离到临时 home（带空格路径），绝不触碰真实 ~/.agents 等。
每例先断言兜底横幅，确保没有误入引擎分支。
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
INSTALL = REPO / "install.ps1"
TS = "20260101_000000"
BANNER = "未检测到 Python，使用裸机兜底模式"
DROP_ENV = {"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SANDBOX",
            "KIMI_CODE_SESSION_ID", "KIMI_CODE_WORKSPACE_ID",
            "AGENT_CONFIG_TS"}

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="install.ps1 兜底仅 Windows")
PS = shutil.which("powershell.exe")


def run_fallback(*args, home, env_extra=None, install=INSTALL):
    if PS is None:
        pytest.skip("powershell.exe 不可用")
    env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
    env["PATH"] = ""  # 强迫 Get-Command 找不到 python → 兜底分支
    env["USERPROFILE"] = str(home)
    env["HOME"] = str(home)
    env["AGENT_CONFIG_TS"] = TS
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-File", str(install), *args],
                       capture_output=True, env=env, timeout=120, cwd=str(REPO))
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, out


def make_home(tmp_path):
    d = tmp_path / "home dir"  # 带空格：验证 -File 参数透传
    d.mkdir()
    return d


def make_mini_repo(tmp_path, mutate=None):
    """复制最小安装源到临时目录（install.ps1 按 $PSScriptRoot 找 manifest 与源文件）。"""
    victim = tmp_path / "repo dir"
    shutil.copytree(REPO, victim,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", "_backup", ".pytest_cache", "tests"))
    if mutate:
        mf_path = victim / "manifest.json"
        mf = json.loads(mf_path.read_text(encoding="utf-8"))
        mutate(mf)
        mf_path.write_text(json.dumps(mf, ensure_ascii=False, indent=2), encoding="utf-8")
    return victim


def test_fallback_invalid_ts_falls_back(tmp_path):
    """AGENT_CONFIG_TS 非法（含路径穿越）：回退真实时间戳，不得把环境变量拼进备份路径。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rules = home / ".agents" / "AGENTS.md"
    rules.write_text("OLD\n", encoding="utf-8")
    rc, out = run_fallback("--target", "agents", "--home", str(home),
                           "--mode", "replace", home=home,
                           env_extra={"AGENT_CONFIG_TS": "..\\evil_000000"})
    assert BANNER in out
    assert rc == 0, out
    roots = [p.name for p in (home / ".zhuoh-agent-backup").iterdir() if p.is_dir()]
    assert len(roots) == 1, roots
    assert re.match(r"^\d{8}_\d{6}$", roots[0]), f"备份时间戳应回退为真实时间戳: {roots[0]}"
    assert not (home / "evil_000000").exists(), "非法 AGENT_CONFIG_TS 造成路径穿越"


def test_fallback_agents_auto_success(tmp_path):
    """auto 只检测到 ~/.agents：单宿主成功，规则与 skills 落盘。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    assert "完成（兜底模式）" in out
    rules = home / ".agents" / "AGENTS.md"
    assert "全局核心铁律" in rules.read_text(encoding="utf-8")
    assert (home / ".agents" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md").exists()


def test_fallback_auto_conflict_two_hosts(tmp_path):
    """auto 同时检测到 ~/.claude 与 ~/.codex：报错退出且不落任何文件。"""
    home = make_home(tmp_path)
    (home / ".claude").mkdir()
    (home / ".codex").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc != 0
    assert "检测到多个宿主" in out
    assert "claude" in out and "codex" in out
    assert not (home / ".claude" / "CLAUDE.md").exists()
    assert not (home / ".codex" / "AGENTS.md").exists()


def test_fallback_default_abort_keeps_rules(tmp_path):
    """默认 --mode abort：已存在规则文件时停止，内容一个字节不动。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rules = home / ".agents" / "AGENTS.md"
    sentinel = "SENTINEL-KEEP-ME"
    rules.write_text(sentinel, encoding="utf-8")
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert BANNER in out
    assert rc != 0
    assert "已存在" in out
    assert rules.read_text(encoding="utf-8") == sentinel


def test_fallback_replace_creates_backup(tmp_path):
    """显式 --mode replace：覆盖前备份到 ~/.zhuoh-agent-backup/<TS>/，命名符合铁律 iron:recoverable。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rules = home / ".agents" / "AGENTS.md"
    sentinel = "OLD-RULES-CONTENT"
    rules.write_text(sentinel, encoding="utf-8")
    rc, out = run_fallback("--target", "agents", "--home", str(home),
                           "--mode", "replace", home=home)
    assert BANNER in out
    assert rc == 0
    bak = home / ".zhuoh-agent-backup" / TS / "agents" / f"AGENTS_{TS}.md.bak"
    assert bak.exists()
    assert bak.read_text(encoding="utf-8") == sentinel
    assert "全局核心铁律" in rules.read_text(encoding="utf-8")


def test_fallback_symlink_rules_refused(tmp_path):
    """规则文件是符号链接：拒绝写入（防 Copy-Item 穿链接写穿目标）。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    target = home / "outside.md"
    target.write_text("OUTSIDE-SENTINEL", encoding="utf-8")
    rules = home / ".agents" / "AGENTS.md"
    try:
        os.symlink(target, rules)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"无法创建符号链接: {e}")
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert BANNER in out
    assert rc != 0
    assert "拒绝写入" in out
    assert target.read_text(encoding="utf-8") == "OUTSIDE-SENTINEL"


def test_fallback_dangling_rules_refused(tmp_path):
    """规则文件是悬空链接：Test-Link 的父目录列举分支必须识别并拒绝。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rules = home / ".agents" / "AGENTS.md"
    missing = home / "gone.md"  # 不存在 → 悬空
    try:
        os.symlink(missing, rules)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"无法创建符号链接: {e}")
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert BANNER in out
    assert rc != 0
    assert "拒绝写入" in out
    assert not missing.exists()


def test_fallback_nested_dir_link_skipped(tmp_path):
    """技能中间目录是链接：跳过其下文件，目标侧一个字节不写（红队 S1 回归；symlink/junction 同为 ReparsePoint）。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert rc == 0
    ref = home / ".agents" / "skills" / "zhuoh-ppt-maker" / "references"
    shutil.rmtree(ref)
    outside = tmp_path / "outside dir"
    outside.mkdir()
    (outside / "sentinel.txt").write_text("KEEP", encoding="utf-8")
    try:
        os.symlink(outside, ref, target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"无法创建符号链接: {e}")
    rc, out = run_fallback("--target", "agents", "--home", str(home),
                           "--mode", "replace", home=home)
    assert BANNER in out
    assert rc == 0
    assert "中间目录" in out and "人工处理" in out
    assert sorted(p.name for p in outside.iterdir()) == ["sentinel.txt"]


def test_fallback_skills_root_link_skipped(tmp_path):
    """skills 根目录是链接：跳过全部技能，规则文件照常写入（红队 S1 回归）。"""
    home = make_home(tmp_path)
    agents = home / ".agents"
    agents.mkdir()
    outside = tmp_path / "outside skills"
    outside.mkdir()
    (outside / "sentinel.txt").write_text("KEEP", encoding="utf-8")
    try:
        os.symlink(outside, agents / "skills", target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"无法创建符号链接: {e}")
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    assert "跳过 skills" in out and "人工处理" in out
    assert "全局核心铁律" in (agents / "AGENTS.md").read_text(encoding="utf-8")
    assert sorted(p.name for p in outside.iterdir()) == ["sentinel.txt"]


def test_fallback_skill_file_link_skipped(tmp_path):
    """技能文件是链接：跳过该文件，链接与目标内容均不动（红队 S1/G5 回归）。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert rc == 0
    outside = tmp_path / "outside.md"
    outside.write_text("OUTSIDE-SENTINEL", encoding="utf-8")
    tgt = home / ".agents" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md"
    tgt.unlink()
    try:
        os.symlink(outside, tgt)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"无法创建符号链接: {e}")
    rc, out = run_fallback("--target", "agents", "--home", str(home),
                           "--mode", "replace", home=home)
    assert BANNER in out
    assert rc == 0
    assert "人工处理" in out
    assert outside.read_text(encoding="utf-8") == "OUTSIDE-SENTINEL"
    assert tgt.is_symlink()  # 链接未被替换


def test_install_ps1_byte_contract():
    """UTF-8 BOM + 全 CRLF：PS 5.1 无 BOM 会把中文按 GBK 解，换行契约由 .gitattributes 约定。"""
    data = INSTALL.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf"), "install.ps1 应为 UTF-8 BOM"
    body = data[3:]
    assert body.count(b"\n") == body.count(b"\r\n"), "install.ps1 应全为 CRLF"
    assert body.count(b"\r") == body.count(b"\r\n"), "不应有孤立 CR"


def test_install_ps1_no_module_autoload_cmdlets():
    """兜底不得依赖模块自动加载命令：CI 会话实测 Get-FileHash 不可解析，曾致幂等判定全量误判。"""
    text = INSTALL.read_bytes().decode("utf-8-sig")
    assert "Get-FileHash" not in text, "install.ps1 不应依赖 Get-FileHash（CI 环境不可解析）"
    assert "Get-Date" not in text, "install.ps1 不应依赖 Get-Date（同类模块加载风险）"


def test_fallback_unknown_arg_rejected(tmp_path):
    """兜底模式遇到未知参数应报错退出，不静默吞掉。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "agents", "--home", str(home), "--bogus", home=home)
    assert BANNER in out
    assert rc != 0
    assert "未知参数" in out


def test_fallback_skill_mode_rejected(tmp_path):
    """兜底模式不支持 --skill-mode，应明确报错。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "agents", "--home", str(home), "--skill-mode", "link", home=home)
    assert BANNER in out
    assert rc != 0
    assert "--skill-mode" in out


def test_fallback_no_empty_backup_dir_on_fresh_install(tmp_path):
    """全新安装未覆盖任何文件时，不应产生空的备份目录。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rc, out = run_fallback("--target", "agents", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    assert not (home / ".zhuoh-agent-backup" / TS).exists()


def test_fallback_auto_env_claude(tmp_path):
    """兜底模式 --target auto 应优先识别环境变量 CLAUDECODE。"""
    home = make_home(tmp_path)
    (home / ".claude").mkdir()
    (home / ".codex").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home),
                           home=home, env_extra={"CLAUDECODE": "1"})
    assert BANNER in out
    assert rc == 0
    assert (home / ".claude" / "CLAUDE.md").exists()
    assert not (home / ".codex" / "AGENTS.md").exists()


def test_fallback_auto_zcode_host(tmp_path):
    """auto 只检测到 ~/.zcode：兜底装到 zcode 宿主（规则 + 技能）。"""
    home = make_home(tmp_path)
    (home / ".zcode").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    rules = home / ".zcode" / "AGENTS.md"
    assert "全局核心铁律" in rules.read_text(encoding="utf-8")
    assert (home / ".zcode" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md").exists()


def test_fallback_explicit_zcode_target(tmp_path):
    """显式 --target zcode 有效（target 白名单含 zcode，不再报未知参数）。"""
    home = make_home(tmp_path)
    (home / ".zcode").mkdir()
    rc, out = run_fallback("--target", "zcode", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    assert "全局核心铁律" in (home / ".zcode" / "AGENTS.md").read_text(encoding="utf-8")


def test_fallback_explicit_kimi_code_target(tmp_path):
    """显式 --target kimi-code 有效（target 白名单含 kimi-code，不再报未知参数）。"""
    home = make_home(tmp_path)
    (home / ".kimi-code").mkdir()
    rc, out = run_fallback("--target", "kimi-code", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    assert "全局核心铁律" in (home / ".kimi-code" / "AGENTS.md").read_text(encoding="utf-8")
    assert (home / ".kimi-code" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md").exists()


def test_fallback_auto_kimi_code_host(tmp_path):
    """auto 只检测到 ~/.kimi-code：兜底装到 kimi-code 宿主（规则 + 技能）。"""
    home = make_home(tmp_path)
    (home / ".kimi-code").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0
    rules = home / ".kimi-code" / "AGENTS.md"
    assert "全局核心铁律" in rules.read_text(encoding="utf-8")
    assert (home / ".kimi-code" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md").exists()


def test_fallback_auto_no_hosts_fallbacks_agents(tmp_path):
    """兜底 auto 探测不到任何受支持宿主：按约定回退到 ~/.agents/AGENTS.md。"""
    home = make_home(tmp_path)
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0, out
    assert "回退" in out and "~/.agents/AGENTS.md" in out
    rules = home / ".agents" / "AGENTS.md"
    assert "全局核心铁律" in rules.read_text(encoding="utf-8")
    assert (home / ".agents" / "skills" / "zhuoh-idea-evaluation" / "SKILL.md").exists()


def test_fallback_target_all(tmp_path):
    """兜底 --target all：manifest 全部宿主一起安装。"""
    home = make_home(tmp_path)
    rc, out = run_fallback("--target", "all", "--home", str(home), home=home)
    assert BANNER in out
    assert rc == 0, out
    for key in ("claude", "codex", "agents", "zcode", "kimi-code"):
        rp = home / ("." + key) / ("CLAUDE.md" if key == "claude" else "AGENTS.md")
        assert rp.exists(), key
        assert "全局核心铁律" in rp.read_text(encoding="utf-8"), key


def test_fallback_zcode_claude_conflict(tmp_path):
    """auto 检测到 ~/.zcode 与 ~/.claude 并存：报错且不落任何文件。"""
    home = make_home(tmp_path)
    (home / ".zcode").mkdir()
    (home / ".claude").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home), home=home)
    assert BANNER in out
    assert rc != 0
    assert "检测到多个宿主" in out
    assert "zcode" in out and "claude" in out
    assert not (home / ".zcode" / "AGENTS.md").exists()
    assert not (home / ".claude" / "CLAUDE.md").exists()


def test_fallback_prompts_source_never_repo_root(tmp_path):
    """sources.prompts 缺失时默认 prompts/ 子目录：不得把仓库根 md（README 等）误拷进 prompts。"""
    victim = make_mini_repo(tmp_path, lambda mf: mf["sources"].pop("prompts", None))
    home = make_home(tmp_path)
    (home / ".codex").mkdir()
    rc, out = run_fallback("--target", "codex", "--home", str(home), home=home,
                           install=victim / "install.ps1")
    assert BANNER in out
    assert rc == 0, out
    pdir = home / ".codex" / "prompts"
    assert (pdir / "sync.md").exists()
    leaked = sorted(p.name for p in pdir.glob("*.md") if p.name != "sync.md")
    assert not leaked, f"仓库根 md 被误拷进 prompts: {leaked}"


def test_fallback_targets_follow_manifest(tmp_path):
    """宿主清单与 root 以 manifest 为准：自定义宿主可显式安装，auto 按 manifest root 探测。"""
    victim = make_mini_repo(
        tmp_path,
        lambda mf: mf["hosts"].update({"myhost": {
            "root": "~/.myhost", "rules_target": "AGENTS.md", "skills_dir": "skills"}}),
    )
    home = make_home(tmp_path)
    (home / ".myhost").mkdir()
    rc, out = run_fallback("--target", "myhost", "--home", str(home), home=home,
                           install=victim / "install.ps1")
    assert rc == 0, out
    assert "全局核心铁律" in (home / ".myhost" / "AGENTS.md").read_text(encoding="utf-8")

    home2 = tmp_path / "home2"
    home2.mkdir()
    (home2 / ".myhost").mkdir()
    rc, out = run_fallback("--target", "auto", "--home", str(home2), home=home2,
                           install=victim / "install.ps1")
    assert rc == 0, out
    assert (home2 / ".myhost" / "AGENTS.md").exists()

    rc, out = run_fallback("--target", "nope", "--home", str(home), home=home,
                           install=victim / "install.ps1")
    assert rc != 0
    assert "未知 --target" in out


def test_fallback_no_diag_noise_on_routine_overwrite(tmp_path):
    """常规覆盖是预期路径：不得输出 [diag] 诊断噪音（仅异常诊断保留）。"""
    home = make_home(tmp_path)
    (home / ".agents").mkdir()
    rules = home / ".agents" / "AGENTS.md"
    rules.write_text("OLD\n", encoding="utf-8")
    rc, out = run_fallback("--target", "agents", "--home", str(home),
                           "--mode", "replace", home=home)
    assert BANNER in out
    assert rc == 0, out
    assert "[diag]" not in out
