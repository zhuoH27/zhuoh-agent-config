# -*- coding: utf-8 -*-
"""规则同步、技能同步、提示词同步、健康体检与状态统计。"""
import json
import re
import shutil
import sys

from sync_lib.core import (
    BEGIN_MARK,
    END_MARK,
    BOM,
    VERSION,
    Manifest,
    atomic_write,
    detect_eol,
    die,
    home_base,
    is_link,
    make_backup,
    norm_text,
    points_to,
    read_utf8,
    resolve_targets,
    sha256_norm,
    sha256_raw,
    skill_dirs,
    try_link,
    ts_now,
)
from sync_lib.preflight import check_or_die

# 技能目录内可再生缓存：不同步、不比对、不随 copytree 安装
SKILL_CACHE_DIRS = {"__pycache__"}
SKILL_CACHE_SUFFIXES = {".pyc", ".pyo"}
SKILL_COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")


def _is_skill_cache(rel_parts) -> bool:
    if any(part in SKILL_CACHE_DIRS for part in rel_parts):
        return True
    name = rel_parts[-1].lower() if rel_parts else ""
    return name.endswith(tuple(SKILL_CACHE_SUFFIXES))


def skill_files(skill_dir):
    """技能目录下应同步的文件（过滤 __pycache__ / *.pyc 等可再生缓存）。"""
    out = []
    for p in skill_dir.rglob("*"):
        if not p.is_file():
            continue
        if _is_skill_cache(p.relative_to(skill_dir).parts):
            continue
        out.append(p)
    return sorted(out)


def marker_stats(text):
    tb, te = text.count(BEGIN_MARK), text.count(END_MARK)
    exact = lambda m: sum(1 for ln in text.splitlines() if ln.strip() == m)
    ordered = (tb == 1 and te == 1 and text.index(BEGIN_MARK) < text.index(END_MARK))
    return tb, te, exact(BEGIN_MARK), exact(END_MARK), ordered


def load_block(repo, rules_rel="AGENTS.md"):
    text = read_utf8(repo / rules_rel)
    tb, te, xb, xe, ordered = marker_stats(text)
    if tb != 1 or te != 1 or xb != 1 or xe != 1 or not ordered:
        die("源 AGENTS.md 的受管标记异常（须成对、独占一行且 BEGIN 在 END 之前）")
    b, e = text.index(BEGIN_MARK), text.index(END_MARK) + len(END_MARK)
    return text, text[b:e]


def plan_rules(mf, key, home, mode, repo, ts, planned=None):
    """返回 (status, target, backup, reason)。"""
    _, src_block = load_block(repo, mf.rules_src)
    tgt = mf.rules_path(key, home)
    host_root = mf.host_root(key, home)
    if points_to(tgt, repo / mf.rules_src):
        return "skip", tgt, None, "跳过：链接已指向仓库源"
    if is_link(tgt):
        return "error", tgt, None, "目标是符号链接，拒绝写入（人工处理）"
    if not tgt.exists():
        return "new", tgt, None, "新建"
    raw = tgt.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "error", tgt, None, "无法按 UTF-8 解码，请先转 UTF-8"

    tb, te, xb, xe, ordered = marker_stats(text)
    if tb == 0 and te == 0:
        if mode == "abort":
            return "abort", tgt, None, "已有内容但没有受管标记"
        bak = make_backup(
            mf.backup_root(home), tgt, ts,
            host_key=key, host_root=host_root, dry_run=True, planned=planned,
        )
        if mode == "replace":
            return "replace_file", tgt, bak, "整文件替换"
        reason = "追加受管区块"
        if "全局核心铁律" in text or "不可逆操作确认" in text:
            reason += (
                "；[警告] 疑似已有旧版未受管铁律，直接追加会重复或冲突，"
                "请人工合并，或经用户确认后改用 --mode replace"
            )
        return "append", tgt, bak, reason

    if tb != 1 or te != 1 or xb != 1 or xe != 1 or not ordered:
        return "error", tgt, None, "标记异常：受管标记须各出现恰好一次、独占一行且 BEGIN 在 END 之前"

    old = text[text.index(BEGIN_MARK):text.index(END_MARK) + len(END_MARK)]
    if norm_text(old) == norm_text(src_block):
        if raw[:3] == b"\xef\xbb\xbf":
            bak = make_backup(
                mf.backup_root(home), tgt, ts,
                host_key=key, host_root=host_root, dry_run=True, planned=planned,
            )
            return "replace_block", tgt, bak, "已最新，仅剥离 BOM"
        return "skip", tgt, None, "跳过：已最新"

    bak = make_backup(
        mf.backup_root(home), tgt, ts,
        host_key=key, host_root=host_root, dry_run=True, planned=planned,
    )
    return "replace_block", tgt, bak, "替换受管区块"


