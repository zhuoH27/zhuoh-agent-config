#!/usr/bin/env bash
# update-check.sh — zhuoh 配置更新检查（macOS/Linux；语义与 update-check.ps1 一致）
# 输出协议：仅检测到更新时向 stdout 打印一行 JSON（hookSpecificOutput.additionalContext），
# 其余情况静默退出 0。任何失败 fail-open（退出 0），不阻塞会话。自带 24 小时节流。
set -u

ZH_DIR="$HOME/.zhuoh"
MARKER="$ZH_DIR/last-check.txt"
MANIFEST="$ZH_DIR/manifest.json"

parse_ts() {
  local s="$1"
  date -d "${s:0:8} ${s:9:2}:${s:11:2}:${s:13:2}" +%s 2>/dev/null && return
  date -j -f '%Y%m%d_%H%M%S' "$s" +%s 2>/dev/null
}

# ---- 24h 节流 ----
if [ -f "$MARKER" ]; then
  last=$(head -n1 "$MARKER" 2>/dev/null || true)
  last_epoch=$(parse_ts "${last:-}" || true)
  if [ -n "${last_epoch:-}" ] && [ $(( $(date +%s) - last_epoch )) -lt 86400 ]; then
    exit 0
  fi
fi
mkdir -p "$ZH_DIR"
date +%Y%m%d_%H%M%S > "$MARKER"

norm() { tr -d '\r' | sed '1s/^\xEF\xBB\xBF//' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | sed '/^$/d'; }

section() {
  sed -n '/<!-- BEGIN: global-iron-rules -->/,/<!-- END: global-iron-rules -->/p' | sed '1d;$d'
}

updates=""
add() { updates="${updates}${updates:+、}$1"; }

# ---- 检查 1：AGENTS.md（标记对内容比对，不需要 manifest）----
remote=""
for u in \
  "https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main/AGENTS.md" \
  "https://gh-proxy.com/https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main/AGENTS.md"
do
  remote=$(curl -fsS --max-time 8 "$u" 2>/dev/null || true)
  [ -n "$remote" ] && break
done
if [ -n "$remote" ]; then
  remote_sec=$(printf '%s' "$remote" | section | norm)
  for f in "$HOME/.kimi-code/AGENTS.md" "$HOME/.claude/CLAUDE.md" "$HOME/.codex/AGENTS.md" "$HOME/.agents/AGENTS.md"; do
    [ -f "$f" ] || continue
    local_sec=$(section < "$f" | norm)
    [ -n "$local_sec" ] || continue
    if [ "$local_sec" != "$remote_sec" ]; then
      add "AGENTS.md（$(basename "$(dirname "$f")")）"
    fi
  done
fi

# ---- 检查 2：zhuoh-skills（git ls-remote HEAD vs manifest 记录的安装 SHA）----
if command -v git >/dev/null 2>&1; then
  export GIT_TERMINAL_PROMPT=0
  remote_sha=$(git ls-remote https://github.com/zhuoH27/zhuoh-skills HEAD 2>/dev/null | cut -f1 || true)
  if [ -n "$remote_sha" ]; then
    installed=""
    if [ -f "$MANIFEST" ]; then
      installed=$(grep -A3 '"zhuoh-skills"' "$MANIFEST" | grep -m1 '"sha"' | sed 's/.*"sha"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/' || true)
    fi
    if [ -z "$installed" ]; then
      add "zhuoh-skills（未记录安装版本，需同步一次）"
    elif [ "$installed" != "$remote_sha" ]; then
      add "zhuoh-skills"
    fi
  fi
fi

# ---- 输出 ----
if [ -n "$updates" ]; then
  msg="zhuoh 配置检测到更新：${updates}。请告知用户：配置有更新，回复“更新”即可安装（用户确认后备份，按全局指令「配置更新自检」执行）。"
  printf '{"hookSpecificOutput":{"additionalContext":"%s"}}\n' "$msg"
fi
exit 0
