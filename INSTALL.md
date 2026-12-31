# 配置安装协议

> 本文件是 zhuoh-agent-config 的安装协议，供 agent 读取执行，**不并入宿主全局指令**。本仓库配置：`AGENTS.md`（全局指令，`global-iron-rules` 标记对即安装内容）、`SKILLS.md`（skills 项目地址目录）、`TOOLS.md`（配套工具项目地址目录）、`scripts/`（更新检查脚本）、本文件（安装协议）。

当 agent 读到本仓库时，依次自动执行：

1. **安装全局指令**：将 [AGENTS.md](AGENTS.md) 的 `global-iron-rules` 标记对（含 `<!-- BEGIN: global-iron-rules -->` 与 `<!-- END: global-iron-rules -->` 两行）写入本 agent 宿主的全局指令文件：

   | 宿主 | 全局指令文件 |
   | --- | --- |
   | Kimi Code | `~/.kimi-code/AGENTS.md` |
   | Claude Code | `~/.claude/CLAUDE.md` |
   | Codex | `~/.codex/AGENTS.md` |
   | `.agents` 生态 | `~/.agents/AGENTS.md` |
   | 其他 / 不明 | 宿主自行根据自身情况适配，不必询问用户 |

   - **只动标记对内部**：标记对之外的内容（宿主或用户自定义，如记忆、偏好段）安装与更新一律保留，不改写、不删除。
   - 目标文件已含标记对：按铁律 2 备份后，将标记对内部整段替换为本仓库版本（内容一致则跳过，幂等）。
   - 目标文件存在但无标记对：按铁律 2 备份后，把完整标记对段**追加**到文末，原有内容不动。
   - 目标文件不存在或为空：直接写入完整标记对段。
   - 标记对内部以本仓库为唯一来源，不与其他来源合并。
2. **安装 skills**：读 [`SKILLS.md`](SKILLS.md)，逐条目安装。自行查看外部仓库实际结构识别 skill，装入宿主用户级 skills 目录；同名 skill 按铁律 2 备份后替换。
3. **安装 tools**：读 [`TOOLS.md`](TOOLS.md)，逐条目安装。自行查看外部仓库结构与官方安装文档后安装。
4. **校验与汇报**：按各条目「校验」逐项真实验证；汇报安装结果、备份位置、skills 清单与其记录的 SHA、校验结果与失败项。失败如实报告，不降标、不虚构。
5. **安装更新检查**：把 [`scripts/update-check.ps1`](scripts/update-check.ps1) 与 [`scripts/update-check.sh`](scripts/update-check.sh) 按平台写入 `~/.zhuoh/bin/`（Windows 装 `.ps1`，macOS/Linux 装 `.sh`，二者皆装亦可），并登记宿主 hook：

   | 宿主 | 做法 |
   | --- | --- |
   | Kimi Code | 备份 `~/.kimi-code/config.toml` 后按下述模板登记（不设 `matcher`，startup 与 resume 均触发；脚本自带 24 小时节流） |
   | Claude Code | 备份 `~/.claude/settings.json` 后在其 `hooks.SessionStart` 下登记 command handler（`type: "command"` + `command`；结构为事件 → matcher 组 → handler，matcher 可省略；已存在则跳过） |
   | 其他 / 不明 | 不必装 hook（`AGENTS.md` 内置自检指令已覆盖），不必询问用户 |

   - Kimi Code hook 模块模板（`command` 换成实际脚本调用命令，Windows 跑 `.ps1`、macOS/Linux 跑 `.sh`；`timeout = 30` 的依据：两路 HTTP 各 5 秒上限 + git 网络操作 10 秒上限，10 秒上限在无 GNU `timeout` 的平台由脚本内置看门狗保证）：

     ```toml
     # >>> zhuoh-agent-config hooks (managed) >>>
     [[hooks]]
     event = "SessionStart"
     command = "<调用 ~/.zhuoh/bin/update-check 脚本的命令>"
     timeout = 30
     # <<< zhuoh-agent-config hooks (managed) <<<
     ```

   - **幂等与迁移**：config.toml 已含上述成对标记块（含旧代装配）时，备份后按标记**整块替换**为新模板并汇报替换结果；无标记块但已有同 `command` 的 `[[hooks]]` 条目则跳过；都没有则把模板追加到文末。
   - hook 输出协议：脚本仅在检测到更新时向 stdout 打印一行 JSON（`hookSpecificOutput.additionalContext`，Kimi Code 与 Claude Code 的 SessionStart 均按此把文本注入模型上下文）；其余情况静默退出 0。脚本自带 24 小时节流（**仅检查成功后写入节流标记**，失败、离线、超时一律不写，下次会话自动重试），且 fail-open（任何失败放行，不阻塞会话）。
   - 同时把 zhuoh-skills 与 zhuoh-agent-config 安装时的 HEAD SHA、配置版本号（`AGENTS.md` 标记对内 `global-iron-rules version`）与实时时间戳记入 `~/.zhuoh/manifest.json`（格式见 [`SKILLS.md`](SKILLS.md)），**写后读回校验**：`sha` 非空且为十六进制、`version` 形如 `X.Y.Z`、`synced_at` 形如 `YYYYMMDD_HHMMSS`；不合格按安装失败汇报，并给出实际写入内容。
   - 校验：手动运行脚本一次——应静默退出 0 或打印一行合法 JSON，无其他输出。
   - 环境变量（可选，测试 / 受限网络用）：`ZHUOH_HOME` 覆盖用户主目录；`ZHUOH_REMOTE_BASE` 覆盖 AGENTS.md 来源（http(s) 基址或本地目录，默认 GitHub raw 基址）；`ZHUOH_MIRROR_PREFIX` 回退镜像前缀（**默认禁用**，隐私与信任由用户自行权衡；设置 http(s) 前缀如 `https://gh-proxy.com/` 后启用，覆盖 AGENTS.md 比对与 zhuoh-skills git 两路，仅直连失败后回退，设为 `none` 或空保持禁用。镜像内容只参与比对、不注入会话——镜像方理论上可压制或谎报更新提示，但不影响安装内容与来源）；`ZHUOH_SKILLS_GIT` 覆盖 zhuoh-skills 仓库地址。

## 更新协议

检测到更新（hook 注入提示，或用户说「更新」）并经用户确认后执行：

1. **备份**：按铁律 2 备份将被替换的内容（宿主全局指令文件、各 skill 目录、`~/.zhuoh/bin/` 下将被替换的脚本、`~/.zhuoh/manifest.json`）。
2. **重装**：按上文第 1–3 步与第 5 步重新安装（全局指令按标记对内替换、标记外不动；skills 逐个替换；`scripts/` 脚本刷新至 `~/.zhuoh/bin/`，hook 模块按标记整块替换迁移；内容一致则跳过）。
3. **记录**：把 zhuoh-skills 与 zhuoh-agent-config 当前 HEAD SHA、配置版本号与实时时间戳写入 `~/.zhuoh/manifest.json`，并按上文读回校验。
4. **校验与汇报**：按上文第 4 步执行；汇报注明本次安装的配置版本号，变更内容见 [`CHANGELOG.md`](CHANGELOG.md)。