def rebuild_rules(tgt, src_block, eol):
    """替换目标文件 BEGIN..END 区块，保留其余内容与换行风格。"""
    text = read_utf8(tgt)
    body = (
        text[:text.index(BEGIN_MARK)]
        + src_block
        + text[text.index(END_MARK) + len(END_MARK):]
    )
    atomic_write(tgt, body.replace("\r\n", "\n").replace("\n", eol))


def apply_rules(mf, key, home, mode, repo, ts, dry_run, planned=None):
    st, tgt, bak, reason = plan_rules(mf, key, home, mode, repo, ts, planned=planned if dry_run else None)
    if st == "error":
        die(reason)
    if st == "abort":
        die(f"{tgt} 已有内容但没有受管标记；按 --mode abort 停止")
    if st == "skip":
        print(f"  规则文件: {reason}")
        return

    label = {
        "new": "新建",
        "append": "追加受管区块",
        "replace_block": "替换受管区块",
        "replace_file": "整文件替换",
    }[st]
    suffix = f"；{reason.split('；', 1)[1]}" if reason.startswith("追加") and "警告" in reason else ""

    if dry_run:
        print(f"  规则文件: {label}{suffix}（{tgt}）")
        if bak:
            print(f"    备份 -> {bak}")
        return

    if bak:
        real_bak = make_backup(
            mf.backup_root(home), tgt, ts,
            host_key=key, host_root=mf.host_root(key, home), dry_run=False,
        )
        print(f"    备份 -> {real_bak}")

    src_text, src_block = load_block(repo, mf.rules_src)
    if st == "replace_block" and reason.startswith("已最新"):
        rebuild_rules(tgt, src_block, detect_eol(read_utf8(tgt)))
        print("  规则文件: 已最新，仅剥离 BOM")
        return
    if st == "new":
        atomic_write(tgt, src_text.replace("\r\n", "\n"))
    elif st == "replace_file":
        eol = detect_eol(read_utf8(tgt))
        atomic_write(tgt, src_text.replace("\r\n", "\n").replace("\n", eol))
    elif st == "append":
        text = read_utf8(tgt)
        eol = detect_eol(text)
        base = norm_text(text)
        if base:
            if not base.endswith("\n"):
                base += "\n"
            body = (base + "\n" + norm_text(src_block) + "\n").replace("\n", eol)
        else:
            body = (norm_text(src_block) + "\n").replace("\n", eol)
        atomic_write(tgt, body)
    else:
        rebuild_rules(tgt, src_block, detect_eol(read_utf8(tgt)))
    print(f"  规则文件: {label}{suffix}（{tgt}）")


