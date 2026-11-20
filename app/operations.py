# -*- coding: utf-8 -*-
"""
@author: duanwei
管理台写操作：同步分发、启停、打包导出、配置写回
"""
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from . import scanner, settings

SAFE_NAME_PATTERN = re.compile(r"^[^/\\\x00]+$")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".DS_Store"}


class OperationError(Exception):
    """可预期的业务异常"""


def _timestamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _safe_skill_name(skill_name):
    if not skill_name or not SAFE_NAME_PATTERN.match(skill_name) or skill_name in (".", ".."):
        raise OperationError("非法的技能名称")
    if skill_name.startswith("."):
        raise OperationError("隐藏目录不允许操作")
    return skill_name


def get_skill_dir(skill_name):
    _safe_skill_name(skill_name)
    target = settings.MASTER_SKILLS / skill_name
    if not target.exists():
        raise OperationError(f"技能不存在: {skill_name}")
    return target


def get_writable_skill_dir(skill_name):
    target = get_skill_dir(skill_name)
    if target.is_symlink():
        raise OperationError("该技能是外部软链，请在源仓库中修改")
    resolved = target.resolve()
    master = settings.MASTER_SKILLS.resolve()
    if master not in resolved.parents:
        raise OperationError("路径越界，拒绝操作")
    return resolved


def backup_path(path):
    """写操作前把原文件/目录备份到 ~/.ai-control-center/backups"""
    source = Path(path)
    if not source.exists():
        return ""
    settings.ensure_app_dirs()
    relative = str(source).lstrip("/")
    destination = settings.BACKUP_DIR / _timestamp() / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, destination, symlinks=True, dirs_exist_ok=True)
    else:
        shutil.copy2(source, destination)
    return str(destination)


def write_skill_file(skill_name, relative_path, content):
    root = get_writable_skill_dir(skill_name)
    candidate = (root / relative_path).resolve()
    if candidate != root and root not in candidate.parents:
        raise OperationError("路径越界，拒绝写入")
    if relative_path.startswith("/") or ".." in Path(relative_path).parts:
        raise OperationError("非法文件路径")
    if relative_path.endswith("SKILL.md") and "name:" not in content[:500]:
        raise OperationError("SKILL.md 必须保留 name 元信息")
    if candidate.exists() and candidate.is_dir():
        raise OperationError("目标是目录，无法写入")
    backup = backup_path(candidate)
    candidate.parent.mkdir(parents=True, exist_ok=True)
    temp_file = candidate.with_suffix(candidate.suffix + ".tmp")
    temp_file.write_text(content, encoding="utf-8")
    temp_file.replace(candidate)
    scanner.clear_cache()
    return {"path": str(candidate), "backup": backup}


def set_skill_enabled(skill_name, tool_id, enabled, mode="link"):
    """给单个工具启用/禁用某个技能"""
    _safe_skill_name(skill_name)
    tool = settings.find_tool(tool_id)
    if not tool:
        raise OperationError(f"未知工具: {tool_id}")
    if tool.get("sourceOnly"):
        raise OperationError("该工具是技能源，不支持分发")
    master = get_skill_dir(skill_name)
    dirs = [item for item in settings.get_skills_dirs(tool)]
    if not dirs:
        raise OperationError("该工具没有配置技能目录")
    target_dir = dirs[0]
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = target_dir / skill_name

    if enabled:
        if destination.is_symlink():
            if destination.exists():
                return {"changed": False, "state": "link"}
            destination.unlink()
        if destination.exists():
            return {"changed": False, "state": "exists"}
        if mode == "copy":
            shutil.copytree(master, destination, symlinks=False, ignore=shutil.ignore_patterns(*SKIP_DIRS))
            return {"changed": True, "state": "copy"}
        os.symlink(master, destination, target_is_directory=True)
        return {"changed": True, "state": "link"}

    if destination.is_symlink():
        destination.unlink()
        return {"changed": True, "state": "missing"}
    if destination.exists():
        raise OperationError("目标是真实副本，未自动删除。如需移除请手动处理或改为软链模式")
    return {"changed": False, "state": "missing"}


