"""Install isolated UI tools for the project's Claude Code executor."""
import hashlib
import json
import os
import re
import shutil
import tarfile
import zipfile
from pathlib import PurePosixPath


def safe_member(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name:
        raise ValueError("安装包包含不安全的文件路径")
    return path


def install(root, archive, expected_hash, run):
    executor = root / "executor"
    tools = executor / ".ui-tools"
    if executor.resolve() != executor or tools.resolve() != tools:
        raise ValueError("执行目录包含符号链接")
    receipt = tools / "receipt.json"
    if receipt.is_file():
        if json.loads(receipt.read_text())["open_artifact_sha256"] != expected_hash:
            raise ValueError("项目已锁定另一个 Open Artifact 版本")
        print(receipt)
        return
    if tools.exists():
        raise ValueError("发现中断的工具装配。请核对后移走本项目的 .ui-tools 再重试")
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected_hash:
            raise ValueError("Open Artifact 压缩包哈希与预期不一致")
    tools.mkdir()
    design = tools / "design"
    run(["git", "clone", "--depth", "1", "--no-tags",
         "https://github.com/VoltAgent/awesome-design-md.git", str(design)],
        tools, "安装 Awesome DESIGN.md")
    design_ref = run(["git", "rev-parse", "HEAD"], design, "锁定 Awesome DESIGN.md 版本")
    if not (design / "design-md" / "linear.app" / "DESIGN.md").is_file():
        raise ValueError("Awesome DESIGN.md 参考索引缺失")
    npm_version = json.loads(run(["npm", "view", "@ui-sdk/core", "version", "--json"], tools, "读取 UI SDK 版本"))
    if not isinstance(npm_version, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", npm_version):
        raise ValueError("UI SDK 版本无效")
    package = json.loads(run(["npm", "pack", f"@ui-sdk/core@{npm_version}", "--ignore-scripts", "--json"],
                             tools, "下载 UI SDK"))[0]["filename"]
    if safe_member(package).name != package:
        raise ValueError("UI SDK 压缩包名称无效")
    sdk_skill = executor / ".claude" / "skills" / "ui-sdk"
    if sdk_skill.resolve() != sdk_skill or sdk_skill.exists():
        raise ValueError("UI SDK 技能目录不可安全接管")
    with tarfile.open(tools / package) as tar:
        for member in tar.getmembers():
            parts = safe_member(member.name).parts
            if member.isfile() and parts[:3] == ("package", "skills", "ui-sdk"):
                path = sdk_skill.joinpath(*parts[3:])
                path.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, path.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
    if not (sdk_skill / "SKILL.md").is_file():
        raise ValueError("UI SDK 官方 Skill 缺失")
    with zipfile.ZipFile(archive) as zipped:
        for item in zipped.infolist():
            safe_member(item.filename)
            if (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Open Artifact 安装包包含符号链接")
        unpacked = tools / "artifact"
        zipped.extractall(unpacked)
        for item in zipped.infolist():
            mode = (item.external_attr >> 16) & 0o777
            if mode and not item.is_dir():
                (unpacked / item.filename).chmod(mode)
    catalogues = list(unpacked.glob(".claude-plugin/marketplace.json")) + list(
        unpacked.glob("*/.claude-plugin/marketplace.json"))
    if len(catalogues) != 1:
        raise ValueError("未找到唯一的 Open Artifact Claude 插件目录")
    marketplace = catalogues[0].parent.parent
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(tools / "claude-profile")}
    run(["claude", "plugin", "marketplace", "add", str(marketplace)], executor,
        "登记 Open Artifact", env=env)
    run(["claude", "plugin", "install", "open-artifact@open-artifact", "--scope", "local"],
        executor, "安装 Open Artifact", env=env)
    receipt.write_text(json.dumps({"awesome_design_md": design_ref, "ui_sdk": npm_version,
                                   "open_artifact_sha256": expected_hash, "installed": True},
                                  indent=2) + "\n")
    print(receipt)
