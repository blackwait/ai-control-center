# -*- coding: utf-8 -*-
"""
@author: duanwei
扫描本机 AI 工具的 skills / MCP / 规则文件
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from . import settings

SECRET_PATTERN = re.compile(r"(pass|secret|token|key|credential|auth|cookie)", re.IGNORECASE)
_CACHE = {"skills": 0.0, "data": None}
CACHE_TTL = 45

FILE_COUNT_SKIP = {".git", "node_modules", "__pycache__", ".DS_Store", ".venv"}


def _now_text(timestamp):
    if not timestamp:
        return ""
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def _read_text(path, limit=2_000_000):
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def parse_frontmatter(text):
    """极简 YAML frontmatter 解析，只取 name/description/version"""
    meta = {}
    if not text.startswith("---"):
        return meta
    end = text.find("\n---", 3)
    if end == -1:
        return meta
    block = text[3:end].strip("\n")
    lines = block.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.startswith("#"):
            index += 1
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not match:
            index += 1
            continue
        key, value = match.group(1), match.group(2).strip()
        if value in (">", "|", ">-", "|-"):
            collected = []
            index += 1
            while index < len(lines) and (lines[index].startswith(" ") or not lines[index].strip()):
                collected.append(lines[index].strip())
                index += 1
            meta[key] = " ".join(part for part in collected if part).strip()
            continue
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]
        meta[key] = value
        index += 1
    return meta


def _stat_tree(directory):
    file_count = 0
    size_bytes = 0
    try:
        for root, dirs, files in os.walk(directory):
            dirs[:] = [item for item in dirs if item not in FILE_COUNT_SKIP]
            for file_name in files:
                if file_name == ".DS_Store":
                    continue
                file_path = Path(root) / file_name
                try:
                    stat = file_path.lstat()
                except OSError:
                    continue
                file_count += 1
                size_bytes += stat.st_size
    except OSError:
        pass
    return file_count, size_bytes


def _hash_file(path):
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return ""


def _link_target(path):
    try:
        return str(path.resolve())
    except OSError:
        return ""


def scan_master_skills(force=False):
    """扫描主库技能列表（带 45 秒缓存）"""
    if not force and _CACHE["data"] is not None and time.time() - _CACHE["skills"] < CACHE_TTL:
        return _CACHE["data"]

    master = settings.MASTER_SKILLS
    skills = []
    if master.is_dir():
        for entry in sorted(master.iterdir(), key=lambda item: item.name.lower()):
            if entry.name.startswith("."):
                continue
            skill_file = entry / "SKILL.md"
            if not skill_file.exists():
                continue
            text = _read_text(skill_file, 20000)
            meta = parse_frontmatter(text)
            is_link = entry.is_symlink()
            target = _link_target(entry) if is_link else str(entry)
            file_count, size_bytes = _stat_tree(entry)
            source = "共享主库"
            for marker, label in settings.SOURCE_MARKERS.items():
                if marker in target:
                    source = label
                    break
            if is_link and source == "共享主库":
                source = "外部软链"
            stat = None
            try:
                stat = entry.lstat()
            except OSError:
                pass
            skills.append({
                "name": entry.name,
                "description": (meta.get("description") or "").strip(),
                "version": (meta.get("version") or "").strip(),
                "path": str(entry),
                "realPath": target,
                "isLink": is_link,
                "source": source,
                "writable": not is_link,
                "fileCount": file_count,
                "sizeBytes": size_bytes,
                "updatedAt": _now_text(stat.st_mtime if stat else None),
                "updatedTs": stat.st_mtime if stat else 0,
            })

    _CACHE["skills"] = time.time()
    _CACHE["data"] = skills
    return skills


def clear_cache():
    _CACHE["skills"] = 0.0
    _CACHE["data"] = None


def get_skill(skill_name):
    for skill in scan_master_skills():
        if skill["name"] == skill_name:
            return skill
    return None


def get_skill_content(skill_name):
    skill = get_skill(skill_name)
    if not skill:
        return None
    skill_file = Path(skill["path"]) / "SKILL.md"
    return _read_text(skill_file)


def build_file_tree(root, relative="", depth=0):
    """构建技能目录文件树，限制深度与条目数量"""
    if depth > 4:
        return []
    result = []
    base = Path(root) / relative if relative else Path(root)
    try:
        entries = sorted(base.iterdir(), key=lambda item: (item.is_file(), item.name.lower()))
    except OSError:
        return []
    for entry in entries[:300]:
        if entry.name in FILE_COUNT_SKIP:
            continue
        entry_relative = f"{relative}/{entry.name}" if relative else entry.name
        node = {
            "name": entry.name,
            "path": entry_relative,
            "isDir": entry.is_dir(),
            "isLink": entry.is_symlink(),
        }
        if entry.is_dir() and not entry.is_symlink():
            node["children"] = build_file_tree(root, entry_relative, depth + 1)
        else:
            try:
                node["size"] = entry.lstat().st_size
            except OSError:
                node["size"] = 0
        result.append(node)
    return result


def _tool_skill_state(tool_dir, skill_name, master_file_hash):
    entry = tool_dir / skill_name
    if entry.is_symlink():
        if not entry.exists():
            return "broken"
        target = _link_target(entry)
        master = str(settings.MASTER_SKILLS / skill_name)
        try:
            master_real = str((settings.MASTER_SKILLS / skill_name).resolve())
        except OSError:
            master_real = master
        return "link" if target == master_real else "link-other"
    if entry.is_dir():
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            return "copy-broken"
        return "copy" if _hash_file(skill_file) == master_file_hash else "copy-stale"
    return "missing"


def build_skill_coverage():
    """统计每个技能在多少个可用工具里已分发"""
    skills = scan_master_skills()
    targets = []
    for tool in settings.get_tool_definitions():
        if tool.get("sourceOnly"):
            continue
        dirs = [item for item in settings.get_skills_dirs(tool) if item.is_dir()]
        if dirs:
            targets.append(dirs[0])
    coverage = {}
    for skill in skills:
        enabled = 0
        for directory in targets:
            entry = directory / skill["name"]
            if entry.exists() or entry.is_symlink():
                enabled += 1
        coverage[skill["name"]] = {"enabled": enabled, "total": len(targets)}
    return coverage


def get_skill_tool_states(skill_name):
    """返回某个技能在所有工具中的分发状态"""
    skill = get_skill(skill_name)
    if not skill:
        return []
    master_file = Path(skill["path"]) / "SKILL.md"
    master_hash = _hash_file(master_file)
    result = []
    for tool in settings.get_tool_definitions():
        dirs = settings.get_skills_dirs(tool)
        state = "missing"
        for directory in dirs:
            if (directory / skill_name).exists() or (directory / skill_name).is_symlink():
                state = _tool_skill_state(directory, skill_name, master_hash)
                break
        result.append({
            "toolId": tool["id"],
            "toolName": tool["name"],
            "badge": tool.get("badge", ""),
            "sourceOnly": bool(tool.get("sourceOnly")),
            "installed": any(item.is_dir() for item in dirs),
            "state": state,
            "enabled": state not in ("missing", "broken", "copy-broken"),
        })
    return result


def scan_tool_matrix():
    """工具 × 技能 的状态矩阵统计"""
    skills = scan_master_skills()
    master_hashes = {}
    for skill in skills:
        master_hashes[skill["name"]] = _hash_file(Path(skill["path"]) / "SKILL.md")

    tools = []
    for tool in settings.get_tool_definitions():
        skills_dirs = settings.get_skills_dirs(tool)
        skills_dir = next((item for item in skills_dirs if item.is_dir()), skills_dirs[0] if skills_dirs else None)
        mcp_files = settings.get_mcp_files(tool)
        installed = any(item.is_dir() for item in skills_dirs) or any(path.is_file() for path in mcp_files)
        item = {
            "id": tool["id"],
            "name": tool["name"],
            "vendor": tool.get("vendor", ""),
            "badge": tool.get("badge", ""),
            "skillsDir": str(skills_dir) if skills_dir else "",
            "skillsDirs": [str(item) for item in skills_dirs],
            "skillsExists": any(item.is_dir() for item in skills_dirs),
            "mcpFiles": [{"path": str(path), "exists": path.is_file()} for path in mcp_files],
            "agents": [str(path) for path in settings._expand_list(tool.get("agents", []))],
            "installed": installed,
            "sourceOnly": bool(tool.get("sourceOnly")),
            "counts": {"total": 0, "link": 0, "copy": 0, "stale": 0, "missing": 0, "broken": 0},
            "mcpCount": 0,
        }
        merged_names = {}
        for directory in skills_dirs:
            if not directory.is_dir():
                continue
            try:
                entries = [entry for entry in directory.iterdir() if not entry.name.startswith(".")]
            except OSError:
                entries = []
            for entry in entries:
                if entry.name in merged_names:
                    continue
                merged_names[entry.name] = _tool_skill_state(directory, entry.name, master_hashes.get(entry.name, ""))
        item["counts"]["total"] = len(merged_names)
        state_counts = item["counts"]
        for state in merged_names.values():
            if state in ("link", "link-other"):
                state_counts["link"] += 1
            elif state == "copy":
                state_counts["copy"] += 1
            elif state in ("copy-stale", "copy-broken"):
                state_counts["stale"] += 1
            elif state == "broken":
                state_counts["broken"] += 1
        if installed and not item["sourceOnly"]:
            state_counts["missing"] = max(0, len(skills) - state_counts["total"])
        tools.append(item)
    return tools


def scan_mcp_servers():
    """解析所有工具 MCP 配置，返回扁平 server 列表"""
    servers = []
    for tool in settings.get_tool_definitions():
        for config_path in settings.get_mcp_files(tool):
            if not config_path.is_file():
                continue
            parsed = _parse_mcp_file(config_path, tool.get("mcpFormat", "json"))
            for name, config in parsed.items():
                servers.append(_normalize_server(tool, config_path, name, config))
    return servers


def _parse_mcp_file(path, file_format):
    try:
        if file_format == "toml" or path.suffix == ".toml":
            import tomllib
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            return data.get("mcp_servers") or data.get("mcpServers") or {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        for key in ("mcpServers", "mcp_servers", "servers", "mcp"):
            value = data.get(key)
            if isinstance(value, dict):
                return value
        # Continue 风格的 mcpServers 嵌套在 experimental 下
        experimental = data.get("experimental")
        if isinstance(experimental, dict) and isinstance(experimental.get("mcpServers"), dict):
            return experimental["mcpServers"]
    except (OSError, ValueError):
        return {}
    return {}


def _mask_env(env):
    if not isinstance(env, dict):
        return {}
    result = {}
    for key, value in env.items():
        text = "" if value is None else str(value)
        if SECRET_PATTERN.search(str(key)):
            result[key] = "••••••" if text else ""
        else:
            result[key] = text
    return result


def _normalize_server(tool, config_path, name, config):
    config = config if isinstance(config, dict) else {}
    transport = config.get("type") or config.get("transport") or "stdio"
    command = config.get("command") or ""
    args = config.get("args") or []
    if isinstance(args, str):
        args = [args]
    url = config.get("url") or config.get("serverUrl") or ""
    if url:
        transport = "http"
    return {
        "name": name,
        "toolId": tool["id"],
        "toolName": tool["name"],
        "configPath": str(config_path),
        "format": tool.get("mcpFormat", "json"),
        "transport": transport,
        "command": command,
        "args": [str(item) for item in args],
        "url": url,
        "env": _mask_env(config.get("env") or {}),
        "disabled": bool(config.get("disabled", False)),
        "autoApprove": config.get("autoApprove") or [],
    }


def read_raw_mcp_servers(tool_id):
    """读取某个工具第一个存在的 MCP 配置中的原始 server 定义（含真实 env，仅后端使用）"""
    tool = settings.find_tool(tool_id)
    if not tool:
        return None
    for config_path in settings.get_mcp_files(tool):
        if config_path.is_file():
            servers = _parse_mcp_file(config_path, tool.get("mcpFormat", "json"))
            if servers:
                return {"path": str(config_path), "servers": servers}
    return None


def scan_mcp_file_content(tool_id):
    tool = settings.find_tool(tool_id)
    if not tool:
        return None
    files = []
    for config_path in settings.get_mcp_files(tool):
        files.append({
            "path": str(config_path),
            "exists": config_path.is_file(),
            "content": _read_text(config_path) if config_path.is_file() else "",
            "format": tool.get("mcpFormat", "json"),
        })
    return {"toolId": tool_id, "toolName": tool["name"], "files": files}


def scan_agent_files():
    items = []
    seen = set()

    def add_item(group, raw_path):
        path = Path(os.path.expanduser(raw_path))
        if not path.is_file():
            return
        key = str(path)
        if key in seen:
            return
        seen.add(key)
        try:
            stat = path.stat()
        except OSError:
            return
        items.append({
            "group": group,
            "name": path.name,
            "path": key,
            "realPath": _link_target(path),
            "isLink": Path(raw_path).is_symlink() or path.is_symlink(),
            "size": stat.st_size,
            "updatedAt": _now_text(stat.st_mtime),
            "editable": not path.is_symlink(),
        })

    for group, raw_path in settings.AGENT_FILES:
        add_item(group, raw_path)
    import glob
    for group, pattern in settings.RULES_GLOBS:
        for matched in sorted(glob.glob(os.path.expanduser(pattern))):
            add_item(group, matched)
    return items


def get_agent_content(path_text):
    allowed = {item["path"] for item in scan_agent_files()}
    if path_text not in allowed:
        return None
    return _read_text(Path(path_text), 1_000_000)


def build_overview():
    skills = scan_master_skills()
    tools = scan_tool_matrix()
    mcp_servers = scan_mcp_servers()
    installed_tools = [tool for tool in tools if tool["installed"] and not tool["sourceOnly"]]
    managed_tools = [tool for tool in tools if tool["skillsExists"] and not tool["sourceOnly"]]
    distributable = [tool for tool in tools if not tool["sourceOnly"]]
    broken = sum(tool["counts"]["broken"] for tool in distributable)
    stale = sum(tool["counts"]["stale"] for tool in distributable)
    missing = sum(tool["counts"]["missing"] for tool in distributable)
    return {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "masterPath": str(settings.MASTER_SKILLS),
        "skillCount": len(skills),
        "toolCount": len(installed_tools),
        "managedToolCount": len(managed_tools),
        "mcpCount": len(mcp_servers),
        "mcpUniqueCount": len({server["name"] for server in mcp_servers}),
        "brokenCount": broken,
        "staleCount": stale,
        "missingCount": missing,
        "totalSize": sum(skill["sizeBytes"] for skill in skills),
        "tools": tools,
        "mcpServers": mcp_servers,
    }
