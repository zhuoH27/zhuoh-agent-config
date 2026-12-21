# -*- coding: utf-8 -*-
"""check_release.py 门禁行为测试（临时 git 仓库沙盒，不触碰真实仓库 tag）。

口径四分法：发布提交 OK / 错打 tag fail / 发布后前进 OK / 漏打 tag fail；
默认模式只提示不失败，--strict 非零退出。
"""
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VERSION_RE = 'VERSION = "9.9.9"'


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=str(repo), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, f"git {args} 失败: {r.stderr}"
    return r.stdout


def make_repo(tmp_path):
    """搭一个 VERSION=9.9.9 的最小仓库骨架（真实 check_release.py + 可控 core.py）。"""
    repo = tmp_path / "repo"
    (repo / "scripts" / "sync_lib").mkdir(parents=True)
    shutil.copy2(REPO / "scripts" / "check_release.py", repo / "scripts" / "check_release.py")
    core = (REPO / "scripts" / "sync_lib" / "core.py").read_text(encoding="utf-8")
    import re
    core = re.sub(r'^VERSION = "[^"]+"', VERSION_RE, core, count=1, flags=re.M)
    (repo / "scripts" / "sync_lib" / "core.py").write_text(core, encoding="utf-8")
    (repo / "scripts" / "sync_lib" / "__init__.py").write_text("", encoding="utf-8")
    _git(repo, "init", "-q")
    (repo / "f.txt").write_text("x", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    return repo


def run_check(repo, *args):
    r = subprocess.run([sys.executable, "-I", str(repo / "scripts" / "check_release.py"), *args],
                       capture_output=True, cwd=str(repo), timeout=60)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    assert "Traceback" not in out
    return r.returncode, out


def test_strict_missing_tag_fails(tmp_path):
    """漏打 tag：--strict 非零退出并点名期望的 tag。"""
    repo = make_repo(tmp_path)
    rc, out = run_check(repo, "--strict")
    assert rc == 1, out
    assert "[FAIL]" in out and "未找到 tag v9.9.9" in out


def test_default_missing_tag_is_hint(tmp_path):
    """默认模式漏打 tag 只提示，不失败。"""
    repo = make_repo(tmp_path)
    rc, out = run_check(repo)
    assert rc == 0, out
    assert "[提示]" in out


def test_strict_ok_when_tag_at_head(tmp_path):
    """发布提交（tag 指向 HEAD）：--strict 通过。"""
    repo = make_repo(tmp_path)
    _git(repo, "tag", "v9.9.9")
    rc, out = run_check(repo, "--strict")
    assert rc == 0, out
    assert "[OK]" in out


def test_strict_wrong_tag_at_head_fails(tmp_path):
    """错打 tag（HEAD 有 tag 但号码不对）：--strict 非零退出。"""
    repo = make_repo(tmp_path)
    _git(repo, "tag", "v8.8.8")
    rc, out = run_check(repo, "--strict")
    assert rc == 1, out
    assert "[FAIL]" in out and "不一致" in out


def test_strict_ok_when_release_behind_head(tmp_path):
    """发布后 HEAD 继续前进：tag 在历史中即视为已发布，--strict 通过。"""
    repo = make_repo(tmp_path)
    _git(repo, "tag", "v9.9.9")
    (repo / "f.txt").write_text("y", encoding="utf-8")
    _git(repo, "commit", "-qam", "next")
    rc, out = run_check(repo, "--strict")
    assert rc == 0, out
    assert "[OK]" in out


def test_strict_annotated_tag_matches_too(tmp_path):
    """annotated tag 同样按 v{VERSION} 对账（与仓库既有 tag 风格一致）。"""
    repo = make_repo(tmp_path)
    _git(repo, "tag", "-a", "v9.9.9", "-m", "release")
    rc, out = run_check(repo, "--strict")
    assert rc == 0, out
    assert "[OK]" in out
