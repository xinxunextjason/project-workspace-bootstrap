# 初始化项目 Workspace

这里是安装和配置手册。团队日常工作方式见[产品工作流](../../README.md)。

## 1. 准备项目配置

在 macOS 或 Linux 上准备 Python 3.11+ 和 Git。从仓库根目录执行下面的命令，将配置文件和项目输出放在初始化仓库外。

```sh
cp project.example.json ../my-project.json
```

按[配置示例](../../project.example.json)填写字段。

| 字段 | 填写方式 |
| --- | --- |
| `name`、`slug`、`github_owner` | 项目显示名、项目标识和 GitHub 账号或组织。项目标识只用小写字母、数字和连字符 |
| `roles` | 填写 `planner`、`executor`、`recorder` 三个角色的显示名 |
| `planner_runtime`、`executor_runtime` | 每岗选择 `codex` 或 `claude`，在运行该角色的机器上安装并登录相应 CLI |
| `railway_workspace`、`access` | 云端部署使用 Railway 工作空间 UUID。仅本地初始化时 UUID 可留空。站点访问范围为 `private` 或 `public`，生成的 GitHub 项目仓库为私有 |
| `hermes.endpoint`、`hermes.model` | 接入记录员时同时填写获授权的完整 HTTPS `/v1/chat/completions` 地址和模型。暂未接入时两项均留空 |

## 2. 生成工作区

```sh
python3 bootstrap/project.py plan ../my-project.json --output ../projects
python3 bootstrap/project.py init ../my-project.json --output ../projects
```

`plan` 只显示目标目录、GitHub 归属和部署计划。`init` 在 `<输出目录>/<项目标识>/` 生成以下内容。

| 路径 | 用途 |
| --- | --- |
| `workspace/` | Git 项目、产品资料、Guide、Schema、原型源码和本地预览 |
| `planner/`、`executor/` | 编排与执行的独立 Git 工作目录和岗位说明 |
| `recorder/drafts/` | 记录 Agent 的本地送审草稿 |
| `receipt.json` | 稳定项目 ID、已核验步骤和远端资源记录，供续跑使用 |

在生成的 `workspace/` 内运行 `python3 serve.py --validate` 验证结构，运行 `python3 serve.py` 本地预览。

## 3. 开通 GitHub 和 Railway

云端初始化需要已授权的 GitHub CLI、Railway CLI 5.x、可创建资源的 Railway 工作空间，以及 Railway 读取本次新项目私库的授权。站点访问设为 `private` 时，在环境中设置至少 24 字符的 `WORKSPACE_HTTP_TOKEN`，两站均使用用户名 `workspace` 和此凭据访问。

```sh
python3 bootstrap/project.py init ../my-project.json --output ../projects --cloud
```

初始化会创建私有 GitHub 项目仓库，将看板和原型绑定到新 Railway 项目的两个服务。保留 `receipt.json`。遇到授权或部署中断，可用相同配置重跑。确认两个站点的页面能打开，再用各自的 `/revision.json` 对照 GitHub `main` 提交。

## 4. 接通 Agent 交接和 UI 工具

**记录与派单。** Hermes 需要已有且获准供项目使用的服务，部署及模型授权由服务运营方提供。将其 API 凭据放在环境变量 `HERMES_API_KEY`，用 `record` 整理材料。编排审核草稿后，用 `dispatch` 核对执行目标，附加 `--run` 才会启动所配置的执行 CLI。下面的草稿路径替换为 `record` 输出的实际路径。

```sh
python3 bootstrap/project.py record ../my-project.json --output ../projects --input /path/to/material.md
python3 bootstrap/project.py dispatch ../my-project.json --output ../projects --draft /path/to/draft.json
```

**UI 工具装配。** Claude Code 执行层需要 Node.js 22.18+、npm、Claude Code，以及官方 Open Artifact Release 的 `open-artifact-plugins.zip` 和经过核对的 SHA-256。

```sh
python3 bootstrap/project.py tools ../my-project.json --output ../projects \
  --artifact-zip /path/to/open-artifact-plugins.zip --artifact-sha256 RELEASE_SHA256
```

装配回执记录 Awesome DESIGN.md 的提交、UI SDK 版本和 Open Artifact 文件哈希。启动执行会话时，将 `CLAUDE_CONFIG_DIR` 指向项目执行目录下的 `.ui-tools/claude-profile`，按需完成该配置的认证。UI Design LLM Wiki 位于生成的工作区内的 `docs/ui-wiki.md`。

最后按[验收清单](../acceptance.md)核对实际运行情况。交付时记录项目仓库、工作目录、线上地址和各项验收结果。
