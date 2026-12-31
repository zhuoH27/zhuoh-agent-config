# -*- coding: utf-8 -*-
"""update-check 脚本行为测试：sh 与 ps1 语义一致（空白差异、实质差异、节流、失败重试、manifest、输出协议、
镜像回退、节流过期、版本过渡提示）。

脚本通过环境变量注入 fixture（ZHUOH_HOME / ZHUOH_REMOTE_BASE / ZHUOH_SKILLS_GIT / ZHUOH_MIRROR_PREFIX），
不打网络、不动真实用户目录；镜像回退用本地 HTTP 服务（含伪 git smart-HTTP 响应）验证。
"""
import contextlib
import http.server
import json
import os
import shutil
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SH = ROOT / "scripts" / "update-check.sh"
PS1 = ROOT / "scripts" / "update-check.ps1"

BEGIN = "<!-- BEGIN: global-iron-rules -->"
END = "<!-- END: global-iron-rules -->"


def find_bash():
    exe = shutil.which("bash")
    if exe:
        return exe
    for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if Path(p).exists():
            return p
    return None


def find_pwsh():
    return shutil.which("pwsh")


def find_winps():
    return shutil.which("powershell.exe") or shutil.which("powershell")


def _runners():
    r = []
    if find_bash():
        r.append("sh")
    if find_winps():
        r.append("ps")
    if find_pwsh():
        r.append("pwsh")
    return r


RUNNERS = _runners()
pytestmark = pytest.mark.skipif(not RUNNERS, reason="需要 bash 或 PowerShell")


def section(body: str) -> str:
    return f"{BEGIN}\n{body}\n{END}\n"


def posix(p) -> str:
    return str(p).replace("\\", "/")


def out_text(p) -> str:
    return p.stdout.lstrip("\ufeff").strip()


def write_remote(tmp_path: Path, body: str) -> Path:
    d = tmp_path / "remote"
    d.mkdir(exist_ok=True)
    (d / "AGENTS.md").write_text(section(body), encoding="utf-8")
    return d


def make_home(tmp_path: Path, hosts: dict, manifest: str = None) -> Path:
    home = tmp_path / "home"
    for rel, body in hosts.items():
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    if manifest is not None:
        zdir = home / ".zhuoh"
        zdir.mkdir(parents=True, exist_ok=True)
        (zdir / "manifest.json").write_text(manifest, encoding="utf-8")
    return home


def make_skills_repo(tmp_path: Path):
    repo = tmp_path / "skills-repo"
    repo.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "--allow-empty", "-q", "-m", "init"],
        check=True, capture_output=True,
    )
    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    return repo, sha


def good_manifest(sha: str) -> str:
    return json.dumps({"zhuoh-skills": {"sha": sha, "synced_at": "20260101_000000"}})


def run_script(runner, home, remote_base, tmp_path, skills_git, mirror=""):
    env = os.environ.copy()
    env.update({
        "ZHUOH_HOME": posix(home),
        "ZHUOH_REMOTE_BASE": posix(remote_base),
        "ZHUOH_SKILLS_GIT": posix(skills_git),
    })
    if mirror is not None:  # None = 不设该环境变量（验证默认禁用语义）
        env["ZHUOH_MIRROR_PREFIX"] = mirror
    else:
        env.pop("ZHUOH_MIRROR_PREFIX", None)
    if runner == "sh":
        cmd = [find_bash(), posix(SH)]
    elif runner == "pwsh":
        cmd = [find_pwsh(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1)]
    else:
        cmd = [find_winps(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1)]
    return subprocess.run(
        cmd, env=env, capture_output=True, encoding="utf-8", errors="replace",
        timeout=120, cwd=str(tmp_path),
    )


def marker_path(home):
    return home / ".zhuoh" / "last-check.txt"


@pytest.mark.parametrize("runner", RUNNERS)
def test_identical_section_silent_and_marks(runner, tmp_path):
    body = "rule one\nrule two"
    remote = write_remote(tmp_path, body)
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section(body)}, manifest=good_manifest(sha))
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""
    assert marker_path(home).exists()


@pytest.mark.parametrize("runner", RUNNERS)
def test_whitespace_only_diff_silent(runner, tmp_path):
    """双脚本统一语义：仅空白/空行差异不报更新。"""
    remote = write_remote(tmp_path, "rule  \n\n  text")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section("rule\ntext")}, manifest=good_manifest(sha))
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""