def sync_skills(tool_ids=None, mode="link", dry_run=False, include_stale=True):
    """把主库技能分发到目标工具，只新增/修复，不删除多余技能"""
    skills = scanner.scan_master_skills(force=True)
    tools = settings.get_tool_definitions()
    selected = set(tool_ids or [])
    report = {"mode": mode, "dryRun": bool(dry_run), "tools": [], "added": 0, "fixed": 0, "updated": 0, "skipped": 0, "errors": []}

    for tool in tools:
        if tool.get("sourceOnly"):
            continue
        if selected and tool["id"] not in selected:
            continue
        dirs = settings.get_skills_dirs(tool)[:1]
        if not dirs:
            continue
        tool_report = {"id": tool["id"], "name": tool["name"], "added": 0, "fixed": 0, "updated": 0, "skipped": 0}
        for directory in dirs:
            if not directory.exists():
                if dry_run:
                    continue
                directory.mkdir(parents=True, exist_ok=True)
            for skill in skills:
                destination = directory / skill["name"]
                source = Path(skill["path"])
                try:
                    if destination.is_symlink() and not destination.exists():
                        tool_report["fixed"] += 1
                        if not dry_run:
                            destination.unlink()
                            os.symlink(source, destination, target_is_directory=True)
                        continue
                    if not destination.exists():
                        tool_report["added"] += 1
                        if not dry_run:
                            if mode == "copy":
                                shutil.copytree(source, destination, symlinks=False, ignore=shutil.ignore_patterns(*SKIP_DIRS))
                            else:
                                os.symlink(source, destination, target_is_directory=True)
                        continue
                    if destination.is_symlink():
                        tool_report["skipped"] += 1
                        continue
                    same = _directories_equal(source, destination)
                    if same:
                        tool_report["skipped"] += 1
                    elif include_stale:
                        tool_report["updated"] += 1
                        if not dry_run:
                            backup_path(destination)
                            shutil.rmtree(destination)
                            shutil.copytree(source, destination, symlinks=False, ignore=shutil.ignore_patterns(*SKIP_DIRS))
                    else:
                        tool_report["skipped"] += 1
                except OSError as error:
                    report["errors"].append(f"{tool['name']}/{skill['name']}: {error}")
        report["tools"].append(tool_report)
        for key in ("added", "fixed", "updated", "skipped"):
            report[key] += tool_report[key]

    if not dry_run:
        state = settings.load_state()
        state["lastSync"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        settings.save_state(state)
        scanner.clear_cache()
    return report


def _directories_equal(left, right):
    left_files = _relative_files(left)
    right_files = _relative_files(right)
    if left_files != right_files:
        return False
    for relative in left_files:
        try:
            if (left / relative).read_bytes() != (right / relative).read_bytes():
                return False
        except OSError:
            return False
    return True


def _relative_files(root):
    result = set()
    for current, dirs, files in os.walk(root):
        dirs[:] = [item for item in dirs if item not in SKIP_DIRS]
        for file_name in files:
            if file_name == ".DS_Store":
                continue
            result.add(str(Path(current, file_name).relative_to(root)))
    return result


def absorb_skills():
    """把各工具目录中独有的真实技能吸收到主库"""
    absorbed = []
    skipped = []
    for tool in settings.get_tool_definitions():
        if tool.get("sourceOnly"):
            continue
        for directory in settings.get_skills_dirs(tool):
            if not directory.is_dir():
                continue
            for entry in sorted(directory.iterdir()):
                if entry.name.startswith(".") or entry.is_symlink() or not entry.is_dir():
                    continue
                if not (entry / "SKILL.md").is_file():
                    continue
                master_item = settings.MASTER_SKILLS / entry.name
                if master_item.exists():
                    skipped.append({"name": entry.name, "tool": tool["name"]})
                    continue
                source_files = _relative_files(entry)
                master_files = _relative_files(master_item) if master_item.is_dir() else set()
                if source_files == master_files:
                    continue
                shutil.copytree(entry, master_item, symlinks=False, ignore=shutil.ignore_patterns(*SKIP_DIRS))
                absorbed.append({"name": entry.name, "tool": tool["name"]})
    if absorbed:
        scanner.clear_cache()
    return {"absorbed": absorbed, "skipped": skipped[:50], "absorbedCount": len(absorbed)}


def _walk_files(root):
    """遍历文件，跟随软链目录并防止循环"""
    visited = set()
    for current, dirs, files in os.walk(root, followlinks=True):
        real = os.path.realpath(current)
        if real in visited:
            dirs[:] = []
            continue
        visited.add(real)
        dirs[:] = [item for item in dirs if item not in SKIP_DIRS]
        for file_name in files:
            if file_name == ".DS_Store":
                continue
            file_path = Path(current) / file_name
            if file_path.is_symlink() and not file_path.exists():
                continue
            yield file_path


def create_package(skill_names=None, include_meta=True):
    """把选中的技能打成 zip 包，返回下载信息"""
    settings.ensure_app_dirs()
    all_skills = scanner.scan_master_skills()
    selected = [skill for skill in all_skills if not skill_names or skill["name"] in set(skill_names)]
    if not selected:
        raise OperationError("没有可打包的技能")

    token = uuid.uuid4().hex[:12]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_name = f"skills-export-{stamp}.zip"
    zip_path = settings.EXPORT_DIR / zip_name
    manifest = []

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for skill in selected:
            root = Path(skill["path"])
            entry = {
                "name": skill["name"],
                "description": skill["description"],
                "version": skill["version"],
                "source": skill["source"],
                "fileCount": skill["fileCount"],
                "files": [],
            }
            for file_path in _walk_files(root):
                try:
                    relative = file_path.relative_to(root)
                except ValueError:
                    relative = Path(file_path.name)
                arcname = Path("skills") / skill["name"] / relative
                try:
                    archive.write(file_path, arcname.as_posix())
                    entry["files"].append(relative.as_posix())
                except OSError:
                    continue
            manifest.append(entry)

        if include_meta:
            archive.writestr("manifest.json", json.dumps({
                "exportedAt": datetime.now().isoformat(timespec="seconds"),
                "skillCount": len(manifest),
                "skills": manifest,
            }, ensure_ascii=False, indent=2))
            archive.writestr("README.md", _package_readme(manifest))
            archive.writestr("INSTALL.md", _package_install_guide())

    size = zip_path.stat().st_size
    cleanup_exports(keep=10)
    return {
        "token": token,
        "fileName": zip_name,
        "size": size,
        "skillCount": len(manifest),
        "downloadUrl": f"/api/download/{zip_name}",
    }


def _package_readme(manifest):
    lines = ["# Skills 导出包", "", f"导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", f"技能数量：{len(manifest)}", "", "| 技能 | 版本 | 说明 |", "| --- | --- | --- |"]
    for item in manifest:
        description = (item["description"] or "").replace("|", "/")[:120]
        lines.append(f"| `{item['name']}` | {item['version'] or '-'} | {description} |")
    lines.extend(["", "安装方式见 `INSTALL.md`。"])
    return "\n".join(lines)


def _package_install_guide():
    return """# 安装说明

## 方式一：放回共享主库（推荐）

```bash
mkdir -p ~/.agents/skills
unzip skills-export-*.zip -d /tmp/skills-export
cp -R /tmp/skills-export/skills/* ~/.agents/skills/
```

各 AI 工具的技能目录如果已经指向 `~/.agents/skills`，无需再操作。

## 方式二：直接放到某个工具

```bash
cp -R /tmp/skills-export/skills/* ~/.codex/skills/
```

把 `~/.codex/skills` 换成目标工具目录即可，例如：

- Codex：`~/.codex/skills`
- Claude Code：`~/.claude/skills`
- Cursor：`~/.cursor/skills`
- Gemini CLI：`~/.gemini/config/skills`

安装完成后重启对应 AI 工具。
"""


def sync_mcp_servers(source_tool_id, target_tool_ids=None):
    """把源工具的 MCP 服务补充到其他 JSON 工具，同名服务跳过不覆盖"""
    import copy
    source = scanner.read_raw_mcp_servers(source_tool_id)
    if not source:
        raise OperationError("源工具没有可读取的 MCP 配置")
    source_tool = settings.find_tool(source_tool_id)
    report = {"source": source_tool["name"], "added": 0, "skipped": 0, "targets": [], "errors": []}
    selected = set(target_tool_ids or [])

    for tool in settings.get_tool_definitions():
        if tool["id"] == source_tool_id or tool.get("sourceOnly"):
            continue
        if selected and tool["id"] not in selected:
            continue
        if tool.get("mcpFormat") == "toml":
            report["errors"].append(f"{tool['name']}：TOML 配置暂不支持自动写入")
            continue
        files = settings.get_mcp_files(tool)
        if not files:
            continue
        target_file = next((item for item in files if item.is_file()), files[0])
        try:
            data = {}
            if target_file.is_file():
                raw = target_file.read_text(encoding="utf-8")
                data = json.loads(raw) if raw.strip() else {}
                if not isinstance(data, dict):
                    raise OperationError("配置文件根节点不是对象")
            container_key = "mcpServers"
            for key in ("mcpServers", "servers", "mcp"):
                if isinstance(data.get(key), dict):
                    container_key = key
                    break
            servers = data.setdefault(container_key, {})
            if not isinstance(servers, dict):
                raise OperationError("mcpServers 不是对象")
            added = 0
            skipped = 0
            for name, config in source["servers"].items():
                if name in servers:
                    skipped += 1
                    continue
                servers[name] = copy.deepcopy(config)
                added += 1
            if added:
                backup_path(target_file)
                target_file.parent.mkdir(parents=True, exist_ok=True)
                temp_file = target_file.with_suffix(target_file.suffix + ".tmp")
                temp_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                temp_file.replace(target_file)
            report["targets"].append({"id": tool["id"], "name": tool["name"], "added": added, "skipped": skipped, "path": str(target_file)})
            report["added"] += added
            report["skipped"] += skipped
        except (OSError, ValueError, OperationError) as error:
            report["errors"].append(f"{tool['name']}：{error}")
    scanner.clear_cache()
    return report


def cleanup_orphans(tool_ids=None, dry_run=False):
    """清理工具目录里主库已不存在的孤立技能：软链直接移除，目录移动到备份"""
    master_names = {skill["name"] for skill in scanner.scan_master_skills()}
    selected = set(tool_ids or [])
    stamp = _timestamp()
    backup_root = settings.BACKUP_DIR / f"orphans-{stamp}"
    report = {"dryRun": bool(dry_run), "removedLinks": 0, "movedCopies": 0, "items": [], "backupDir": str(backup_root), "errors": []}

    for tool in settings.get_tool_definitions():
        if tool.get("sourceOnly"):
            continue
        if selected and tool["id"] not in selected:
            continue
        for directory in settings.get_skills_dirs(tool)[:1]:
            if not directory.is_dir():
                continue
            for entry in sorted(directory.iterdir()):
                if entry.name.startswith(".") or entry.name in master_names:
                    continue
                # 指向主库的有效软链属于主库管理，不视为孤立技能
                if entry.is_symlink() and entry.exists():
                    continue
                item = {"tool": tool["name"], "name": entry.name, "type": "link" if entry.is_symlink() else "copy"}
                try:
                    if entry.is_symlink():
                        report["removedLinks"] += 1
                        if not dry_run:
                            entry.unlink()
                    else:
                        report["movedCopies"] += 1
                        if not dry_run:
                            destination = backup_root / tool["id"] / entry.name
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(entry), str(destination))
                    report["items"].append(item)
                except OSError as error:
                    report["errors"].append(f"{tool['name']}/{entry.name}: {error}")
    if not dry_run:
        scanner.clear_cache()
    return report


