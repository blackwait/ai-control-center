# -*- coding: utf-8 -*-
"""
@author: duanwei
本地管理台 API 路由
"""
import json
import os
import re
import urllib.parse
from pathlib import Path

from . import operations, scanner, settings

VERSION = "1.0.0"
SKILL_ROUTE = re.compile(r"^/api/skills/([^/]+)$")
SKILL_FILE_ROUTE = re.compile(r"^/api/skills/([^/]+)/file$")
SKILL_TOGGLE_ROUTE = re.compile(r"^/api/skills/([^/]+)/toggle$")
MCP_ROUTE = re.compile(r"^/api/mcp/([^/]+)$")
DOWNLOAD_ROUTE = re.compile(r"^/api/download/([^/]+)$")


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _json_response(data, status=200):
    return status, {"Content-Type": "application/json; charset=utf-8"}, json.dumps(data, ensure_ascii=False).encode("utf-8")


def _ok(data):
    payload = {"ok": True}
    payload.update(data if isinstance(data, dict) else {"data": data})
    return _json_response(payload)


def _read_body(body):
    if not body:
        return {}
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        raise ApiError(f"请求体不是合法 JSON: {error}")


def handle_request(method, path, query, body):
    """统一入口：把业务异常转换成 400，避免暴露成 500"""
    try:
        return _handle_request(method, path, query, body)
    except operations.OperationError as error:
        raise ApiError(str(error), 400)


