# TOOLS.md — 配套工具项目地址目录

> 本文件登记配套工具项目地址。安装协议见 [INSTALL.md](INSTALL.md)；安装者自行查看外部仓库结构与官方安装文档后安装，无需内容预审。新增条目沿用第 1 条字段：项目地址 / 说明 / 安装 / 校验 / 更新。工具不纳入 `update-check` 自动检查，更新见各条目「更新」。

## 1. cua driver

- **项目地址**：https://github.com/trycua/cua（monorepo，driver 位于 `libs/cua-driver`）
- **说明**：Cua Driver——跨平台计算机操控驱动（截图、键鼠、窗口控制），Rust 内核 + Python SDK；PyPI 包 `cua-driver`，可作为 MCP 服务 `cua-driver mcp` 供 agent 调用
- **安装**：查看 `libs/cua-driver` 的官方安装文档后安装；Python SDK 常规途径：`pip install cua-driver`（或 `uv add cua-driver`）
- **校验**：`python -c "from cua_driver import CuaDriver"` 无报错；`cua-driver mcp` 入口可用
- **更新**：`pip install -U cua-driver`
