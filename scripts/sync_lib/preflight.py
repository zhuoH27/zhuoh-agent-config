# -*- coding: utf-8 -*-
"""setup 前置校验：任何写入前对全部 target 做只读预检。

收集所有硬阻塞项后一次性报告并退出（exit 1），保证零写入；
dry-run 与 apply 共用本模块，dry-run 计划不会漏报。

校验口径与 apply 阶段完全一致：apply 可能“循环中途 die 造成半截写入”的
结构性与编码问题（标记不独占一行、非 UTF-8 的 .md、路径被占用等）都在此硬阻塞。
"""
import sys
from pathlib import Path

from sync_lib.core import (
    is_link,
    marker_stats,
    points_to,
    skill_dirs,
    skill_files,
)


def _decode_err(path):
    """现存文件的读取/UTF-8 解码检查；返回错误描述或 None。"""
    try:
        Path(path).read_bytes().decode("utf-8-sig")
    except OSError:
        return "无法读取"
    except UnicodeDecodeError:
        return "无法按 UTF-8 解码"
    return None


def _marker_err(text, *, allow_missing):
    """受管标记全口径（含独占一行），与 plan_rules/load_block 同标准。"""
    tb, te, xb, xe, ordered = marker_stats(text)
    if tb == 0 and te == 0 and allow_missing:
        return None  # 无标记：append/replace/abort 三模式均可处理
    if tb != 1 or te != 1 or xb != 1 or xe != 1 or not ordered:
        return "标记异常（须各出现恰好一次、独占一行且 BEGIN 在 END 之前）"
    return None


def _rules_tgt_err(tgt, src, rules_mode):
    """规则目标可处理：不存在/是健康链接（指向仓库源）/标记正常的 UTF-8 文本。"""
    if is_link(tgt):
        # 与 plan_rules 口径一致：仅指向仓库源的链接判健康放行（apply 将跳过），
        # 其余链接（含悬空）在此前置硬阻塞，避免 apply 循环中途 die 造成半截写入
        return None if points_to(tgt, src) else "规则文件是链接（非指向仓库源，含悬空），拒绝写入"
    if not tgt.exists():
        return None
    if tgt.is_dir():
        return "规则文件路径被目录占用（不是普通文件）"
    err = _decode_err(tgt)
    if err:
        return err
    text = Path(tgt).read_bytes().decode("utf-8-sig")
    tb, te, _, _, _ = marker_stats(text)
    if tb == 0 and te == 0 and rules_mode == "abort":
        return "已有内容但没有受管标记（--mode abort 停止）"
    return _marker_err(text, allow_missing=True)


def _rules_src_err(src):
    """源规则可读且标记正常（与 load_block 同口径），坏了就零写入退出。"""
    err = _decode_err(src)
    if err:
        return f"源规则文件 {src}: {err}"
    text = Path(src).read_bytes().decode("utf-8-sig")
    err = _marker_err(text, allow_missing=False)
    return f"源规则文件 {src}: {err}" if err else None


def collect(mf, targets, home, repo, rules_mode="append"):
    """返回硬阻塞项列表；空列表 = 可以继续。"""
    issues = []
    src_rules = Path(repo) / mf.rules_src
    err = _rules_src_err(src_rules)
    if err:
        issues.append(err)

    # 源 .md 编码预检（apply 会 read_utf8；坏文件应零写入退出而非中途 die）
    for sd in skill_dirs(repo, mf.skills_src):
        for sf in skill_files(sd):
            if sf.suffix.lower() == ".md":
                e = _decode_err(sf)
                if e:
                    issues.append(f"源技能文件 {sf}: {e}")
    src_prompts_dir = Path(repo) / mf.prompts_src
    if src_prompts_dir.is_dir():
        for pf in sorted(src_prompts_dir.glob("*.md")):
            e = _decode_err(pf)
            if e:
                issues.append(f"源提示词文件 {pf}: {e}")

    for key in targets:
        host_root = mf.host_root(key, home)
        if is_link(host_root) and not host_root.is_dir():
            issues.append(f"[{key}] 宿主根目录 {host_root} 是悬空/失效链接")
        elif host_root.exists() and not host_root.is_dir():
            issues.append(f"[{key}] 宿主根目录 {host_root} 存在且不是目录")

        rules = mf.rules_path(key, home)
        err = _rules_tgt_err(rules, src_rules, rules_mode)
        if err:
            issues.append(f"[{key}] 规则文件 {rules}: {err}")

        hs = mf.skills_dir(key, home)
        if is_link(hs):
            pass  # apply_skills 自身会跳过并提示，不穿透链接外部内容，不属硬阻塞
        else:
            if hs.exists() and not hs.is_dir():
                issues.append(f"[{key}] skills 路径 {hs} 存在且不是目录")
            for sd in skill_dirs(repo, mf.skills_src):
                tgt_dir = hs / sd.name
                if is_link(tgt_dir):
                    continue  # 链接（含悬空）由 apply_skills 的三分法处理
                if tgt_dir.exists() and not tgt_dir.is_dir():
                    issues.append(f"[{key}] 技能目标 {tgt_dir} 存在且不是目录")
                    continue
                for sf in skill_files(sd):
                    rel = sf.relative_to(sd)
                    walk = tgt_dir
                    skip = False
                    for part in rel.parts[:-1]:
                        walk = walk / part
                        if is_link(walk):
                            skip = True  # apply 将跳过该文件（人工处理），不 die
                            break
                        if walk.exists() and not walk.is_dir():
                            issues.append(f"[{key}] 中间路径 {walk} 存在且不是目录")
                            skip = True
                            break
                    if skip:
                        continue
                    tp = tgt_dir / rel
                    # apply 会穿透读取链接目标内容，链接到目录/普通目录占用文件路径都会 die
                    if tp.exists() and tp.is_dir():
                        issues.append(f"[{key}] 技能文件目标 {tp} 被目录占用")
                        continue
                    if tp.exists() and sf.suffix.lower() == ".md":
                        e = _decode_err(tp)
                        if e:
                            issues.append(f"[{key}] 技能文件 {tp}: {e}")

        pd = mf.prompts_dir(key, home)
        if pd and pd.exists() and not pd.is_dir():
            issues.append(f"[{key}] prompts 路径 {pd} 存在且不是目录")
        elif pd and pd.is_dir() and not is_link(pd):
            for pf in sorted(src_prompts_dir.glob("*.md")) if src_prompts_dir.is_dir() else []:
                tp = pd / pf.name
                if is_link(tp):
                    continue  # apply_prompts 对链接提示词跳过（人工处理）
                if tp.exists() and tp.is_dir():
                    issues.append(f"[{key}] 提示词目标 {tp} 被目录占用")
                    continue
                if tp.exists():
                    e = _decode_err(tp)
                    if e:
                        issues.append(f"[{key}] 提示词文件 {tp}: {e}")
    return issues


def check_or_die(mf, targets, home, repo, rules_mode="append"):
    issues = collect(mf, targets, home, repo, rules_mode)
    if issues:
        print("preflight: 发现以下阻塞项，未写入任何文件：", file=sys.stderr)
        for i in issues:
            print(f"  [阻塞] {i}", file=sys.stderr)
        sys.exit(1)
    return issues