def _handle_request(method, path, query, body):
    """返回 (status, headers, body)"""
    if path == "/api/meta":
        return _ok({
            "version": VERSION,
            "masterPath": str(settings.MASTER_SKILLS),
            "appHome": str(settings.APP_HOME),
            "backupDir": str(settings.BACKUP_DIR),
            "exportDir": str(settings.EXPORT_DIR),
            "state": settings.load_state(),
        })

    if path == "/api/overview" and method == "GET":
        return _ok({"overview": scanner.build_overview()})

    if path == "/api/refresh" and method == "POST":
        scanner.clear_cache()
        return _ok({"refreshed": True})

    if path == "/api/skills" and method == "GET":
        keyword = (query.get("q", [""])[0] or "").lower()
        skills = scanner.scan_master_skills()
        if keyword:
            skills = [
                skill for skill in skills
                if keyword in skill["name"].lower() or keyword in (skill["description"] or "").lower()
            ]
        payload = {"skills": skills, "total": len(skills)}
        if query.get("coverage", ["0"])[0] == "1":
            payload["coverage"] = scanner.build_skill_coverage()
        return _ok(payload)

    match = SKILL_ROUTE.match(path)
    if match and method == "GET":
        skill_name = urllib.parse.unquote(match.group(1))
        skill = scanner.get_skill(skill_name)
        if not skill:
            raise ApiError("技能不存在", 404)
        content = scanner.get_skill_content(skill_name)
        return _ok({
            "skill": skill,
            "content": content or "",
            "tree": scanner.build_file_tree(skill["path"]),
            "toolStates": scanner.get_skill_tool_states(skill_name),
        })

    match = SKILL_FILE_ROUTE.match(path)
    if match:
        skill_name = urllib.parse.unquote(match.group(1))
        skill = scanner.get_skill(skill_name)
        if not skill:
            raise ApiError("技能不存在", 404)
        if method == "GET":
            relative = query.get("path", ["SKILL.md"])[0]
            root = Path(skill["path"]).resolve()
            target = (root / relative).resolve()
            if target != root and root not in target.parents:
                raise ApiError("路径越界")
            if not target.is_file():
                raise ApiError("文件不存在", 404)
            text = target.read_text(encoding="utf-8", errors="replace")
            return _ok({"path": relative, "content": text[:1_000_000]})
        if method == "PUT":
            payload = _read_body(body)
            relative = payload.get("path") or "SKILL.md"
            content = payload.get("content")
            if not isinstance(content, str):
                raise ApiError("content 必须是字符串")
            result = operations.write_skill_file(skill_name, relative, content)
            return _ok({"result": result})
        raise ApiError("方法不支持", 405)

    match = SKILL_TOGGLE_ROUTE.match(path)
    if match and method == "POST":
        skill_name = urllib.parse.unquote(match.group(1))
        payload = _read_body(body)
        tool_id = payload.get("toolId")
        enabled = bool(payload.get("enabled"))
        mode = payload.get("mode") or "link"
        if not tool_id:
            raise ApiError("缺少 toolId")
        result = operations.set_skill_enabled(skill_name, tool_id, enabled, mode)
        return _ok({"result": result, "toolStates": scanner.get_skill_tool_states(skill_name)})

    if path == "/api/skills/sync" and method == "POST":
        payload = _read_body(body)
        result = operations.sync_skills(
            tool_ids=payload.get("toolIds") or None,
            mode=payload.get("mode") or "link",
            dry_run=bool(payload.get("dryRun")),
            include_stale=payload.get("includeStale", True),
        )
        return _ok({"report": result})

    if path == "/api/skills/absorb" and method == "POST":
        return _ok({"report": operations.absorb_skills()})

    if path == "/api/skills/cleanup-orphans" and method == "POST":
        payload = _read_body(body)
        report = operations.cleanup_orphans(payload.get("toolIds") or None, dry_run=bool(payload.get("dryRun")))
        return _ok({"report": report})

    if path == "/api/export" and method == "POST":
        payload = _read_body(body)
        names = payload.get("skills") or None
        result = operations.create_package(names, include_meta=payload.get("includeMeta", True))
        return _ok({"package": result})

    if path == "/api/exports" and method == "GET":
        return _ok({"exports": operations.list_exports()})

    match = DOWNLOAD_ROUTE.match(path)
    if match and method == "GET":
        file_name = urllib.parse.unquote(match.group(1))
        file_path = operations.get_export_path(file_name)
        if not file_path:
            raise ApiError("文件不存在", 404)
        return 200, {
            "Content-Type": "application/zip",
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "Content-Length": str(file_path.stat().st_size),
        }, file_path

    if path == "/api/mcp" and method == "GET":
        servers = scanner.scan_mcp_servers()
        grouped = {}
        for server in servers:
            grouped.setdefault(server["name"], []).append(server)
        differences = []
        for name, items in grouped.items():
            commands = {f'{item["command"]} {" ".join(item["args"])}'.strip() for item in items}
            urls = {item["url"] for item in items if item["url"]}
            if len(commands) > 1 or len(urls) > 1:
                differences.append({"name": name, "tools": [item["toolName"] for item in items], "variants": len(commands | urls)})
        return _ok({"servers": servers, "groups": grouped, "differences": differences})

    if path == "/api/mcp/sync" and method == "POST":
        payload = _read_body(body)
        source_tool_id = payload.get("sourceToolId")
        if not source_tool_id:
            raise ApiError("缺少 sourceToolId")
        report = operations.sync_mcp_servers(source_tool_id, payload.get("targetToolIds") or None)
        return _ok({"report": report})

    match = MCP_ROUTE.match(path)
    if match:
        tool_id = urllib.parse.unquote(match.group(1))
        if method == "GET":
            content = scanner.scan_mcp_file_content(tool_id)
            if not content:
                raise ApiError("工具不存在", 404)
            return _ok({"config": content})
        if method == "PUT":
            payload = _read_body(body)
            file_path = payload.get("path")
            content = payload.get("content")
            if not file_path or not isinstance(content, str):
                raise ApiError("缺少 path 或 content")
            result = operations.save_mcp_file(tool_id, file_path, content)
            return _ok({"result": result})
        raise ApiError("方法不支持", 405)

    if path == "/api/agents" and method == "GET":
        return _ok({"files": scanner.scan_agent_files()})

    if path == "/api/agents/content" and method == "GET":
        file_path = query.get("path", [""])[0]
        content = scanner.get_agent_content(file_path)
        if content is None:
            raise ApiError("文件不存在或不可读", 404)
        return _ok({"path": file_path, "content": content})

    if path == "/api/agents/file" and method == "PUT":
        payload = _read_body(body)
        file_path = payload.get("path")
        content = payload.get("content")
        if not file_path or not isinstance(content, str):
            raise ApiError("缺少 path 或 content")
        return _ok({"result": operations.save_agent_file(file_path, content)})

    raise ApiError("接口不存在", 404)