def cleanup_exports(keep=10):
    """导出目录只保留最近的若干个包"""
    files = sorted(settings.EXPORT_DIR.glob("*.zip"), key=lambda item: item.stat().st_mtime, reverse=True)
    removed = []
    for item in files[keep:]:
        try:
            item.unlink()
            removed.append(item.name)
        except OSError:
            pass
    return removed


def list_exports():
    settings.ensure_app_dirs()
    items = []
    for path in sorted(settings.EXPORT_DIR.glob("*.zip"), key=lambda item: item.stat().st_mtime, reverse=True):
        stat = path.stat()
        items.append({
            "fileName": path.name,
            "size": stat.st_size,
            "createdAt": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "downloadUrl": f"/api/download/{path.name}",
        })
    return items


def get_export_path(file_name):
    if "/" in file_name or "\\" in file_name or not file_name.endswith(".zip"):
        return None
    path = (settings.EXPORT_DIR / file_name).resolve()
    if settings.EXPORT_DIR.resolve() not in path.parents:
        return None
    return path if path.is_file() else None


def save_mcp_file(tool_id, path_text, content):
    tool = settings.find_tool(tool_id)
    if not tool:
        raise OperationError(f"未知工具: {tool_id}")
    allowed = {str(item.resolve()) for item in settings.get_mcp_files(tool)}
    candidate = Path(os.path.expanduser(path_text)).resolve()
    if str(candidate) not in allowed:
        raise OperationError("只允许保存该工具注册的 MCP 配置文件")
    file_format = tool.get("mcpFormat", "json")
    if file_format == "json" or candidate.suffix == ".json":
        try:
            json.loads(content)
        except ValueError as error:
            raise OperationError(f"JSON 格式错误: {error}")
    elif candidate.suffix == ".toml":
        try:
            import tomllib
            tomllib.loads(content)
        except Exception as error:
            raise OperationError(f"TOML 格式错误: {error}")
    backup = backup_path(candidate)
    candidate.parent.mkdir(parents=True, exist_ok=True)
    temp_file = candidate.with_suffix(candidate.suffix + ".tmp")
    temp_file.write_text(content, encoding="utf-8")
    temp_file.replace(candidate)
    scanner.clear_cache()
    return {"path": str(candidate), "backup": backup}


def save_agent_file(path_text, content):
    allowed = {item["path"] for item in scanner.scan_agent_files()}
    candidate = Path(os.path.expanduser(path_text))
    if str(candidate) not in allowed:
        raise OperationError("该文件不在可编辑规则列表中")
    if candidate.is_symlink():
        raise OperationError("该文件是软链，请到源文件修改")
    backup = backup_path(candidate)
    temp_file = candidate.with_suffix(candidate.suffix + ".tmp")
    temp_file.write_text(content, encoding="utf-8")
    temp_file.replace(candidate)
    return {"path": str(candidate), "backup": backup}
