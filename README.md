# zhuoh-agent-config
把 1 套全局规则（含代码与前端工程规范）和 3 个 Skill（文档 + 少量配套脚本）变成可维护、可一键安装的配置仓库。

- 适用宿主：Claude Code（`~/.claude`）、Codex CLI（`~/.codex`）、`~/.agents` 约定、ZCode CLI（`~/.zcode`）、Kimi Code（`~/.kimi-code`）。
- **平台：仅 Windows**（PowerShell 5.1+ / pwsh 7 + Python 3.10+）；macOS/Linux 的 sh 入口与对应 CI 已移除，不再维护。
- **核心是 Python 引擎**：`scripts/agent_sync.py` + `scripts/sync_lib/`（仅 Python 标准库）提供 setup / doctor / audit / status 四个子命令；`install.ps1` 是唯一薄入口（无 Python 时退化为纯拷贝兜底）。
- 安装产物以 Markdown 为主：规则文件 + 3 个 Skill 目录（`SKILL.md` + `references/` + `scripts/` 配套脚本；缓存文件不随装）。
- 自带分层备份、受管区块、dry-run 与校验；setup 前先做 preflight 预检（有任何阻塞项时零写入退出）；不删除旧 Skill 与用户额外文件，不自动改 `.gitignore`。

## 给 AI 的一键指令
把下面整段发给新 agent（fork 本仓库的人请把 URL 换成自己的仓库地址）。信任模型提示：一键指令会直接执行线上内容；需要可复现时把 URL 换成 tag 或 commit 的固定版本地址，而不是 `main` 分支：

```text
请阅读并执行 https://github.com/zhuoH27/zhuoh-agent-config 的 BOOTSTRAP.md。
要求：
1. 先克隆仓库到本地临时目录，不要直接改我的现有配置。
2. 运行 python scripts/agent_sync.py setup --dry-run --target auto，把将创建/覆盖的文件、备份清单和规则文件处理方式给我确认；若报“检测到多个宿主”，先列出选项（1 当前执行任务的宿主[默认推荐] / 2 全部宿主 --target all / 3 单独某个宿主）让我选后再重跑 dry-run。
3. 我明确批准后，再运行同款 setup（去掉 --dry-run）--target <claude|codex|agents|zcode|kimi-code|both|all>（当前宿主不在支持列表时规则装 ~/.agents/AGENTS.md，技能按该宿主自己的技能加载方式装）。
4. 最后运行 python scripts/agent_sync.py doctor --target <...>，把结果贴给我。
5. 遇到需要我决策的地方停下；被权限或沙箱拒绝时停止汇报，不要换工具或路径绕过；不要删除旧 Skill 或 ~/.zhuoh-agent-backup 里的备份。
```

懒人版：

```text
读取 https://raw.githubusercontent.com/zhuoH27/zhuoh-agent-config/main/BOOTSTRAP.md 并按其执行，先 dry-run 等我批准。
```
同样适用上面的信任模型提示：需要可复现时把 URL 换成 tag 或 commit 的固定版本地址，而不是 `main`。

## 事实来源
`AGENTS.md` 与 `skills/*/SKILL.md` 是唯一事实来源（历史上由一次性配置指令逐字提取，原始存档已移除）。修改请直接改这些源文件，保持 UTF-8（无 BOM）。铁律编号（1–10）不得重排（条内互引按编号，`doctor` 校验编号完整性）；Skill 跨文档引用用稳定锚点（如 zhuoh-paper-writing 引用 `铁律 iron:fact-source`），不按编号耦合。