def _sync_skill_file(src_file, tgt_file, bak_root, host_key, host_root, ts,
                     dry_run, sd_name, rel_str, planned=None):
    is_md = src_file.suffix.lower() == ".md"
    if tgt_file.exists():
        raw = tgt_file.read_bytes()
        if is_md:
            old, new = read_utf8(tgt_file), read_utf8(src_file)
            if norm_text(old) == norm_text(new):
                if raw[:3] == BOM:
                    bak = make_backup(
                        bak_root, tgt_file, ts,
                        host_key=host_key, host_root=host_root, dry_run=dry_run,
                        planned=planned if dry_run else None,
                    )
                    if not dry_run:
                        atomic_write(tgt_file, norm_text(new).replace("\n", detect_eol(old)))
                    print(f"  Skill {sd_name} ({rel_str}): {'将' if dry_run else ''}仅剥离 BOM（备份 -> {bak}）")
                return
            payload = norm_text(new).replace("\n", detect_eol(old))
        else:
            if raw == src_file.read_bytes():
                return
            payload = src_file.read_bytes()
        bak = make_backup(
            bak_root, tgt_file, ts,
            host_key=host_key, host_root=host_root, dry_run=dry_run,
            planned=planned if dry_run else None,
        )
        if not dry_run:
            atomic_write(tgt_file, payload)
        print(f"  Skill {sd_name} ({rel_str}): {'将' if dry_run else ''}覆盖（备份 -> {bak}）")
    else:
        if not dry_run:
            payload = norm_text(read_utf8(src_file)) if is_md else src_file.read_bytes()
            atomic_write(tgt_file, payload)
        print(f"  Skill {sd_name} ({rel_str}): {'将' if dry_run else ''}新增")


def _skill_link_target_matches(src_dir, tgt_dir):
    """链接目标内容与当前源一致（按文件集与字节比较，不比较路径）。"""
    try:
        src_files = sorted(p.relative_to(src_dir).as_posix() for p in skill_files(src_dir))
        tgt_files = sorted(p.relative_to(tgt_dir).as_posix() for p in skill_files(tgt_dir))
        if src_files != tgt_files:
            return False
        return all((src_dir / rel).read_bytes() == (tgt_dir / rel).read_bytes() for rel in src_files)
    except OSError:
        return False


def _heal_or_die(sd, tgt_dir, dry_run):
    """link 模式下处理已存在的目标链接，返回 True=继续链接流程，False=跳过本技能。"""
    if points_to(tgt_dir, sd):
        print(f"  Skill {sd.name}: 跳过（链接已指向仓库源）")
        return False
    reachable = tgt_dir.is_dir()  # 跟随链接判定可达（比 exists 更严：排除解析差异）
    if not reachable:
        # 失效链接（悬空或目标不是目录）：删除链接后重建（junction 用 os.rmdir 兜底）；
        # unlink/rmdir 只移除链接本身，原目标数据不受影响
        dangling = not tgt_dir.exists()  # 跟随判定：False=目标存在但不是目录（如普通文件）
        if not dry_run:
            try:
                tgt_dir.unlink()
            except OSError:
                try:
                    tgt_dir.rmdir()
                except OSError as e:
                    die(f"无法移除失效链接 {tgt_dir}: {e}")
        if dangling:
            verb = "将修复悬空链接" if dry_run else "已清理悬空链接"
            print(f"  Skill {sd.name}: {verb}（原目标已不可达）")
        else:
            verb = "将修复失效链接" if dry_run else "已清理失效链接"
            print(f"  Skill {sd.name}: {verb}（原链接目标不是目录）")
        return True
    if _skill_link_target_matches(sd, tgt_dir):
        print(f"  Skill {sd.name}: 跳过（链接指向仓库外且内容与源一致，可能是其它工具管理的副本）")
        return False
    # 内容与源不同：记录旧目标描述后重定向（删除链接本身不影响旧目标数据）
    try:
        import os as _os
        target_desc = _os.readlink(tgt_dir)
    except OSError:
        target_desc = str(tgt_dir.resolve())
    print(f"  Skill {sd.name}: 链接指向旧目标（{target_desc}），{'将' if dry_run else ''}重定向 -> {sd}")
    if not dry_run:
        try:
            tgt_dir.unlink()
        except OSError:
            try:
                tgt_dir.rmdir()
            except OSError as e:
                die(f"无法移除链接 {tgt_dir}: {e}")
    return True


