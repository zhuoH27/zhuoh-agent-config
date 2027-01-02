# CHANGELOG — zhuoh-agent-config 版本变更记录

> 版本号与 `AGENTS.md` 标记对内的 `<!-- global-iron-rules version: X.Y.Z -->` 一致；发布时同步打 git tag `vX.Y.Z`。每次修改全局指令、脚本行为或协议后在此追加条目并升版本号。

## 1.2.0 - 2027-01-02

- **铁律 4 新增「成品观与专家复审」**：成品水准以“让靠这行吃饭的专家服气”为线，自觉做完只算第一版初稿。常规及以上交付前开**无先前上下文**的新智能体以挑剔专家立场复审（简报不附自评）；完成门=复审判定的硬伤修完，产出方不得自行降级绕过；复审**一轮为限**，意见本身不再触发复审；可与红队自审合并为同一次独立复审但须分别给出假设反例与质量硬伤两部分；仅平台不支持或用户限制代理委派时降级换视角自审并注明。
- 铁律 5 轻量档：豁免开智能体专家复审，降级为一次换视角自查。

## 1.1.0 - 2026-12-31

- **ps1 竞态加固（CI 间歇失败修复）**：`git ls-remote` 改 Process API + ReadToEndAsync 直读管道（原 `Start-Process` 文件重定向在 Unix 上靠异步拷贝落盘，高负载跑床读到空结果 → 误判失败 → 节流标记不写）；节流标记读写改 `IO.File` 单次调用，`exit` 移出 try/catch。
- **镜像改为显式启用**：`ZHUOH_MIRROR_PREFIX` 默认禁用（原先默认 `https://gh-proxy.com/`），设置 http(s) 前缀才启用，直连失败后回退。
- **镜像回退覆盖 zhuoh-skills git**：`git ls-remote` 直连失败且启用镜像时，回退镜像前缀地址（原先只覆盖 AGENTS.md 一路，受限网络下 skills 检查持续失败会导致节流失效）。
- **git 操作超时补齐 macOS**：`update-check.sh` 无 GNU `timeout` 的平台改用内置看门狗限时 10 秒（原先无超时，可挂到 TCP 超时）。
- **更新提示可定位**：AGENTS.md 标记对内新增版本注释行；检测到更新时提示 `旧版本 → 新版本`，并指向本 CHANGELOG。
- **manifest 记录配置版本**：`~/.zhuoh/manifest.json` 增记 `zhuoh-agent-config` 的 sha / version / synced_at。
- **测试补覆盖**：镜像回退（AGENTS.md 与 git 两路）、24 小时节流过期、版本过渡提示。
- **CI**：actions pin 到 commit SHA；shellcheck 扩展到 macOS。

## 1.0.0 - 2026-12-31

- 首次定版：12 条全局铁律 + 代码与前端工程规范 + 配置更新自检（`AGENTS.md`）。
- 安装 / 更新协议（`INSTALL.md`）、skills 目录（`SKILLS.md`）、tools 目录（`TOOLS.md`）。
- 更新检查脚本 `update-check.sh` / `update-check.ps1`：标记对内容比对、zhuoh-skills SHA 比对、24 小时节流、fail-open、hook JSON 输出协议。
- pytest 行为测试（双脚本三跑床）与三平台 GitHub Actions CI。