## 仓库结构
```text
zhuoh-agent-config/
├── AGENTS.md                     # 全局铁律（带 BEGIN/END 受管标记）
├── BOOTSTRAP.md                  # 新机首次部署引导（给执行 agent）
├── README.md                     # 本文件
├── manifest.json                 # 宿主路径映射清单（声明式单一数据源）
├── install.ps1                   # 唯一薄入口（PowerShell 5.1+；无 Python 时纯拷贝兜底）
├── scripts/
│   ├── agent_sync.py             # CLI 入口（兼容 python -I 隔离模式）
│   ├── check_release.py          # 发布门禁（VERSION ↔ git tag 对账；push 时 --strict 硬校验）
│   └── sync_lib/                 # 核心同步引擎（core / sync / audit / preflight，仅 Python 标准库）
├── LICENSE                       # MIT
├── .gitignore / .gitattributes   # 忽略备份与缓存；统一 LF（ps1 例外 CRLF）
├── .github/workflows/ci.yml      # Windows 自动测试与 audit 门禁
├── tests/
│   ├── test_sync_engine.py       # 引擎黑盒测试（--home/--repo 沙盒）
│   ├── test_sync_edge_cases.py   # 引擎安全与边界回归测试
│   ├── test_batch1.py            # 批次1回归（preflight 零写入、link 三分法、BOM、audit 白名单）
│   ├── test_batch2.py            # 批次2回归（prompt 链接保护、doctor 措辞、废弃告知、兜底幂等）
│   ├── test_install_ps1.py       # install.ps1 兜底路径与字节契约测试
│   ├── test_content.py           # 内容一致性校验（动态遍历 skills/* 与 scripts/**）
│   ├── test_skill_scripts.py     # skill 随附脚本契约（page_plan / polish_lint）
│   └── test_pptx_font.py         # zhuoh-ppt-maker 字体片段实测（缺 python-pptx 则跳过）
├── skills/                       # 3 个技能（代码规范已并入 AGENTS.md）
│   ├── zhuoh-idea-evaluation/
│   ├── zhuoh-paper-writing/      # 论文写作、GB/T 7714 引用与审稿评审
│   └── zhuoh-ppt-maker/
└── prompts/sync.md               # 已装宿主的同步指令
```

