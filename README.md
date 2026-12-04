# 项目 Workspace 初始化

把本仓库地址交给有权限的 Agent，附一句话即可开始。

> 用这个仓库初始化「我的新项目」。询问缺少的项目名、GitHub 归属、部署空间和三岗名称。按 AGENTS.md 执行，交付项目工作区、Agent 入口、线上地址和逐项验收结果。

## 项目输出

每个项目在所选目录内独立生成 workspace、planner、executor 和 recorder。Workspace 包含 Guide、Schema、产品与 UI Spec、业务事实池、变更池、历史、原型源码及预览。GitHub 云端部署采用私有项目仓库。看板和原型在 Railway 上分别绑定同一新项目的两个服务，各自提供固定 URL 和发布版本。

## 初始化

环境需要 macOS/Linux、Python 3.11+ 和 Git。云端另需已授权的 GitHub CLI、Railway CLI 5.x、可创建资源的 Railway workspace UUID，以及可将本次新建私库连接到 Railway 的 GitHub 授权。编排与执行 CLI 按岗位配置。

1. 复制 project.example.json 到仓库外，填写参数。access 表示线上地址的访问范围，项目 GitHub 仓库始终私有。预检命令只显示即将使用的目标。
2. 先生成本地工作区，或直接加 --cloud 同时建立远端。云端使用 private 访问范围时，在环境中配置至少 24 字符的 WORKSPACE_HTTP_TOKEN。私有站点用户名为 workspace，两站点均须认证。
3. 对照 docs/acceptance.md 完成 UI 工具及 Hermes 验收。记录员可接入已有的、获准供新项目使用的独立 Hermes API；Hermes 服务部署及模型授权由其运营方提供。

```sh
python3 bootstrap/project.py plan /path/project.json --output /path/projects
python3 bootstrap/project.py init /path/project.json --output /path/projects
python3 bootstrap/project.py init /path/project.json --output /path/projects --cloud
```

以同一项目配置重跑，可使用本地 receipt.json 续接。保留回执用于绑定云资源。已占用的名称和陌生目录会阻止写入。发布未就绪时回执保留已创建的项目、服务和 URL。云模式的线上验证会查询两个服务的 /revision.json。失败时核对 Railway 构建、GitHub 源权限和对应 SHA，再运行相同命令。

## Agent 交接

Hermes 使用经过授权的完整 HTTPS /v1/chat/completions 地址，环境变量 HERMES_API_KEY 保存其 API 凭据。用 record 生成工作区以外的本地送审草稿。编排核对来源和范围后，用 dispatch 核对指定草稿归属和执行目标，增加 --run 后启动所配置的执行 CLI。

```sh
python3 bootstrap/project.py record /path/project.json --output /path/projects --input /path/material.md
python3 bootstrap/project.py dispatch /path/project.json --output /path/projects --draft /path/projects/project-slug/recorder/drafts/id.json
```

Claude Code 执行层提供独立 UI 工具装配。需要 Node.js 22.18+、npm、Claude Code，以及官方 Open Artifact Release 的 open-artifact-plugins.zip 和经过核对的 SHA-256。

```sh
python3 bootstrap/project.py tools /path/project.json --output /path/projects --artifact-zip /path/open-artifact-plugins.zip --artifact-sha256 RELEASE_SHA256
```

工具安装记录实际的 Awesome DESIGN.md 提交、UI SDK 版本及 Open Artifact 文件哈希。打开执行会话时使用项目 .ui-tools/claude-profile 作为 CLAUDE_CONFIG_DIR，按需完成该配置的认证。项目的 UI Design LLM Wiki 位于 docs/ui-wiki.md。

## 下一阶段

产品侧验收、移除测试资源后，提醒项目负责人单独规划飞书需求、Bug 和 OKR 管理。
