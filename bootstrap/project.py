"""Create and verify an isolated Workspace. Python 3.11+."""
import argparse
import fcntl
import json
import os
import re
import secrets
import shutil
import subprocess
from pathlib import Path

import providers

SOURCE = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
RUNTIMES = {"codex", "claude"}
ROLES = ("planner", "executor", "recorder")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data, private=False):
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(6)}")
    with temporary.open("x", encoding="utf-8") as handle:
        if private:
            os.fchmod(handle.fileno(), 0o600)
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temporary.replace(path)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value and "\r" not in value


def config(path):
    value = read(path)
    shape = set(read(SOURCE / "project.example.json"))
    if not isinstance(value, dict) or set(value) != shape:
        raise ValueError("配置字段必须与 project.example.json 一致")
    if not all(isinstance(value[k], str) for k in shape - {"roles", "hermes"}):
        raise ValueError("项目名称、标识及平台配置应为字符串")
    if not nonempty(value["name"]) or not NAME.fullmatch(value["slug"]) or not OWNER.fullmatch(value["github_owner"]):
        raise ValueError("项目名称、slug 或 GitHub 归属无效")
    if value["slug"] == "project-workspace-bootstrap":
        raise ValueError("初始化仓库名称不可用作项目名")
    if value["access"] not in {"private", "public"}:
        raise ValueError("access 必须为 private 或 public")
    if not {value["planner_runtime"], value["executor_runtime"]} <= RUNTIMES:
        raise ValueError("Agent runtime 必须为 codex 或 claude")
    roles = value["roles"]
    if not isinstance(roles, dict) or set(roles) != set(ROLES) or not all(map(nonempty, roles.values())):
        raise ValueError("需要提供三个角色名称")
    hermes = value["hermes"]
    if not isinstance(hermes, dict) or set(hermes) != {"endpoint", "model"} or not all(isinstance(s, str) for s in hermes.values()):
        raise ValueError("Hermes 需提供 endpoint 和 model 字段")
    if bool(hermes["endpoint"]) != bool(hermes["model"]):
        raise ValueError("Hermes endpoint 与 model 需同时提供")
    if hermes["endpoint"]:
        providers.validate_hermes_url(hermes["endpoint"])
    return value


def checked_child(parent, name):
    child = parent / name
    if child.is_symlink() or (child.exists() and not child.is_dir()):
        raise ValueError(f"拒绝使用非普通目录：{child}")
    return child


def git(path, *args):
    return providers.run(["git", *args], path, "Git")


def build_checkout(root, value, state):
    workspace = checked_child(root, "workspace")
    if not workspace.exists():
        staging = checked_child(root, "workspace-staging")
        if staging.exists():
            raise ValueError("发现中断的 workspace-staging，请核对后移走再续跑")
        shutil.copytree(SOURCE / "templates" / "workspace", staging, ignore=shutil.ignore_patterns("__pycache__"))
        write(staging / "data" / "workspace.json", {
            "project_id": state["project_id"], "name": value["name"], "slug": value["slug"],
            "facts": [], "phases": [{"id": "phase-1", "name": "第一阶段", "products": [
                {"id": "starter", "name": value["name"], "versions": [
                    {"version": "0.1.0", "product_spec": [], "ui_spec": [], "changes": [],
                     "change_pool": [], "prototype": "starter/live", "snapshots": []}
                ]}
            ]}]
        })
        write(staging / "data" / "staff.json", {
            role: {"name": value["roles"][role], "id": f"{state['project_id']}:{role}"}
            for role in ROLES
        })
        git(staging, "init", "--initial-branch=main")
        git(staging, "add", ".")
        git(staging, "-c", "user.name=Workspace Bootstrap", "-c",
            "user.email=workspace-bootstrap@users.noreply.github.com",
            "commit", "-m", "Initialize project Workspace")
        staging.rename(workspace)
    data_file = workspace / "data" / "workspace.json"
    if data_file.is_symlink() or not data_file.is_file() or read(data_file)["project_id"] != state["project_id"]:
        raise ValueError("Workspace 归属不一致")
    return workspace