@pytest.mark.parametrize("runner", RUNNERS)
def test_substantive_diff_reports_valid_json(runner, tmp_path):
    remote = write_remote(tmp_path, "rule one\nrule two")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": section("rule one\nrule CHANGED")},
        manifest=good_manifest(sha),
    )
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    data = json.loads(out_text(p))  # 输出必须是一行合法 JSON
    assert "hookSpecificOutput" in data
    assert "AGENTS.md（.kimi-code）" in data["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("runner", RUNNERS)
def test_throttle_second_run_silent(runner, tmp_path):
    """检查成功后写节流标记：24h 内第二次运行静默。"""
    remote = write_remote(tmp_path, "rule one")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section("rule DIFF")}, manifest=good_manifest(sha))
    p1 = run_script(runner, home, remote, tmp_path, repo)
    assert out_text(p1) != ""
    p2 = run_script(runner, home, remote, tmp_path, repo)
    assert p2.returncode == 0, p2.stderr
    assert out_text(p2) == ""


@pytest.mark.parametrize("runner", RUNNERS)
def test_offline_fails_open_without_marker(runner, tmp_path):
    """离线/失败：静默退出 0，不写节流标记，下次会话可重试。"""
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section("rule one")})
    p = run_script(
        runner, home,
        remote_base=tmp_path / "missing-remote",
        tmp_path=tmp_path,
        skills_git=tmp_path / "missing-repo",
    )
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""
    assert not marker_path(home).exists()


@pytest.mark.parametrize("runner", RUNNERS)
def test_manifest_missing_sha_reported(runner, tmp_path):
    body = "rule one"
    remote = write_remote(tmp_path, body)
    repo, _ = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": section(body)},
        manifest=json.dumps({"zhuoh-skills": {"sha": "", "synced_at": ""}}),
    )
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert "zhuoh-skills（未记录安装版本" in out_text(p)


@pytest.mark.parametrize("runner", RUNNERS)
def test_manifest_sha_mismatch_reported(runner, tmp_path):
    body = "rule one"
    remote = write_remote(tmp_path, body)
    repo, _ = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": section(body)},
        manifest=json.dumps({"zhuoh-skills": {"sha": "0" * 40, "synced_at": "20260101_000000"}}),
    )
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    text = out_text(p)
    assert "zhuoh-skills" in text
    assert "未记录" not in text


@pytest.mark.parametrize("runner", RUNNERS)
def test_host_file_without_markers_skipped(runner, tmp_path):
    """宿主文件无标记对：不报更新（不会误伤/误比），照常节流。"""
    remote = write_remote(tmp_path, "rule one")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": "# my own global instructions\nkeep me\n"},
        manifest=good_manifest(sha),
    )
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""
    assert marker_path(home).exists()


def test_ps1_has_utf8_bom():
    """ps1 必须以 UTF-8 BOM 开头，否则 Windows PowerShell 5.1 按 ANSI 解析会崩溃。"""
    assert PS1.read_bytes()[:3] == b"\xef\xbb\xbf"


@pytest.mark.parametrize("runner", RUNNERS)
def test_bom_files_whitespace_diff_silent(runner, tmp_path):
    """带 BOM 的宿主/远端文件 + 仅空白差异：不报更新（BOM 剥离生效）。"""
    remote = tmp_path / "remote"
    remote.mkdir()
    (remote / "AGENTS.md").write_text(section("rule  \n\n  text"), encoding="utf-8-sig")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": ""}, manifest=good_manifest(sha))
    (home / ".kimi-code" / "AGENTS.md").write_text(section("rule\ntext"), encoding="utf-8-sig")
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""


@pytest.mark.parametrize("runner", RUNNERS)
def test_manifest_pretty_printed_sha_found(runner, tmp_path):
    """manifest 缩进排版且 sha 不紧跟 zhuoh-skills 行时仍能解析。"""
    body = "rule one"
    remote = write_remote(tmp_path, body)
    repo, sha = make_skills_repo(tmp_path)
    manifest = json.dumps(
        {"zhuoh-skills": {"a": 1, "b": 2, "c": 3, "sha": sha, "synced_at": "20260101_000000"}},
        indent=2,
    )
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section(body)}, manifest=manifest)
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""


# ---- 本地 HTTP 镜像 fixture（验证镜像回退；含伪 git smart-HTTP 响应）----

def _pkt(s: bytes) -> bytes:
    return ("%04x" % (len(s) + 4)).encode() + s