def apply_skills(mf, key, home, skill_mode, repo, ts, dry_run, planned=None):
    hs = mf.skills_dir(key, home)
    if is_link(hs):
        print(f"  Skills: 根目录是链接（{hs}），跳过（人工处理）")
        return
    bak_root = mf.backup_root(home)
    host_root = mf.host_root(key, home)
    for sd in skill_dirs(repo, mf.skills_src):
        tgt_dir = hs / sd.name
        if skill_mode == "link":
            relink = False
            if is_link(tgt_dir):
                if not _heal_or_die(sd, tgt_dir, dry_run):
                    continue
                relink = True  # 悬空修复或旧目标重定向后，真实执行会重建链接
            if dry_run:
                if points_to(tgt_dir, sd):
                    print(f"  Skill {sd.name}: 跳过（链接已指向仓库源）")
                    continue
                if relink or (not tgt_dir.exists() and not is_link(tgt_dir)):
                    print(f"  Skill {sd.name}: 将链接 -> {sd}")
                    continue
                print(f"  Skill {sd.name}: 目标已存在，将降级 Copy Mode")
            else:
                lk = try_link(sd, tgt_dir, is_dir=True)
                if lk is not None:
                    print(f"  Skill {sd.name}: 链接 -> {sd}")
                    continue
                print(f"  Skill {sd.name}: 链接失败，降级 Copy Mode")
        if is_link(tgt_dir):
            print(f"  Skill {sd.name}: 目标已是链接，跳过（人工处理）")
            continue
        if not tgt_dir.exists():
            if not dry_run:
                shutil.copytree(sd, tgt_dir, ignore=SKILL_COPY_IGNORE)
            print(f"  Skill {sd.name}: {'将' if dry_run else ''}新建")
            continue
        for src_file in skill_files(sd):
            rel = src_file.relative_to(sd)
            walk = tgt_dir
            blocked = False
            for part in rel.parts[:-1]:
                walk = walk / part
                if is_link(walk):
                    print(f"  Skill {sd.name} ({rel.as_posix()}): 中间目录是链接，跳过（人工处理）")
                    blocked = True
                    break
            if blocked:
                continue
            _sync_skill_file(
                src_file, tgt_dir / rel, bak_root, key, host_root, ts,
                dry_run, sd.name, rel.as_posix(), planned=planned,
            )
        extras = sorted(
            p.relative_to(tgt_dir).as_posix()
            for p in tgt_dir.rglob("*")
            if p.is_file()
            and not _is_skill_cache(p.relative_to(tgt_dir).parts)
            and not (sd / p.relative_to(tgt_dir)).exists()
        )
        if extras:
            print(f"  Skill {sd.name}: 目录内其他文件不动（{', '.join(extras[:3])}…）")

    repo_names = {d.name for d in skill_dirs(repo, mf.skills_src)}
    others = []
    if hs.is_dir():
        for d in hs.iterdir():
            try:
                if d.is_dir() and d.name not in repo_names:
                    others.append(d.name)
            except OSError:
                continue
        others.sort()
    if others:
        pairs = []
        for o in others:
            if o in mf.deprecated:
                pairs.append(f"{o} [已废弃: {mf.deprecated[o]}]")
            elif o in mf.overlaps:
                pairs.append(f"{o} ≈ {mf.overlaps[o]}")
            else:
                pairs.append(o)
        print(f"  现有其他 Skill（仅提醒，不删除）: {', '.join(pairs)}")


def apply_prompts(mf, key, home, repo, ts, dry_run, planned=None):
    pd = mf.prompts_dir(key, home)
    if not pd:
        return
    if is_link(pd):
        print(f"  Prompt: 目标目录是符号链接，跳过（人工处理）")
        return
    host_root = mf.host_root(key, home)
    src_dir = repo / mf.prompts_src
    for f in sorted(src_dir.glob("*.md")) if src_dir.is_dir() else []:
        tgt = pd / f.name
        if is_link(tgt):
            print(f"  Prompt {f.name}: 目标是链接，跳过（人工处理）")
            continue
        existed = tgt.exists()
        new_text = norm_text(read_utf8(f))
        if existed:
            old_text = read_utf8(tgt)
            if norm_text(old_text) == new_text:
                # 与 _sync_skill_file 同口径：内容一致仅 BOM 漂移时备份并剥离
                if tgt.read_bytes()[:3] == BOM:
                    bak = make_backup(
                        mf.backup_root(home), tgt, ts,
                        host_key=key, host_root=host_root, dry_run=dry_run,
                        planned=planned if dry_run else None,
                    )
                    if not dry_run:
                        atomic_write(tgt, new_text.replace("\n", detect_eol(old_text)))
                    print(f"  Prompt {f.name}: {'将' if dry_run else ''}仅剥离 BOM（备份 -> {bak}）")
                continue
            eol = detect_eol(old_text)
            bak = make_backup(
                mf.backup_root(home), tgt, ts,
                host_key=key, host_root=host_root, dry_run=dry_run,
                planned=planned if dry_run else None,
            )
        else:
            eol, bak = "\n", None
        if not dry_run:
            atomic_write(tgt, new_text.replace("\n", eol))
        action = ("将覆盖" if dry_run else "覆盖") if existed else ("将新建" if dry_run else "新建")
        print(f"  Prompt {f.name}: {action} -> {pd}" + (f"（备份 -> {bak}）" if bak else ""))


