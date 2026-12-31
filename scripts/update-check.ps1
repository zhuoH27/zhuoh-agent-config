# update-check.ps1 — zhuoh 配置更新检查（Windows；SessionStart hook 或手动运行）
# 输出协议：仅检测到更新时向 stdout 打印一行 JSON（hookSpecificOutput.additionalContext），
# 其余情况静默退出 0。任何失败 fail-open（退出 0），不阻塞会话。
# 24 小时节流仅在检查成功后写入标记；失败/离线不写，下次会话自动重试。
# 耗时上限：HTTP 每路 5 秒 ×2、git 网络操作 10 秒，配合 hook timeout=30。
# 可覆盖环境变量（测试/受限网络）：ZHUOH_HOME、ZHUOH_REMOTE_BASE（http(s) 基址或本地目录）、
# ZHUOH_MIRROR_PREFIX（http(s) 回退镜像前缀，默认 https://gh-proxy.com/，设为 none 或空禁用）、
# ZHUOH_SKILLS_GIT（zhuoh-skills 仓库地址）。
# 注意：本文件必须以 UTF-8 BOM 开头（Windows PowerShell 5.1 对无 BOM 文件按 ANSI 解析会崩溃）。
$ErrorActionPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$zhHome = if ($env:ZHUOH_HOME) { $env:ZHUOH_HOME } else { $env:USERPROFILE }
$zhDir = Join-Path $zhHome '.zhuoh'
$marker = Join-Path $zhDir 'last-check.txt'
$manifestPath = Join-Path $zhDir 'manifest.json'
$remoteBase = if ($env:ZHUOH_REMOTE_BASE) { $env:ZHUOH_REMOTE_BASE } else { 'https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main' }
$remoteBase = $remoteBase.TrimEnd('/')
# 未设=默认镜像；显式空或 none=禁用（区分 $null，见 INSTALL.md 环境变量说明）
$mirrorPrefix = [Environment]::GetEnvironmentVariable('ZHUOH_MIRROR_PREFIX')
if ($null -eq $mirrorPrefix) { $mirrorPrefix = 'https://gh-proxy.com/' }
if (-not $mirrorPrefix -or $mirrorPrefix -eq 'none') { $mirrorPrefix = '' }
elseif (-not $mirrorPrefix.EndsWith('/')) { $mirrorPrefix = $mirrorPrefix + '/' }
$skillsGit = if ($env:ZHUOH_SKILLS_GIT) { $env:ZHUOH_SKILLS_GIT } else { 'https://github.com/zhuoH27/zhuoh-skills' }

# ---- 24h 节流（仅在上次检查成功后生效）----
if (Test-Path $marker) {
    $last = (Get-Content $marker -TotalCount 1 -Encoding Ascii)
    try {
        if (((Get-Date) - [datetime]::ParseExact($last, 'yyyyMMdd_HHmmss', [Globalization.CultureInfo]::InvariantCulture)).TotalHours -lt 24) { exit 0 }
    } catch {}
}

function Get-IronSection([string]$text) {
    if (-not $text) { return $null }
    $m = [regex]::Match($text, '(?s)<!-- BEGIN: global-iron-rules -->(.*?)<!-- END: global-iron-rules -->')
    if ($m.Success) { return $m.Groups[1].Value } else { return $null }
}

# 与 update-check.sh 的 norm 一致：去 CR、去 BOM、逐行去首尾空白、删空行
function Normalize([string]$s) {
    if ($null -eq $s) { return '' }
    $s = ($s -replace "`r", '') -replace "^\uFEFF", ''
    $lines = @($s -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
    return ($lines -join "`n")
}

function Get-AgentsText([string]$base) {
    if ($base -notmatch '^https?://') {
        $p = Join-Path $base 'AGENTS.md'
        if (Test-Path $p) { return [IO.File]::ReadAllText($p, [Text.Encoding]::UTF8) }
        return $null
    }
    $urls = @("$base/AGENTS.md")
    if ($mirrorPrefix) { $urls += "$mirrorPrefix$base/AGENTS.md" }
    foreach ($u in $urls) {
        $tmp = [IO.Path]::GetTempFileName()
        try {
            Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 5 -OutFile $tmp | Out-Null
            $t = [IO.File]::ReadAllText($tmp, [Text.Encoding]::UTF8)
            if ($t) { return $t }
        } catch {}
        finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
    }
    return $null
}

function Get-LsRemoteSha([string]$repo) {
    # git ls-remote 限 10 秒，防止网络黑洞拖死 hook
    $outFile = [IO.Path]::GetTempFileName()
    $errFile = [IO.Path]::GetTempFileName()
    $ls = ''
    try {
        $proc = Start-Process -FilePath 'git' -ArgumentList @('ls-remote', $repo, 'HEAD') -NoNewWindow -PassThru -RedirectStandardOutput $outFile -RedirectStandardError $errFile
        if ($proc.WaitForExit(10000)) {
            $ls = [IO.File]::ReadAllText($outFile).Trim()
        } else {
            try { $proc.Kill() } catch {}
        }
    } catch {}
    finally { Remove-Item $outFile, $errFile -ErrorAction SilentlyContinue }
    if ($ls) { return (($ls -split "`n")[0] -split "`t")[0].Trim() }
    return ''
}

$updates = @()
$ok = $true

# ---- 检查 1：AGENTS.md（标记对内部比对，不需要 manifest）----
$remoteText = Get-AgentsText $remoteBase
if ($remoteText) {
    $remoteSec = Get-IronSection $remoteText
    if (-not $remoteSec) {
        $ok = $false
    } else {
        $hostFiles = @(
            (Join-Path $zhHome '.kimi-code/AGENTS.md'),
            (Join-Path $zhHome '.claude/CLAUDE.md'),
            (Join-Path $zhHome '.codex/AGENTS.md'),
            (Join-Path $zhHome '.agents/AGENTS.md')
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
} else {
    $ok = $false
}

# ---- 检查 2：zhuoh-skills（git ls-remote HEAD vs manifest 记录的安装 SHA）----
if (Get-Command git -ErrorAction SilentlyContinue) {
    $env:GIT_TERMINAL_PROMPT = '0'
    $remoteSha = Get-LsRemoteSha $skillsGit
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
    } else {
        $ok = $false
    }
}

# ---- 输出 ----
if ($updates.Count -gt 0) {
    $msg = 'zhuoh 配置检测到更新：' + ($updates -join '、') + '。请告知用户：配置有更新，回复“更新”即可安装（用户确认后备份，按全局指令「配置更新自检」执行）。'
    @{ hookSpecificOutput = @{ additionalContext = $msg } } | ConvertTo-Json -Compress
}

# ---- 检查成功后才写节流标记 ----
if ($ok) {
    New-Item -ItemType Directory -Force -Path $zhDir | Out-Null
    (Get-Date).ToString('yyyyMMdd_HHmmss', [Globalization.CultureInfo]::InvariantCulture) | Set-Content -Encoding Ascii $marker
}
exit 0
