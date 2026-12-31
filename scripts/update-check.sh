#!/usr/bin/env bash
# update-check.sh — zhuoh 配置更新检查（macOS/Linux；语义与 update-check.ps1 一致）
# 输出协议：仅检测到更新时向 stdout 打印一行 JSON（hookSpecificOutput.additionalContext），
# 其余情况静默退出 0。任何失败 fail-open（退出 0），不阻塞会话。
# 24 小时节流仅在检查成功后写入标记；失败/离线不写，下次会话自动重试。
# 耗时上限：HTTP 每路 5 秒 ×2、git 网络操作 10 秒（无 GNU timeout 的平台用内置看门狗），配合 hook timeout=30。
# 可覆盖环境变量（测试/受限网络）：ZHUOH_HOME、ZHUOH_REMOTE_BASE（http(s) 基址或本地目录）、
# ZHUOH_MIRROR_PREFIX（http(s) 回退镜像前缀，默认禁用；设置后启用，覆盖 AGENTS.md 比对与 zhuoh-skills git 两路，
# 仅直连失败后回退，none 或空=禁用）、ZHUOH_SKILLS_GIT（zhuoh-skills 仓库地址）。
set -u

ZH_HOME="${ZHUOH_HOME:-$HOME}"
ZH_DIR="$ZH_HOME/.zhuoh"
MARKER="$ZH_DIR/last-check.txt"
MANIFEST="$ZH_DIR/manifest.json"
REMOTE_BASE="${ZHUOH_REMOTE_BASE:-https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main}"
MIRROR_PREFIX="${ZHUOH_MIRROR_PREFIX-}"  # 默认禁用；设置 http(s) 前缀（如 https://gh-proxy.com/）才启用
SKILLS_GIT="${ZHUOH_SKILLS_GIT:-https://github.com/zhuoH27/zhuoh-skills}"

REMOTE_BASE="${REMOTE_BASE%/}"
[ "$MIRROR_PREFIX" = "none" ] && MIRROR_PREFIX=""
if [ -n "$MIRROR_PREFIX" ]; then
  case "$MIRROR_PREFIX" in
    */) ;;
    *) MIRROR_PREFIX="$MIRROR_PREFIX/" ;;
  esac
fi

parse_ts() {
  local s="$1"
  if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
    date -j -f '%Y%m%d_%H%M%S' "$s" +%s 2>/dev/null
  else
    date -d "${s:0:8} ${s:9:2}:${s:11:2}:${s:13:2}" +%s 2>/dev/null
  fi
}

run_with_timeout() { # $1=秒数，其余为命令；无 GNU timeout 时用后台看门狗兜底
  local secs="$1"; shift
  if command -v timeout >/dev/null 2>&1; then
    timeout "$secs" "$@"
    return $?
  fi
  "$@" &
  local pid=$!
  ( sleep "$secs"; kill "$pid" 2>/dev/null ) &
  local wd=$!
  wait "$pid" 2>/dev/null
  local rc=$?
  kill "$wd" 2>/dev/null
  wait "$wd" 2>/dev/null
  return $rc
}

# ---- 24h 节流（仅在上次检查成功后生效）----
if [ -f "$MARKER" ]; then
  last=$(head -n1 "$MARKER" 2>/dev/null || true)
  last_epoch=$(parse_ts "${last:-}" || true)
  if [ -n "${last_epoch:-}" ] && [ $(( $(date +%s) - last_epoch )) -lt 86400 ]; then
    exit 0
  fi
fi

norm() {
  local bom
  bom=$(printf '\357\273\277')
  tr -d '\r' | sed "1s/^$bom//" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | sed '/^$/d'
}

section() {
  sed -n '/<!-- BEGIN: global-iron-rules -->/,/<!-- END: global-iron-rules -->/p' | sed '1d;$d'
}

json_escape() {
  sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\000-\037'
}

ver_of() { # 取标记对内 "global-iron-rules version: X.Y.Z" 的版本号
  printf '%s' "$1" | sed -n 's/.*global-iron-rules version: \([0-9][0-9.]*\).*/\1/p' | head -n1
}

updates=""
add() { updates="${updates}${updates:+、}$1"; }
ok=1
mark_fail() { ok=0; }