def cmd_setup(args, repo):
    mf = Manifest(repo)
    home = home_base(args.home)
    targets, label = resolve_targets(args.target, mf, home)
    rules_mode = args.mode or "append"
    skill_mode = args.skill_mode or mf.default_mode
    check_or_die(mf, targets, home, repo)
    print(
        f"agent-config {VERSION} setup（rules_mode={rules_mode}, skill_mode={skill_mode}）\n"
        f"宿主: {label}\n备份根目录: {mf.backup_root(home)}"
    )
    if skill_mode == "link":
        print("[提示] link 模式要求仓库目录长期存在；BOOTSTRAP 的临时克隆流程与 link 模式互斥"
              "（临时克隆被清理会导致链接悬空；请改用固定路径克隆）。")
    ts = ts_now()
    planned = set() if args.dry_run else None
    if args.dry_run:
        print("[dry-run] 以下为计划，未写入任何配置文件。")
    for key in targets:
        print(f"[{key}]")
        apply_rules(mf, key, home, rules_mode, repo, ts, args.dry_run, planned=planned)
        apply_skills(mf, key, home, skill_mode, repo, ts, args.dry_run, planned=planned)
        apply_prompts(mf, key, home, repo, ts, args.dry_run, planned=planned)
    if not args.dry_run:
        print(f"\n下一步: python scripts/agent_sync.py doctor --target {args.target}")
    else:
        print("确认后去掉 --dry-run 执行。")


def bom_note(path):
    """内容一致但仍带 BOM：提示下次 setup 自动剥离（doctor 只提示，不计问题）。"""
    try:
        with open(path, "rb") as fh:
            return "含 BOM，下次 setup 自动剥离" if fh.read(3) == BOM else ""
    except OSError:
        return ""


def verify_content(tgt, src):
    """受管区块逐字一致 + 标记顺序正确 + 铁律编号 1-10。"""
    try:
        t, s = read_utf8(tgt), read_utf8(src)
    except SystemExit:
        return False
    tb, te, xb, xe, ordered = marker_stats(t)
    if tb != 1 or te != 1 or xb != 1 or xe != 1 or not ordered:
        return False
    sb, se, sxb, sxe, sordered = marker_stats(s)
    if sb != 1 or se != 1 or sxb != 1 or sxe != 1 or not sordered:
        return False
    block = t[t.index(BEGIN_MARK):t.index(END_MARK) + len(END_MARK)]
    src_block = s[s.index(BEGIN_MARK):s.index(END_MARK) + len(END_MARK)]
    if norm_text(block) != norm_text(src_block):
        return False
    nums = sorted({int(m.group(1)) for m in re.finditer(r"(?m)^(\d+)\. \*\*", block)})
    return nums == list(range(1, 11))


