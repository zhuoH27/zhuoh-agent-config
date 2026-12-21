# -*- coding: utf-8 -*-
"""发布一致性检查：VERSION 与 git tag 对账。

默认提示模式（PR 场景）：不匹配时输出说明而非失败。
--strict 门禁模式（CI push / 发布场景）：漏打、错打 tag 或无法校验时非零退出。

口径：
- v{VERSION} 指向 HEAD          -> OK（发布提交）
- HEAD 有 tag 但不含 v{VERSION} -> 错打（fail）
- HEAD 无 tag 且 v{VERSION} 已在历史中 -> OK（发布后 HEAD 继续前进）
- v{VERSION} 不存在             -> 漏打（fail）
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

# 兼容 `python -I` 隔离模式，并统一 UTF-8 输出（GBK 控制台防乱码，与 agent_sync.py 同口径）
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from sync_lib.core import configure_stdio  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CORE = REPO / "scripts" / "sync_lib" / "core.py"


def _git(*args):
    return subprocess.run(["git", *args], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def main(argv=None):
    configure_stdio()
    ap = argparse.ArgumentParser(prog="check_release", description="VERSION ↔ git tag 发布一致性检查")
    ap.add_argument("--strict", action="store_true",
                    help="门禁模式：漏打/错打 tag 或无法校验时以非零退出")
    strict = ap.parse_args(argv).strict

    m = re.search(r'^VERSION = "([^"]+)"', CORE.read_text(encoding="utf-8"), re.M)
    if not m:
        print("[FAIL] core.py 未找到 VERSION 常量")
        sys.exit(1)
    version = m.group(1)
    expected = f"v{version}"

    def fail(msg, *extra):
        prefix = "[FAIL]" if strict else "[提示]"
        print(f"{prefix} {msg}")
        for line in extra:
            print(f"       {line}")
        if strict:
            sys.exit(1)

    try:
        at_head = [t.strip() for t in (_git("tag", "--points-at", "HEAD").stdout or "").splitlines() if t.strip()]
        all_tags = [t.strip() for t in (_git("tag", "--list").stdout or "").splitlines() if t.strip()]
    except OSError as e:
        if strict:
            print(f"[FAIL] 无法运行 git（{e}），门禁模式拒绝放行。")
            sys.exit(1)
        print(f"[提示] 无法运行 git（{e}），跳过 tag 一致性检查。")
        return

    if expected in at_head:
        print(f"[OK] HEAD tag {at_head} 与 VERSION {version} 一致。")
        return
    if at_head:
        fail(f"HEAD tag {at_head} 与 VERSION {version} 不一致（期望 {expected}）。",
             "请删除错打的 tag 或修正 VERSION 后重新发布。")
    if expected in all_tags:
        sha = (_git("rev-list", "-n", "1", expected).stdout or "").strip()[:7]
        print(f"[OK] tag {expected} 已发布（{sha}），HEAD 在其之后，VERSION {version} 已有固定版本。")
        return
    fail(f"未找到 tag {expected}；当前版本 {version} 未发布固定版本（漏打 tag）。",
         f"发布：git tag {expected} && git push origin {expected}（tag 与 VERSION 同号）")


if __name__ == "__main__":
    main()