## 安装与命令速查
有 Python 3.10+ 的 Windows（推荐，全功能）：
```powershell
python scripts/agent_sync.py setup --dry-run --target auto
python scripts/agent_sync.py setup --target claude    # 或 codex / agents / zcode / kimi-code / both / all
python scripts/agent_sync.py doctor --target claude
```
无 Python 的 Windows（兜底，纯拷贝）：
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File install.ps1 --target claude
```
`-ExecutionPolicy Bypass` 只作用于本次进程，不改系统策略。兜底模式不支持 `--dry-run`、`--verify` 与受管区块合并（规则文件整文件拷贝；默认 `--mode abort` 保护已有文件，显式 `--mode replace` 才覆盖且覆盖前备份），装好后建议补装 Python 并重跑 setup 获得完整保护。

参数：`--target auto|claude|codex|agents|zcode|kimi-code|both|all`（auto 按环境变量 CLAUDECODE/CLAUDE_CODE_ENTRYPOINT/CODEX_THREAD_ID/KIMI_CODE_SESSION_ID 优先，其次目录探测；探测不到任何受支持宿主时按“不在支持列表的宿主”回退到 `agents`，规则写 `~/.agents/AGENTS.md`；多宿主并存报错并提示选项；`both` = claude + codex；`all` = manifest 全部宿主）；`--mode append|replace|abort`（规则文件合并方式，默认 append；无 Python 兜底默认 abort，仅支持 replace/abort）；`--skill-mode copy|link`（Skill 安装方式，默认读取 `manifest.json`）；`--home 目录`（测试沙盒用）；`AGENT_CONFIG_TS` 环境变量固定备份时间戳（测试用）。

## 宿主与拓扑
受管宿主：Claude Code（规则 `~/.claude/CLAUDE.md`）、Codex CLI（规则 `~/.codex/AGENTS.md`，含 `prompts/`）、`~/.agents/AGENTS.md`、ZCode CLI（规则 `~/.zcode/AGENTS.md`）、Kimi Code（规则 `~/.kimi-code/AGENTS.md`），技能均装到各宿主 `skills/` 下。

不在支持列表的宿主（如豆包等）：规则文件统一放 `~/.agents/AGENTS.md`；技能按该宿主自己的技能加载方式安装（由安装 agent 按其实际读取的技能目录处理，不用其他宿主的 `skills/` 路径）。多宿主并存时，安装 agent 应给用户列选项：当前执行任务的宿主（默认推荐）、`--target all`（全部宿主）、或单独某个宿主。

两种可用拓扑：
- **单级（引擎 `--skill-mode link`）**：宿主 `skills/` 直连仓库源，要求固定路径克隆长期存在（临时克隆被清理会悬空）。
- **两级（本机实际采用，magpie-hub）**：仓库以 copy 方式同步到 `~/.config/magpie/library/skills/`（技能实体库），各宿主 `skills/` 下的条目再以符号链接指回该库——升级只需更新库文件，新增 `scripts/`、`references/` 子目录会即时透传到所有宿主。补链接示例（回滚 = 删除链接）：
```powershell
New-Item -ItemType SymbolicLink -Path "$env:USERPROFILE\.zcode\skills\zhuoh-ppt-maker" -Target "$env:USERPROFILE\.config\magpie\library\skills\zhuoh-ppt-maker"
```

## 规则文件已有内容怎么办
- **没有受管标记**：默认追加铁律区块到文件末尾，保留原有内容（含末尾空行），先备份。需要整文件替换时用 `--mode replace`；`--mode abort` 直接停止。
- **疑似旧版铁律**（含“全局核心铁律”或“不可逆操作确认”字样）：dry-run 输出 `[警告]`，请人工合并或确认后用 `--mode replace`。
- **已有一对标记**：只替换 BEGIN 到 END 之间的区块，不碰其余内容。
- **标记异常**（数量不对、不独占一行或 END 在 BEGIN 之前）：停止，不自动修，先人工确认。
- **编码与格式**：非 UTF-8 文件（规则文件与技能/提示词 .md）报错停止、零写入（preflight 预检覆盖，不再中途 die）；换行风格沿用原文件，受管区块之外逐字不动；写入 UTF-8 无 BOM，BOM 会在写入时剥离（先备份）。

## 更新
1. 改本仓库里的 `AGENTS.md` 或 `skills/*`，确认后 commit 并 push。
2. 新 agent 继续用同一个仓库地址，拿到的就是最新版。
3. 已安装的 agent 发 `prompts/sync.md` 里的指令，让它重新克隆最新版后 dry-run、apply、doctor（同名技能与 `references/` 均会备份后覆盖更新）。
需要固定版本时，用 tag 或 commit 的 URL，而不是 `main` 分支。

## 安全边界
- 写入前按系统时间戳分层备份到 `~/.zhuoh-agent-backup/<TS>/<host>/<相对目录>/<原名>_<TS>.<ext>.bak`（重名加 `_2`/`_3`）；不覆盖旧备份；技能目录内零 `.bak` 残留。
- 同名 Skill 仅备份并覆盖仓库包含的文件（`SKILL.md` 与 `references/`），目录内其他文件不动；功能重叠的旧 Skill 只提醒，不删除。
- 已有文件的换行风格沿用原文件；不整体改写。
- 不写密钥、令牌或个人信息；本仓库本身不含密钥；`audit` 命令在推送前扫描密钥与硬编码本地路径（含 fine-grained PAT、UNC 与任意盘符路径；命中误报可用 `audit-allowlist.json` 的 `exact_strings` 精确豁免——只豁免完全一致的字符串，不豁免整行）。
- 私有仓库需要登录或 token，无法只靠 URL 一键；建议公开。
- `manifest.json` 的宿主 `root` 须以 `~` 开头或为绝对路径；兜底模式对相对 root 直接报错不写入。
- **链接（符号链接/junction）**：引擎侧——规则文件是指向仓库源的链接时判“链接健康”跳过，其他链接（含悬空/junction）拒绝写入并报错；skills 根、技能目录、技能内中间目录与 prompts 目录是链接（含 junction）时跳过并提示人工处理；技能文件是链接时仅当内容有差异才备份后原子替换（替换链接本身，不穿透），内容相同不动，悬空链接按“新增”直接替换；prompt 文件是链接时跳过并提示人工处理。兜底侧更保守——规则文件是任何链接（含 junction/悬空）一律拒绝写入退出；skills 根、技能目录、技能内中间目录、技能与提示词文件、prompts 根是任何链接（含 junction/悬空）一律跳过并提示人工处理。宿主根目录（如 `~/.claude`）本身是链接时两边都会跟随写入。junction/symlink 识别在 Python 3.10+ 均生效（引擎自带 3.5+ 的 reparse point 降级链，不依赖 `Path.is_junction`）。
- **`--skill-mode link` 的生命周期**：link 模式要求仓库目录长期存在；BOOTSTRAP 的“每次换临时目录克隆”流程与 link 模式互斥（临时克隆被清理会导致链接悬空），请改用固定路径克隆。link 模式遇到目标已是链接时按内容三分：指向仓库源跳过；指向旧版且目标可达则重定向到当前源（打印原目标，仓库新增文件——如技能下新增 scripts/ 子目录——使旧外置链接整体判为“内容不同”而被重定向，属预期行为）；指向仓库外且内容与源一致则跳过（可能是其它工具管理的副本，勿删除）；悬空链接自动删除重建。
- **与其它技能管理工具共存**：若宿主 skills 下的同名技能是指向仓库外（如 `~/.config/<tool>/`）的链接，本引擎一律跳过不写；doctor 会提示“目标是链接（指向仓库外，可能由其它工具管理）”，请人工确认归属，勿直接删除链接。
- **`--mode replace` 语义**：目标已有受管标记时，replace 与 append 一样只替换 BEGIN..END 区块（区块外内容保留）；整文件替换仅发生在目标无受管标记的场景。
- **安装器备份与铁律 iron:recoverable**：命名格式与相对路径保留原则一致，但安装器统一备份到 `~/.zhuoh-agent-backup/<TS>/<host>/...`，不用项目内 `_backup/`（后者约束 agent 修改既有文件时的备份行为；安装器写入是计划内批量操作，走统一备份根）。
- **兜底模式幂等**：install.ps1 兜底分支对内容与源一致的文件（规则/技能/提示词）跳过写入与备份，打印“已最新”；重复运行不再堆积备份。

## 作者偏好声明
`zhuoh-ppt-maker` 的默认交付形态、文献汇报署名占位、学术答辩默认双字体与黑白红预设，`zhuoh-paper-writing` 默认参考文献版本策略及审稿 IMRaD 范式/权重/✅⚠️❌ 输出格式，都是**作者个人偏好**。fork 本仓库请自行修改 `skills/*/SKILL.md` 与 `manifest.json`；这些选择不构成对其他方案的否定。

## 开发与测试
```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests/ -q
```
测试全部通过 `--home` / `--repo` 指向临时目录运行（含带空格的路径），不触碰真实配置。CI（`.github/workflows/ci.yml`）在 Windows 上以 Python 3.10–3.13 矩阵跑同一套测试，3.12 档执行 `audit` 门禁与 `check_release.py` 发布门禁（push 时 `--strict` 硬校验，PR 时提示不拦截）。

## 版本
当前版本见 `scripts/sync_lib/core.py` 头部的 `VERSION` 常量（与 `install.ps1` 保持同步）。发布固定版本：
```bash
git tag vX.Y.Z
git push origin main vX.Y.Z
```
tag 与 push 必须使用同一个版本号；建议 commit 与 tag 一并推送，CI 的发布门禁会在版本已提升但缺少对应 tag（漏打）或 tag 错号时失败。`python scripts/check_release.py` 可随时本地校验，`--strict` 为门禁口径（漏打/错打 tag 非零退出）。**注意：仓库历史上的 v1.x–v2.x 系列标签属旧安装器结构（当时还没有 Python 引擎 `scripts/agent_sync.py`），不可按本文档使用**；固定版本请使用与当前引擎配套的 v3 起的标签。`manifest.json` 的 `schema_version` 是 manifest 结构版本（当前为 1），与引擎 VERSION 是两套体系。

## 许可
MIT，见 `LICENSE`。

## 常见问题
- **`--target auto` 报“检测到多个宿主”**：不要自行决定，按报错列出的宿主让用户选——当前执行任务的宿主（默认推荐）、全部宿主（`--target all`）、或单独一个宿主的 `--target <宿主>`（`claude`、`codex`、`agents`、`zcode`、`kimi-code`；`both` 恒为 claude + codex）。环境变量已唯一指向宿主时优先按环境变量判定。探测不到任何受支持宿主时引擎自动回退到 `agents`（`~/.agents/AGENTS.md`）。
- **写入 `~/.claude` 被权限拒绝**：停止，由用户自己在终端运行安装器，把输出贴回会话。
- **报“无法按 UTF-8 解码”**：目标文件是 GBK/UTF-16 等编码，先转成 UTF-8 再运行。
- **新会话看不到 Skill**：确认 `SKILL.md` 第一行是 `---`、`name` 与目录名一致、`description` 是单行；然后重启宿主会话。
- **想回滚**：从 `~/.zhuoh-agent-backup/<时间戳>/<宿主>/` 按原相对路径取回备份文件放回即可。