def cmd_doctor(args, repo):
    mf = Manifest(repo)
    home = home_base(args.home)
    targets, _ = resolve_targets(args.target, mf, home)
    issues = []
    for key in targets:
        tgt, src = mf.rules_path(key, home), repo / mf.rules_src
        if points_to(tgt, src):
            print(f"[{key}] 规则文件: 链接健康")
        elif not tgt.exists():
            issues.append(f"[{key}] 规则文件缺失: {tgt}")
        elif not verify_content(tgt, src):
            issues.append(f"[{key}] 规则文件内容与仓库不一致（受管区块/铁律 1-10/UTF-8）")
        else:
            note = bom_note(tgt)
            print(f"[{key}] 规则文件: 一致（受管区块）" + (f"；{note}" if note else ""))

        hs = mf.skills_dir(key, home)
        for sd in skill_dirs(repo, mf.skills_src):
            tp_dir = hs / sd.name
            if is_link(tp_dir) and not points_to(tp_dir, sd):
                print(f"[{key}] Skill {sd.name}: 目标是链接（指向仓库外，可能由其它工具管理）——"
                      f"请人工确认归属，勿直接删除")
                continue
            for sf in skill_files(sd):
                rel = sf.relative_to(sd)
                tp = hs / sd.name / rel
                if not tp.exists():
                    issues.append(f"[{key}] Skill 文件缺失: {sd.name}/{rel.as_posix()}")
                    continue
                same = (
                    (sha256_norm(tp) == sha256_norm(sf))
                    if sf.suffix.lower() == ".md"
                    else (sha256_raw(tp) == sha256_raw(sf))
                )
                if not same:
                    issues.append(f"[{key}] Skill 与仓库不一致: {sd.name}/{rel.as_posix()}")
                elif sf.suffix.lower() == ".md":
                    note = bom_note(tp)
                    if note:
                        print(f"[{key}] Skill {sd.name}/{rel.as_posix()}: {note}")

        repo_names = {d.name for d in skill_dirs(repo, mf.skills_src)}
        if hs.is_dir():
            stale = []
            for d in hs.iterdir():
                try:
                    if d.is_dir() and d.name not in repo_names and d.name in mf.deprecated:
                        stale.append(d.name)
                except OSError:
                    continue
            for name in sorted(stale):
                print(f"[{key}] Skill {name} [已废弃: {mf.deprecated[name]}]——仅提醒，不删除；建议手动清理")

        pd = mf.prompts_dir(key, home)
        if pd:
            src_prompts = repo / mf.prompts_src
            for pf in sorted(src_prompts.glob("*.md")) if src_prompts.is_dir() else []:
                tp = pd / pf.name
                if not tp.exists():
                    issues.append(f"[{key}] Prompt 缺失: {pf.name}")
                elif sha256_norm(tp) != sha256_norm(pf):
                    issues.append(f"[{key}] Prompt 与仓库不一致: {pf.name}")
                else:
                    note = bom_note(tp)
                    if note:
                        print(f"[{key}] Prompt {pf.name}: {note}")

    if issues:
        for i in issues:
            print(f"[警告] {i}")
        sys.exit(2)
    print("doctor: 全部健康")


def cmd_status(args, repo):
    mf = Manifest(repo)
    home = home_base(args.home)
    repo_skills = [d.name for d in skill_dirs(repo, mf.skills_src)]
    out = {"version": VERSION, "mode": mf.default_mode, "skills_expected": len(repo_skills), "hosts": {}}
    for key in mf.hosts:
        root = mf.host_root(key, home)
        hs = mf.skills_dir(key, home)
        installed_skills = [
            name for name in repo_skills if (hs / name / "SKILL.md").exists()
        ]
        host_info = {
            "root": str(root),
            "rules_exists": mf.rules_path(key, home).exists(),
            "skills": installed_skills,
        }
        pd = mf.prompts_dir(key, home)
        if pd:
            src_prompts = repo / mf.prompts_src
            expected_prompts = [p.name for p in sorted(src_prompts.glob("*.md"))] if src_prompts.is_dir() else []
            host_info["prompts"] = [name for name in expected_prompts if (pd / name).exists()]
        out["hosts"][key] = host_info

    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"agent-config {VERSION}（skill_mode={mf.default_mode}）")
        for key, v in out["hosts"].items():
            extra = f" prompts={len(v['prompts'])}" if "prompts" in v else ""
            print(
                f"{key}: rules={'有' if v['rules_exists'] else '无'} "
                f"skills={len(v['skills'])}/{len(repo_skills)}{extra} root={v['root']}"
            )
