# update-check.ps1 — zhuoh 配置更新检查（Windows；SessionStart hook 或手动运行）
# 输出协议：仅检测到更新时向 stdout 打印一行 JSON（hookSpecificOutput.additionalContext），
# 其余情况静默退出 0。任何失败 fail-open（退出 0），不阻塞会话。自带 24 小时节流。
$ErrorActionPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$zhDir = Join-Path $env:USERPROFILE '.zhuoh'
$marker = Join-Path $zhDir 'last-check.txt'
$manifestPath = Join-Path $zhDir 'manifest.json'

# ---- 24h 节流 ----
if (Test-Path $marker) {
    $last = (Get-Content $marker -TotalCount 1 -Encoding Ascii)
    try {
        if (((Get-Date) - [datetime]::ParseExact($last, 'yyyyMMdd_HHmmss', $null)).TotalHours -lt 24) { exit 0 }
    } catch {}
}
New-Item -ItemType Directory -Force -Path $zhDir | Out-Null
(Get-Date).ToString('yyyyMMdd_HHmmss') | Set-Content -Encoding Ascii $marker

function Get-IronSection([string]$text) {
    if (-not $text) { return $null }
    $m = [regex]::Match($text, '(?s)<!-- BEGIN: global-iron-rules -->(.*?)<!-- END: global-iron-rules -->')
    if ($m.Success) { return $m.Groups[1].Value } else { return $null }
}

function Normalize([string]$s) {
    if ($null -eq $s) { return '' }
    return (($s -replace "`r", '') -replace "^\uFEFF", '').Trim()
}

function Get-RemoteText([string[]]$urls) {
    foreach ($u in $urls) {
        $tmp = [IO.Path]::GetTempFileName()
        try {
            Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 8 -OutFile $tmp | Out-Null
            $t = [IO.File]::ReadAllText($tmp, [Text.Encoding]::UTF8)
            if ($t) { return $t }
        } catch {}
        finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
    }
    return $null
}

$updates = @()

# ---- 检查 1：AGENTS.md（标记对内容比对，不需要 manifest）----
$remoteText = Get-RemoteText @(
    'https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main/AGENTS.md',
    'https://gh-proxy.com/https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main/AGENTS.md'
)
if ($remoteText) {
    $remoteSec = Get-IronSection $remoteText
    if ($remoteSec) {
        $hostFiles = @(
            (Join-Path $env:USERPROFILE '.kimi-code\AGENTS.md'),
            (Join-Path $env:USERPROFILE '.claude\CLAUDE.md'),
            (Join-Path $env:USERPROFILE '.codex\AGENTS.md'),
            (Join-Path $env:USERPROFILE '.agents\AGENTS.md')
        )
        foreach ($f in $hostFiles) {
            if (-not (Test-Path $f)) { continue }
            $localSec = Get-IronSection ([IO.File]::ReadAllText($f, [Text.Encoding]::UTF8))
            if (-not $localSec) { continue }
            if ((Normalize $localSec) -ne (Normalize $remoteSec)) {
                $updates += "AGENTS.md（$(Split-Path (Split-Path $f -Parent) -Leaf)）"
            }
        }
    }
}

# ---- 检查 2：zhuoh-skills（git ls-remote HEAD vs manifest 记录的安装 SHA）----
if (Get-Command git -ErrorAction SilentlyContinue) {
    $env:GIT_TERMINAL_PROMPT = '0'
    $ls = git ls-remote https://github.com/zhuoH27/zhuoh-skills HEAD 2>$null
    $remoteSha = ''
    if ($ls) { $remoteSha = (([string]$ls) -split "`t")[0].Trim() }
    if ($remoteSha) {
        $installed = ''
        if (Test-Path $manifestPath) {
            try {
                $j = [IO.File]::ReadAllText($manifestPath, [Text.Encoding]::UTF8) | ConvertFrom-Json
                $installed = [string]$j.'zhuoh-skills'.sha
            } catch {}
        }
        if (-not $installed) {
            $updates += 'zhuoh-skills（未记录安装版本，需同步一次）'
        } elseif ($installed -ne $remoteSha) {
            $updates += 'zhuoh-skills'
        }
    }
}

# ---- 输出 ----
if ($updates.Count -gt 0) {
    $msg = 'zhuoh 配置检测到更新：' + ($updates -join '、') + '。请告知用户：配置有更新，回复“更新”即可安装（用户确认后备份，按全局指令「配置更新自检」执行）。'
    @{ hookSpecificOutput = @{ additionalContext = $msg } } | ConvertTo-Json -Compress
}
exit 0
