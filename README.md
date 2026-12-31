# zhuoh-agent-config

AGENT 配置源：一处维护全局指令、skills 与配套工具的项目地址，供各 AGENT 宿主读取安装。

## 文件结构

| 文件 | 作用 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | 全局指令本体（`global-iron-rules` 标记对），安装后即宿主全局指令 |
| [`INSTALL.md`](INSTALL.md) | 配置安装协议：agent 读到本仓库后按此执行 |
| [`SKILLS.md`](SKILLS.md) | skills 项目地址目录（含安装 / 校验 / 更新） |
| [`TOOLS.md`](TOOLS.md) | 配套工具项目地址目录（含安装 / 校验 / 更新） |
| [`CHANGELOG.md`](CHANGELOG.md) | 版本变更记录（与 `AGENTS.md` 内版本注释、git tag 对应） |
| `scripts/` | 更新检查脚本（`update-check.ps1` / `update-check.sh`），宿主 hook 或自检调用 |
| [`tests/`](tests/) | 全局指令一致性与更新检查脚本行为测试（pytest） |

## 使用方法

让 AGENT 读取本仓库（或直接指向 [`INSTALL.md`](INSTALL.md)），协议会自动：

1. 将 `AGENTS.md` 的 `global-iron-rules` 标记对写入宿主全局指令文件（只替换/追加标记对，保留标记外的宿主自定义内容；Kimi Code / Claude Code / Codex 等）；
2. 按 `SKILLS.md` 安装 skills；
3. 按 `TOOLS.md` 安装配套工具；
4. 校验并汇报安装结果；
5. 安装更新检查（更新检查脚本 + 宿主 hook），此后发现 `AGENTS.md` / zhuoh-skills 有新版会提示更新；配套工具不纳入自动检查，按 [`TOOLS.md`](TOOLS.md) 手动更新。

## 维护

- **改全局指令**：编辑 `AGENTS.md`（它是唯一来源），下次安装即生效。
- **加 skill / 工具**：在 `SKILLS.md` / `TOOLS.md` 按既有条目格式追加项目地址。
- **发版**：修改指令 / 脚本 / 协议后，同步升 `AGENTS.md` 标记对内 `global-iron-rules version` 版本号、在 `CHANGELOG.md` 追加条目，并打 git tag `vX.Y.Z`；更新提示按版本号标注新旧。

## 配套项目

- skills 来源：[zhuoh-skills](https://github.com/zhuoH27/zhuoh-skills)
- 配套工具：[trycua/cua](https://github.com/trycua/cua)（cua driver）

## 许可

MIT，见 [`LICENSE`](LICENSE)。