def build_roles(root, workspace, value, state):
    for role in ROLES[:2]:
        checkout = checked_child(root, role)
        runtime = value[f"{role}_runtime"]
        branch = f"agent/{role}"
        if not checkout.exists():
            staging = checked_child(root, f"{role}-staging")
            if staging.exists():
                raise ValueError(f"请核对并移走中断目录：{staging}")
            git(root, "clone", "--quiet", "--no-local", "--branch", "main", "--", str(workspace), str(staging))
            git(staging, "switch", "-c", branch)
            role_file = staging / "AGENT_ROLE.md"
            role_file.write_text(
                f"# {value['roles'][role]}\n\n"
                + ("按 docs/guide.md 审核送审草稿。使用初始化仓库的 dispatch 命令派单。\n"
                   if role == "planner" else
                   "按 docs/guide.md 与 docs/ui-wiki.md 执行。提交工作分支、Git SHA 和交互证据。\n"),
                encoding="utf-8",
            )
            if runtime == "claude":
                (staging / "CLAUDE.md").write_text("@AGENTS.md\n@AGENT_ROLE.md\n", encoding="utf-8")
            staging.rename(checkout)
        if read(checkout / "data" / "workspace.json")["project_id"] != state["project_id"]:
            raise ValueError(f"独立工作区归属不一致：{role}")
    recorder = checked_child(root, "recorder")
    recorder.mkdir(exist_ok=True)
    checked_child(recorder, "drafts").mkdir(exist_ok=True)


def apply(value, root, cloud):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".lock"
    if lock.is_symlink():
        raise ValueError("项目锁不能是符号链接")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        receipt = root / "receipt.json"
        if receipt.is_symlink():
            raise ValueError("项目回执不能是符号链接")
        if not receipt.exists():
            if any(p.name != ".lock" for p in root.iterdir()):
                raise ValueError("目标目录已有内容且无项目回执")
            write(receipt, {"project_id": secrets.token_hex(16), "config": value, "verified": {}}, private=True)
        state = read(receipt)
        if state["config"] != value:
            raise ValueError("配置与项目回执不同。请恢复原配置或选用另一输出目录")
        workspace = build_checkout(root, value, state)
        build_roles(root, workspace, value, state)
        providers.run(["python3", "serve.py", "--validate"], workspace, "Workspace 校验")
        state["verified"]["scaffold"] = True
        write(receipt, state, private=True)
        if cloud:
            providers.publish(root, workspace, state, lambda: write(receipt, state, private=True))
        print(json.dumps({"directory": str(root), "project_id": state["project_id"],
                          "verified": state["verified"], "sites": state.get("sites", {})},
                         ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "init", "record", "dispatch", "tools"))
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--draft", type=Path)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--artifact-zip", type=Path)
    parser.add_argument("--artifact-sha256")
    args = parser.parse_args()
    try:
        value = config(args.config)
        root = checked_child(args.output.resolve(), value["slug"])
        if root == SOURCE or SOURCE in root.parents or root in SOURCE.parents:
            raise ValueError("项目输出和初始化仓库应位于不同目录")
        if args.action == "plan":
            print(json.dumps({"directory": str(root), "github": f"{value['github_owner']}/{value['slug']}",
                              "railway_workspace": value["railway_workspace"], "services": ["board", "prototype"],
                              "roles": value["roles"], "access": value["access"]}, ensure_ascii=False, indent=2))
        elif args.action == "init":
            apply(value, root, args.cloud)
        else:
            receipt = root / "receipt.json"
            if receipt.is_symlink() or not receipt.is_file():
                raise ValueError("请先初始化项目")
            state = read(receipt)
            if state["config"] != value or not state["verified"].get("scaffold"):
                raise ValueError("项目配置或装配状态不匹配")
            if args.action == "record":
                if not args.input:
                    raise ValueError("record 需要 --input")
                print(providers.record(root, state, args.input))
            elif args.action == "dispatch":
                if not args.draft:
                    raise ValueError("dispatch 需要 --draft")
                providers.dispatch(root, state, args.draft, args.run)
            else:
                providers.install_tools(root, state, args.artifact_zip, args.artifact_sha256)
        return 0
    except (KeyError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
