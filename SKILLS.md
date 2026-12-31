# SKILLS.md — skills 项目地址目录

> 本文件登记 skills 项目地址。安装协议见 [INSTALL.md](INSTALL.md)；安装者自行查看外部仓库实际结构并安装，无需内容预审。新增条目沿用第 1 条字段：项目地址 / 说明 / 安装 / 校验 / 更新。

## 1. zhuoh-skills

- **项目地址**：https://github.com/zhuoH27/zhuoh-skills
- **说明**：含 3 个 skill：`zhuoh-idea-evaluation`、`zhuoh-paper-writing`、`zhuoh-ppt-maker`
- **安装**：浅克隆仓库，自行查看实际结构识别其中的 skill，逐个装入宿主用户级 skills 目录（Kimi Code：`~/.kimi-code/skills/`；`.agents` 生态：`~/.agents/skills/`；其他宿主按自身情况自行查其 skill 根目录，不必询问用户）。同名 skill 按铁律 2 备份后替换。安装后把该仓库 HEAD SHA（`git ls-remote <项目地址> HEAD` 可查）与实时时间戳记入 `~/.zhuoh/manifest.json`，格式：`{"zhuoh-skills": {"sha": "<HEAD SHA>", "synced_at": "<YYYYMMDD_HHMMSS>"}, "zhuoh-agent-config": {"sha": "<HEAD SHA>", "version": "<X.Y.Z>", "synced_at": "<YYYYMMDD_HHMMSS>"}}`（`zhuoh-agent-config` 条目记录配置仓库 HEAD SHA 与 `AGENTS.md` 标记对内 `global-iron-rules version` 的版本号）。**写后读回校验**：`sha` 非空且为十六进制、`version` 形如 `X.Y.Z`、`synced_at` 形如 `YYYYMMDD_HHMMSS`，不合格按安装失败汇报并给出实际写入内容；安装汇报列出各 skill 名称与该 SHA 供核对。
- **校验**：各 skill 目录含 `SKILL.md`，且宿主 skill 列表出现对应名称。
- **更新**：重新浅克隆后按「安装」覆盖（先备份），并刷新 `~/.zhuoh/manifest.json` 中的 SHA（读回校验同「安装」）；skill 清单以仓库实际结构为准。日常由 `~/.zhuoh/bin/update-check.ps1` / `update-check.sh` 比对 `git ls-remote` HEAD 与 manifest 记录，发现新版提示用户更新。