fetch_agents() { # $1 = base：http(s) 基址走网络，否则视为本地目录
  case "$1" in
    http://*|https://*) curl -fsS --max-time 5 "$1/AGENTS.md" 2>/dev/null ;;
    *) cat "$1/AGENTS.md" 2>/dev/null ;;
  esac
}

# ---- 检查 1：AGENTS.md（标记对内部比对，不需要 manifest）----
remote=$(fetch_agents "$REMOTE_BASE" || true)
if [ -z "$remote" ] && [ -n "$MIRROR_PREFIX" ]; then
  case "$REMOTE_BASE" in
    http://*|https://*) remote=$(curl -fsS --max-time 5 "${MIRROR_PREFIX}${REMOTE_BASE}/AGENTS.md" 2>/dev/null || true) ;;
  esac
fi
if [ -n "$remote" ]; then
  remote_sec=$(printf '%s' "$remote" | section | norm)
  if [ -z "$remote_sec" ]; then
    mark_fail
  else
    for f in "$ZH_HOME/.kimi-code/AGENTS.md" "$ZH_HOME/.claude/CLAUDE.md" "$ZH_HOME/.codex/AGENTS.md" "$ZH_HOME/.agents/AGENTS.md"; do
      [ -f "$f" ] || continue
      local_sec=$(section < "$f" | norm)
      [ -n "$local_sec" ] || continue
      if [ "$local_sec" != "$remote_sec" ]; then
        lv=$(ver_of "$local_sec"); rv=$(ver_of "$remote_sec")
        if [ -n "$lv" ] && [ -n "$rv" ] && [ "$lv" != "$rv" ]; then
          add "AGENTS.md（$(basename "$(dirname "$f")"), ${lv} → ${rv}）"
        else
          add "AGENTS.md（$(basename "$(dirname "$f")")）"
        fi
      fi
    done
  fi
else
  mark_fail
fi

# ---- 检查 2：zhuoh-skills（git ls-remote HEAD vs manifest 记录的安装 SHA）----
if command -v git >/dev/null 2>&1; then
  export GIT_TERMINAL_PROMPT=0
  remote_sha=$(run_with_timeout 10 git ls-remote "$SKILLS_GIT" HEAD 2>/dev/null | cut -f1 || true)
  if [ -z "$remote_sha" ] && [ -n "$MIRROR_PREFIX" ]; then
    case "$SKILLS_GIT" in
      http://*|https://*) remote_sha=$(run_with_timeout 10 git ls-remote "${MIRROR_PREFIX}${SKILLS_GIT}" HEAD 2>/dev/null | cut -f1 || true) ;;
    esac
  fi
  if [ -n "$remote_sha" ]; then
    installed=""
    if [ -f "$MANIFEST" ]; then
      # 取 "zhuoh-skills" 之后的第一个 "sha" 值（manifest 为 SKILLS.md 规定的单条目格式）
      installed=$(sed 's/.*"zhuoh-skills"//' "$MANIFEST" | grep -o '"sha"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n1 | sed 's/.*: *"\([^"]*\)".*/\1/' || true)
    fi
    if [ -z "$installed" ]; then
      add "zhuoh-skills（未记录安装版本，需同步一次）"
    elif [ "$installed" != "$remote_sha" ]; then
      add "zhuoh-skills"
    fi
  else
    mark_fail
  fi
fi

# ---- 输出 ----
if [ -n "$updates" ]; then
  # shellcheck disable=SC1111  # 消息中的中文引号“”为有意排版
  msg="zhuoh 配置检测到更新：${updates}。请告知用户：配置有更新，回复“更新”即可安装（用户确认后备份，按全局指令「配置更新自检」执行；变更内容见 zhuoh-agent-config 仓库 CHANGELOG.md）。"
  printf '{"hookSpecificOutput":{"additionalContext":"%s"}}\n' "$(printf '%s' "$msg" | json_escape)"
fi

# ---- 检查成功后才写节流标记 ----
if [ "$ok" -eq 1 ]; then
  mkdir -p "$ZH_DIR" 2>/dev/null && date +%Y%m%d_%H%M%S > "$MARKER" 2>/dev/null
fi
exit 0