class _MirrorHandler(http.server.BaseHTTPRequestHandler):
    agents_body = b""
    git_sha = ""

    def do_GET(self):
        if "info/refs" in self.path:
            sha = type(self).git_sha
            body = (
                _pkt(b"# service=git-upload-pack\n")
                + b"0000"
                + _pkt(sha.encode() + b" HEAD\x00report-status\n")
                + b"0000"
            )
            ctype = "application/x-git-upload-pack-advertisement"
        else:
            body = type(self).agents_body
            ctype = "text/plain; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def local_mirror(agents_body: str = "", git_sha: str = ""):
    handler = type(
        "H", (_MirrorHandler,), {"agents_body": agents_body.encode("utf-8"), "git_sha": git_sha}
    )
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d/" % srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


DEAD = "http://127.0.0.1:1"  # 直连必败（连接拒绝），用于验证回退顺序


@pytest.mark.parametrize("runner", RUNNERS)
def test_mirror_fallback_agents_and_git(runner, tmp_path):
    """启用镜像时：AGENTS.md 与 zhuoh-skills git 两路均在直连失败后回退镜像。"""
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": section("rule LOCAL")},
        manifest=json.dumps({"zhuoh-skills": {"sha": "0" * 40, "synced_at": "20260101_000000"}}),
    )
    with local_mirror(agents_body=section("rule REMOTE"), git_sha="1" * 40) as mirror_url:
        p = run_script(runner, home, DEAD, tmp_path, DEAD + "/repo", mirror=mirror_url)
    assert p.returncode == 0, p.stderr
    data = json.loads(out_text(p))
    ctx = data["hookSpecificOutput"]["additionalContext"]
    assert "AGENTS.md（.kimi-code）" in ctx  # 镜像取到远端内容 → 报差异
    assert "zhuoh-skills" in ctx  # 镜像 ls-remote 取到 SHA → 与 manifest 不符即报
    assert marker_path(home).exists()  # 两路均成功 → 算检查成功，写节流标记


@pytest.mark.parametrize("runner", RUNNERS)
def test_mirror_disabled_by_default(runner, tmp_path):
    """不设 ZHUOH_MIRROR_PREFIX（默认禁用）：直连失败即离线，不回退、不写节流标记。"""
    home = make_home(tmp_path, {".kimi-code/AGENTS.md": section("rule one")})
    with local_mirror(agents_body=section("rule REMOTE"), git_sha="1" * 40) as mirror_url:
        assert mirror_url  # 镜像服务在线但不应被访问
        p = run_script(runner, home, DEAD, tmp_path, DEAD + "/repo", mirror=None)
    assert p.returncode == 0, p.stderr
    assert out_text(p) == ""
    assert not marker_path(home).exists()


@pytest.mark.parametrize("runner", RUNNERS)
def test_throttle_expires_after_24h(runner, tmp_path):
    """节流标记超过 24 小时后重新检查，成功后刷新标记。"""
    remote = write_remote(tmp_path, "rule one")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path, {".kimi-code/AGENTS.md": section("rule DIFF")}, manifest=good_manifest(sha)
    )
    zdir = home / ".zhuoh"
    zdir.mkdir(parents=True, exist_ok=True)
    old = (datetime.now() - timedelta(hours=25)).strftime("%Y%m%d_%H%M%S")
    marker_path(home).write_text(old, encoding="ascii")
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    assert out_text(p) != ""  # 已过期 → 重新检查并报告
    assert marker_path(home).read_text(encoding="ascii").strip() != old


@pytest.mark.parametrize("runner", RUNNERS)
def test_version_transition_reported(runner, tmp_path):
    """标记对内版本注释不一致时，更新提示带 旧版本 → 新版本。"""
    remote = write_remote(tmp_path, "<!-- global-iron-rules version: 1.1.0 -->\nrule NEW")
    repo, sha = make_skills_repo(tmp_path)
    home = make_home(
        tmp_path,
        {".kimi-code/AGENTS.md": section("<!-- global-iron-rules version: 1.0.0 -->\nrule OLD")},
        manifest=good_manifest(sha),
    )
    p = run_script(runner, home, remote, tmp_path, repo)
    assert p.returncode == 0, p.stderr
    data = json.loads(out_text(p))
    assert "AGENTS.md（.kimi-code, 1.0.0 → 1.1.0）" in data["hookSpecificOutput"]["additionalContext"]
